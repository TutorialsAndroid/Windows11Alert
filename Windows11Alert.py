"""Windows11Alert V3.0.3. Run at sign-in under the desktop user's account."""
from dataclasses import dataclass
from logging.handlers import RotatingFileHandler
from pathlib import Path
from queue import Empty, Full, Queue
from threading import Event, Lock, Thread
import getpass
import ipaddress
import json
import logging
import os
import platform
import socket
import sys
import time

from dotenv import dotenv_values
import psutil
import requests

import alert_core as core
import win_bridge as win

DATA = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Windows11Alert_V3"
SETTINGS = DATA / "settings.dat"
HOST = socket.gethostname()
SECURITY_INTERVAL = 15
USB_INTERVAL = 3
POWER_INTERVAL = 30
STORAGE_INTERVAL = 60


def atomic_save(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_bytes(content)
    temp.replace(path)


def configure(source):
    values = dotenv_values(source, interpolate=False, encoding="utf-8-sig")
    token, owner = core.validate_config(values.get("TELEGRAM_BOT_TOKEN"),
                                        values.get("TELEGRAM_CHAT_ID"))
    packed = json.dumps([token, owner]).encode("utf-8")
    encoded = win.protect(packed)
    if win.unprotect(encoded) != packed:
        raise RuntimeError("Cannot verify saved settings.")
    atomic_save(SETTINGS, encoded)


def load_config():
    if SETTINGS.exists():
        return core.validate_config(*json.loads(win.unprotect(SETTINGS.read_bytes())))
    # Optional V2-style .env beside a manually run EXE or source file.
    base = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
    env = dotenv_values(base / ".env", interpolate=False, encoding="utf-8-sig")
    return core.validate_config(env.get("TELEGRAM_BOT_TOKEN"), env.get("TELEGRAM_CHAT_ID"))


def cursor(name):
    try:
        return (DATA / name).read_text("utf-8").strip()
    except (OSError, UnicodeError):
        return ""


def safe_read(fn, default=None):
    try:
        return fn()
    except Exception:
        return default


def local_ip():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(2)
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]


def public_ip():
    response = requests.get("https://api.ipify.org", timeout=(3, 4), allow_redirects=False)
    response.raise_for_status()
    return str(ipaddress.ip_address(response.text.strip()))


def battery_text():
    battery = safe_read(psutil.sensors_battery)
    if battery is None:
        return "Battery unavailable or absent"
    source = "plugged in" if battery.power_plugged else "on battery"
    return f"Battery {battery.percent:.0f}% • {source}"


def ram_text():
    ram = psutil.virtual_memory()
    return f"RAM {(ram.total-ram.available)/core.GIB:.1f} of {ram.total/core.GIB:.1f} GiB in use"


def cpu_text():
    return f"CPU {psutil.cpu_percent(interval=0.35):.0f}%"


def disk_text():
    drives = safe_read(win.fixed_drives, [])
    return "\n".join(f"{drive}  {free/core.GIB:.1f} of {total/core.GIB:.1f} GiB free "
                     f"({100*free/total:.1f}%)" for drive, free, total in drives) or "Fixed drive data unavailable"


def boot_text():
    return "Windows boot • " + core.local_time(psutil.boot_time())


def uptime_text():
    return "Uptime • " + core.duration(time.time() - psutil.boot_time())


def get_shutdown():
    return core.previous_shutdown(win.shutdown_records(), psutil.boot_time())


def startup_text():
    return (f"🟢 {win.APP} started • {HOST}\n"
            f"User {safe_read(getpass.getuser, 'unknown')}\n"
            f"{platform.system()} {platform.release()} • {platform.version()} • {platform.machine()}\n"
            f"{platform.processor()}\n{safe_read(ram_text, 'RAM unavailable')}\n"
            f"{safe_read(boot_text, 'Boot time unavailable')}\n"
            f"Local IP {safe_read(local_ip, 'unavailable')}\n"
            f"Public IP {safe_read(public_ip, 'unavailable')}\n"
            "Use /menu for buttons, /lock to lock the PC or /remind Take a break for a popup.")


