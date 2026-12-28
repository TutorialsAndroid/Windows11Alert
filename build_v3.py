"""Run 'py build_v3.py' on Windows in the extracted V3 folder."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile

APP = "Windows11Alert_V3"
PROJECT = Path(__file__).resolve().parent
PROBE = """
import sys, psutil, requests, PyInstaller
from dotenv import dotenv_values
import win32api, win32con, win32crypt, win32event, win32evtlog, win32gui, win32process
psutil.virtual_memory()
psutil.boot_time()
print("Build interpreter", sys.executable)
print("psutil", psutil.__version__, "and required imports passed.")
"""


def verify_archive(listing):
    names = {line.strip().replace("\\", "/").lower() for line in listing.splitlines()}
    missing = sorted({"psutil", "requests", "dotenv", "alert_core", "win_bridge"} - names)
    for module in ("psutil", "win32gui", "win32process", "win32evtlog", "win32crypt"):
        if not any(module in name and name.endswith(".pyd") for name in names):
            missing.append(module + " extension")
    if missing:
        raise RuntimeError("Missing from EXE: " + ", ".join(missing))


def inno_compiler():
    candidates = []
    for key in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        if os.environ.get(key):
            base = Path(os.environ[key])
            if key == "LOCALAPPDATA":
                base /= "Programs"
            candidates.append(base / "Inno Setup 6" / "ISCC.exe")
    candidate = shutil.which("ISCC.exe")
    if candidate:
        candidates.append(Path(candidate))
    return next((path for path in candidates if path.is_file()), None)


def build(project):
    source = project / (APP + ".py")
    iss = project / (APP + ".iss")
    icon = project / "icons" / "alert.ico"
    for path in (source, iss, project / "alert_core.py", project / "win_bridge.py",
                 project / "test_v3.py"):
        if not path.is_file():
            raise FileNotFoundError(f"Missing {path}. Extract the entire ZIP first.")
    dist = project / "dist"
    dist.mkdir(exist_ok=True)
    target = dist / (APP + ".exe")
    with tempfile.TemporaryDirectory(prefix="v3-", dir=dist) as tmp:
        work = Path(tmp)
        env = os.environ.copy()
        env["PYINSTALLER_CONFIG_DIR"] = str(work / "cache")
        env["PYTHONIOENCODING"] = "utf-8"
        scripts = work / "env" / "Scripts"
        python = scripts / "python.exe"

        def run(*args, capture=False, timeout=None):
            return subprocess.run(
                [str(arg) for arg in args], cwd=work, env=env, check=True, timeout=timeout,
                stdout=subprocess.PIPE if capture else None,
                encoding="utf-8", errors="replace",
            ).stdout

        print("1/6  Preparing an isolated Windows build", flush=True)
        run(sys.executable, "-I", "-m", "venv", work / "env")
        run(python, "-I", "-m", "pip", "install", "--disable-pip-version-check",
            "psutil", "requests", "python-dotenv", "pywin32", "pyinstaller")
        run(python, "-I", "-c", PROBE)
        print("2/6  Testing command permissions and alerts", flush=True)
        run(python, "-E", "-s", "-B", project / "test_v3.py")
        print("3/6  Building " + target.name, flush=True)
        icons = ["--icon", icon] if icon.is_file() else []
        run(python, "-I", "-m", "PyInstaller", "--clean", "--onefile", "--windowed",
            "--name", APP, *icons, "--distpath", work / "out", source)
        candidate = work / "out" / target.name
        print("4/6  Checking packaged modules", flush=True)
        listing = run(scripts / "pyi-archive_viewer.exe", "-r", "-b", candidate, capture=True)
        verify_archive(listing)
        print("5/6  Starting the EXE in local self-test mode", flush=True)
        run(candidate, "--self-test", timeout=120)
        target_ready = candidate.replace(target)
    print(f"EXE OK - {target_ready}")
    compiler = inno_compiler()
    if not compiler:
        print(f"6/6  Open {iss} in Inno Setup 6 and choose Build > Compile.")
        return
    print("6/6  Compiling the Inno Setup installer", flush=True)
    subprocess.run([str(compiler), str(iss)], cwd=project, check=True)
    installer = project / "Output" / (APP + "_Setup.exe")
    if not installer.is_file():
        raise RuntimeError("Inno Setup finished without creating the expected installer.")
    print(f"BUILD OK - {installer}")


if __name__ == "__main__":
    if sys.platform != "win32":
        raise SystemExit("Run on Windows with Python 3.11 or later.")
    if sys.version_info < (3, 11):
        raise SystemExit("Choose Python 3.11 or later. For example, use py -3.12 build_v3.py")
    try:
        build(PROJECT)
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"\nBUILD FAILED - {exc}", file=sys.stderr)
        print("Do not install an older build by mistake. Correct the error and retry.", file=sys.stderr)
        raise SystemExit(1)