@dataclass
class Outbound:
    text: str
    menu: bool = False
    checkpoint: tuple = ()
    ask_reminder: bool = False
    shutdown_ticket: str = ""


class State:
    def __init__(self):
        self.stop = Event()
        self.rescan = Event()
        self.guard = Lock()
        self.outbox = Queue(maxsize=96)
        self.reminders = Queue(maxsize=5)
        self.power = core.ShutdownGuard()
        self.prompt = None
        self.wts = False
        self.locked = "Unknown"
        self.lock_count = 0
        self.monitors = {"Telegram": "Connecting", "Delivery": "Waiting", "Session": "Starting",
                         "Failed sign-ins": "Checking Security log", "USB": "Starting",
                         "Battery": "Checking", "Storage": "Checking"}

    def mark(self, name, value):
        with self.guard:
            if self.monitors.get(name) != value:
                self.monitors[name] = value
                logging.info("%s • %s", name, value)

    def remember_prompt(self, message_id):
        if type(message_id) is int and message_id > 0:
            with self.guard:
                self.prompt = (message_id, time.monotonic() + core.PROMPT_TTL)

    def take_prompt(self, message_id):
        with self.guard:
            if type(message_id) is not int or not self.prompt or self.prompt[0] != message_id:
                return False
            expiry = self.prompt[1]
            self.prompt = None
            return time.monotonic() < expiry

    def post(self, text, menu=False, checkpoint=(), ask_reminder=False, shutdown_ticket=""):
        try:
            self.outbox.put_nowait(Outbound(text[:3800], menu, checkpoint, ask_reminder, shutdown_ticket))
            return True
        except Full:
            logging.warning("Outgoing queue full. One notification was skipped.")
            return False

    def cancel_shutdown(self, reason, ticket=None):
        if self.power.cancel(ticket):
            logging.info("Pending shutdown cancelled.")
            self.post(f"Shutdown cancelled on {HOST}. {reason}")
            return True
        return False

    def alert(self, text, checkpoint=()):
        return self.post(f"{text}\n{HOST} • {core.local_time(time.time())}", checkpoint=checkpoint)

    def observe_screen(self, value, event=False):
        if value not in ("Locked", "Unlocked"):
            return
        with self.guard:
            old, self.locked = self.locked, value
            if old != value and value == "Locked" and (event or old != "Unknown"):
                self.lock_count += 1
        if old != value and (event or old != "Unknown"):
            self.alert("🔒 PC locked" if value == "Locked" else "🔓 PC unlocked")

    def health(self):
        with self.guard:
            rows = list(self.monitors.items())
        rows.append(("Power", self.power.description()))
        return (f"{win.APP} • {HOST}\n\n" + "\n".join(f"{n} — {s}" for n, s in rows)
                + f"\n\nBattery alert at {core.BATTERY_LOW}% on battery power."
                + f"\nStorage alert at {core.DISK_LOW}% free per fixed drive."
                + "\nFailed sign-in alerts require Windows to record Security event 4625.")

    def status(self):
        screen = safe_read(win.screen, "Unknown")
        if screen == "Unknown":
            screen = self.locked + " (last observed)" if self.locked != "Unknown" else "Unknown"
        return "\n".join([f"🖥 {HOST} • Online", f"Screen {screen}", self.power.description(),
                          safe_read(cpu_text, "CPU unavailable"), safe_read(ram_text, "RAM unavailable"),
                          battery_text(), disk_text(), safe_read(uptime_text, "Uptime unavailable"),
                          safe_read(boot_text, "Boot time unavailable"),
                          "Failed sign-ins • " + self.monitors["Failed sign-ins"]])


def reports(state):
    previous = safe_read(get_shutdown)
    if previous:
        key = previous[1]["key"]
        if key != cursor("shutdown.txt"):
            state.post(f"🔴 Previous shutdown • {HOST}\n{core.shutdown_text(previous)}",
                       checkpoint=("shutdown.txt", key))
    state.post(safe_read(startup_text, f"🟢 {win.APP} started • {HOST}\nUse /menu for controls."), True)


def monitor(state):
    rules = core.WatchRules()
    security_key = cursor("security.txt")
    due = dict.fromkeys(["usb", "power", "storage", "security"], 0)
    security_warned = False
    while not state.stop.is_set():
        now = time.monotonic()
        if state.rescan.is_set():
            state.rescan.clear()
            due["usb"] = 0
        observed = safe_read(win.screen, "Unknown")
        if observed != "Unknown":
            state.observe_screen(observed)
            state.mark("Session", "Active")
        else:
            state.mark("Session", "Windows events only" if state.wts else "Unavailable")

        if now >= due["usb"]:
            due["usb"] = now + USB_INTERVAL
            devices = safe_read(win.usb_devices)
            state.mark("USB", "Active" if devices is not None else "Enumeration unavailable")
            for message in rules.usb(devices):
                state.alert(message)
        if now >= due["power"]:
            due["power"] = now + POWER_INTERVAL
            battery = safe_read(psutil.sensors_battery)
            state.mark("Battery", "Active" if battery else "No battery detected")
            for message in rules.battery(battery):
                state.alert(message)
        if now >= due["storage"]:
            due["storage"] = now + STORAGE_INTERVAL
            drives = safe_read(win.fixed_drives, [])
            state.mark("Storage", "Active" if drives else "No readable fixed drives")
            for message in rules.storage(drives):
                state.alert(message)
        if now >= due["security"]:
            due["security"] = now + SECURITY_INTERVAL
            try:
                records = win.failed_logons()
                summary = core.failed_summary(records, security_key, win.SECURITY_LIMIT)
                if summary:
                    key, message = summary
                    if state.alert(message, ("security.txt", key)):
                        security_key = key
                if security_warned:
                    state.alert("Security log access restored. Monitoring event 4625.")
                security_warned = False
                state.mark("Failed sign-ins", "Reading Security event 4625")
            except Exception as exc:
                code = getattr(exc, "winerror", None)
                reason = "Security log access denied" if code in (5, 1314) else "Security log unavailable"
                state.mark("Failed sign-ins", reason)
                if not security_warned:
                    logging.warning("Security query failed (%s, %s)", type(exc).__name__, code)
                    state.alert(f"⚠ {reason}. Failed sign-in alerts are paused. Other alerts stay active.")
                security_warned = True
                due["security"] = now + 120
        state.rescan.wait(1)


def desktop_reminders(state):
    """Only this worker waits for OK. The tray, /lock and monitors stay responsive."""
    while not state.stop.is_set():
        try:
            note = state.reminders.get(timeout=1)
        except Empty:
            continue
        try:
            while not state.stop.is_set():
                screen = safe_read(win.screen, "Unknown")
                if screen == "Unknown":
                    screen = state.locked
                if screen != "Locked":
                    win.show_reminder(note)
                    break
                state.stop.wait(1)
        except Exception as exc:
            logging.warning("Reminder failed (%s)", type(exc).__name__)
            state.post("Windows couldn't display the reminder. Please try again.")
        finally:
            state.reminders.task_done()
            del note


def request_shutdown(state):
    ticket = state.power.begin()
    if not ticket:
        state.post(state.power.description() + "\nUse /cancel to stop a pending request.")
        return
    try:
        names, skipped = win.visible_apps()
        text = core.shutdown_warning(HOST, names, skipped)
    except Exception as exc:
        logging.warning("Open apps unavailable (%s)", type(exc).__name__)
        state.cancel_shutdown("Could not check open desktop apps.", ticket)
        return
    if not state.post(text, shutdown_ticket=ticket):
        state.power.cancel(ticket)


def handle_cancel_button(state, session, token, owner, callback):
    action = core.cancellation_from(callback, owner)
    if action is None:
        return
    query_id, ticket = action
    stopped = state.cancel_shutdown("Cancelled from Telegram.", ticket)
    try:
        telegram(session, token, "answerCallbackQuery",
                 {"callback_query_id": query_id,
                  "text": "Shutdown cancelled." if stopped else "This shutdown is no longer pending."})
    except BotError:
        # A failed callback reply must never reinstate an already cancelled request.
        logging.info("Could not acknowledge the Cancel button.")


def check_shutdown(state, poll_started):
    result = state.power.claim(poll_started, state.stop)
    if result == "aborted":
        state.post("Shutdown cancelled. The countdown or final connection check was interrupted.")
    elif result == "submit":
        try:
            logging.info("Submitting force shutdown after the cancellation period.")
            win.force_shutdown()
        except Exception as exc:
            state.power.failed()
            logging.error("Windows rejected shutdown (%s)", type(exc).__name__)
            state.post(f"Windows could not start shutdown on {HOST}. Check local shutdown permissions.")


def respond(state, cmd):
    if cmd == "/shutdown":
        request_shutdown(state)
    elif cmd == "/cancel":
        if not state.cancel_shutdown("Cancelled from Telegram."):
            state.post(state.power.description())
    elif isinstance(cmd, core.Reminder):
        try:
            state.reminders.put_nowait(core.reminder_text(cmd.text))
        except ValueError as exc:
            state.post(str(exc))
        except Full:
            state.post("Reminder queue full. Dismiss a reminder on the PC and try again.")
        else:
            state.post(f"🔔 Reminder queued for {HOST}. If locked, it will wait for you to sign in.")
    elif cmd == "/remind":
        state.post(core.REMINDER_ASK, ask_reminder=True)
    elif cmd in ("/start", "/menu", "/help"):
        state.post(core.HELP, menu=True)
    elif cmd == "/lock":
        observed = safe_read(win.screen)
        if observed == "Locked":
            state.post("🔒 This Windows session is already locked.")
            return
        if observed == "Unlocked":
            state.observe_screen(observed)
        prior = state.lock_count
        try:
            win.lock()
        except OSError:
            state.post("Windows could not start the lock. Check the interactive desktop.")
            return
        if state.lock_count == prior:
            state.post("Windows accepted the lock request. A separate alert confirms the lock.")
        # A missed WTS notification must never be treated as proof of a lock.
        for _ in range(10):
            if state.stop.wait(0.5):
                return
            if state.lock_count != prior:
                return
            if safe_read(win.screen) == "Locked":
                if state.locked != "Locked":
                    state.observe_screen("Locked", event=True)
                else:
                    state.post("🔒 Windows confirms this session is locked.")
                return
        state.post("Lock unconfirmed after 5 seconds. Check /status.")
    else:
        actions = {
            "/status": state.status, "/battery": battery_text, "/ram": ram_text,
            "/cpu": cpu_text, "/disk": disk_text, "/uptime": uptime_text,
            "/lastboot": lambda: boot_text() + "\n" + core.shutdown_text(safe_read(get_shutdown)),
            "/alerts": state.health, "/settings": state.health,
        }
        if cmd in actions:
            state.post(safe_read(actions[cmd], "Windows could not provide this reading."))


class BotError(Exception):
    def __init__(self, code=0, retry=0):
        super().__init__(code)
        self.code = code
        self.retry = retry


def telegram(session, token, method, body):
    # URLs contain secrets. Do not log exceptions, JSON, message text or credentials.
    try:
        response = session.post(f"https://api.telegram.org/bot{token}/{method}", json=body,
                                timeout=(5, body.get("timeout", 0) + 12), allow_redirects=False)
        try:
            data = response.json()
        except ValueError:
            raise BotError(response.status_code) from None
        if not isinstance(data, dict):
            raise BotError(response.status_code)
        if response.status_code != 200 or data.get("ok") is not True:
            retry = int((data.get("parameters") or {}).get("retry_after", 0))
            raise BotError(data.get("error_code", response.status_code), max(0, retry))
        return data.get("result")
    except requests.RequestException:
        raise BotError() from None
    except (TypeError, ValueError, AttributeError):
        raise BotError() from None


def sender(state, token, owner):
    with requests.Session() as session:
        while not state.stop.is_set():
            try:
                item = state.outbox.get(timeout=1)
            except Empty:
                continue
            body = {"chat_id": owner, "text": item.text}
            if item.shutdown_ticket:
                body["reply_markup"] = {"inline_keyboard": [[{
                    "text": "🛑 Cancel shutdown", "callback_data": "cancel-shutdown:" + item.shutdown_ticket
                }]]}
                body["link_preview_options"] = {"is_disabled": True}
            elif item.menu:
                body["reply_markup"] = core.KEYBOARD
            elif item.ask_reminder:
                body["reply_markup"] = {"force_reply": True, "input_field_placeholder": "Take a screen break"}
            delay = 2
            while not state.stop.is_set():
                if item.shutdown_ticket and not state.power.queued(item.shutdown_ticket):
                    break
                try:
                    response = telegram(session, token, "sendMessage", body)
                except BotError as error:
                    if item.shutdown_ticket:
                        state.cancel_shutdown("Could not deliver the shutdown warning.", item.shutdown_ticket)
                        break
                    if error.code in (400, 401, 403, 404):
                        logging.error("Delivery rejected (HTTP %s). Check token, chat ID and /start.", error.code)
                        state.mark("Delivery", f"Rejected ({error.code}). Check token, chat ID and /start")
                        break
                    state.mark("Delivery", "Waiting to reconnect")
                    state.stop.wait(max(delay, error.retry))
                    delay = min(delay * 2, 60)
                    continue
                if item.shutdown_ticket:
                    if (not isinstance(response, dict) or type(response.get("message_id")) is not int
                            or response["message_id"] <= 0 or not isinstance(response.get("chat"), dict)
                            or response["chat"].get("id") != owner):
                        state.cancel_shutdown("Could not verify the shutdown warning.", item.shutdown_ticket)
                    elif not state.power.delivered(item.shutdown_ticket):
                        state.post("That shutdown warning is no longer active. Check /status.")
                if item.ask_reminder and isinstance(response, dict):
                    state.remember_prompt(response.get("message_id"))
                state.mark("Delivery", "Last message sent")
                if item.checkpoint:
                    name, key = item.checkpoint
                    try:
                        atomic_save(DATA / name, key.encode("utf-8"))
                    except OSError:
                        logging.warning("Cannot save event checkpoint.")
                state.stop.wait(1.1)
                break


def poll(state, token, owner, started):
    offset, delay = 0, 2
    with requests.Session() as session:
        while not state.stop.is_set():
            poll_started = time.monotonic()
            try:
                updates = telegram(session, token, "getUpdates",
                                   {"offset": offset, "timeout": state.power.poll_timeout(), "allowed_updates": ["message", "callback_query"]})
                if not isinstance(updates, list):
                    raise BotError()
            except BotError as error:
                state.cancel_shutdown("Telegram polling was interrupted.")
                if error.code in (401, 403, 404, 409):
                    reason = ("Bot conflict. Stop V2 or other listeners and check for a webhook."
                              if error.code == 409 else "Check the Telegram bot token.")
                    state.mark("Telegram", "Commands stopped. " + reason)
                    if error.code == 409:
                        state.post(f"⚠ V3 commands stopped. {reason} Restart V3 after fixing this.")
                    return
                state.mark("Telegram", "Reconnecting")
                state.stop.wait(max(delay, error.retry))
                delay = min(30, delay * 2)
                continue
            state.mark("Telegram", "Listening in your private chat")
            delay = 2
            for update in updates:
                if state.stop.is_set():
                    return
                if not isinstance(update, dict):
                    continue
                uid = update.get("update_id")
                if type(uid) is not int or uid < offset:
                    continue
                offset = uid + 1
                if "callback_query" in update:
                    handle_cancel_button(state, session, token, owner, update["callback_query"])
                    continue
                command = core.command_for(update, owner, started, int(time.time()), state.take_prompt)
                if command:
                    respond(state, command)
                del command
            # Only an empty, successful poll begun after the deadline may commit.
            # Process any waiting /cancel messages before handing control to Windows.
            if not updates:
                check_shutdown(state, poll_started)


def launch(state, label, target, *args):
    def task():
        try:
            target(state, *args)
        except Exception as exc:
            if label in ("Telegram", "Delivery"):
                state.cancel_shutdown("The Telegram connection stopped.")
            logging.error("%s stopped (%s)", label, type(exc).__name__)
            state.mark(label, "Stopped unexpectedly. Restart V3.")
    Thread(target=task, name=label, daemon=True).start()


def serve():
    with win.single_instance() as acquired:
        if not acquired:
            win.popup("An alert app is already running. Check the tray or close V2 before starting V3.", True)
            return 0
        try:
            token, owner = load_config()
        except Exception:
            win.popup("Could not read Telegram settings. Run the V3 installer again with your private chat ID.", True)
            return 2
        state = State()
        state.locked = safe_read(win.screen, "Unknown")
        tray = win.Tray(state)
        tray.open()
        state.wts = tray.wts
        started = int(time.time())
        logging.info("%s started.", win.APP)
        launch(state, "Delivery", sender, token, owner)
        launch(state, "Reminders", desktop_reminders)
        launch(state, "Startup", reports)
        launch(state, "Monitoring", monitor)
        launch(state, "Telegram", poll, token, owner, started)
        tray.loop()
        logging.info("Application stopped.")
        return 0


def self_test():
    """Exercise the frozen Windows binary without Telegram access or PC locking."""
    psutil.virtual_memory()
    psutil.boot_time()
    win.reminder_api()  # Check the Unicode dialog API without opening a window.
    if not win.shutdown_binary().is_file():
        return 4  # File presence only. Never issue a power command in the self-test.
    if win.unprotect(win.protect(b"local probe")) != b"local probe":
        return 3
    state = State()
    tray = win.Tray(state)
    tray.open(show=False)
    try:
        # Check desktop window enumeration locally without sending names anywhere.
        win.visible_apps()
        win.screen()
        win.fixed_drives()
        # USB and Windows log access may be limited by local policy.
        safe_read(win.usb_devices)
        safe_read(win.failed_logons)
        safe_read(win.shutdown_records)
    finally:
        state.stop.set()
        tray.loop()
    return 0


def main():
    if sys.platform != "win32":
        raise SystemExit("Windows11Alert V3 requires Windows.")
    if sys.argv[1:] == ["--self-test"]:
        return self_test()
    DATA.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[RotatingFileHandler(DATA / "alert.log", maxBytes=250000,
                                                      backupCount=1, encoding="utf-8")])
    if len(sys.argv) == 3 and sys.argv[1] == "--configure":
        try:
            configure(Path(sys.argv[2]))
            return 0
        except Exception as exc:
            logging.error("Configuration failed (%s).", type(exc).__name__)
            return 2
    if len(sys.argv) != 1:
        return 2
    try:
        return serve()
    except Exception as exc:
        logging.error("Startup failed (%s).", type(exc).__name__)
        win.popup(f"Unable to start V3 ({type(exc).__name__}). See {DATA / 'alert.log'}", True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
