<h1 align="center">Windows11Alert</h1>

<p align="center">
  Get Windows alerts in Telegram, check your PC from your phone, and send reminders to your desktop.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/version-3.0.3-218739" alt="Version 3.0.3" />
  <img src="https://img.shields.io/badge/Windows-11-0078D4" alt="Windows 11" />
  <img src="https://img.shields.io/badge/Telegram-Bot%20API-229ED9" alt="Telegram Bot API" />
  <img src="https://img.shields.io/badge/build-Python%203.11%2B-3776AB" alt="Build with Python 3.11 or newer" />
  <img src="https://img.shields.io/badge/installer-Inno%20Setup%206-7253A6" alt="Inno Setup 6" />
</p>

<p align="center">
  <a href="https://github.com/TutorialsAndroid/Windows11Alert/releases"><strong>GitHub Releases</strong></a> ·
  <a href="#install">Install</a> ·
  <a href="#upgrade">Upgrade</a> ·
  <a href="#commands">Commands</a> ·
  <a href="#build-from-source">Build from source</a> ·
  <a href="#troubleshooting">Troubleshooting</a>
</p>

Windows11Alert runs in the Windows notification area. It sends a report when the app starts, checks the previous shutdown, and watches for screen locks, USB changes, failed sign-ins, low battery and low disk space. Commands work while the PC is awake, a user is signed in and the app is online.

> [!WARNING]
> **Force shutdown no longer asks for confirmation.** In V3.0.3, sending `/shutdown` or tapping **Force shutdown** starts a 30-second countdown. The Telegram warning asks “Are you sure?” but the PC will shut down unless you cancel. Anyone using the PC could lose unsaved work. Use `/status` to test the connection.

## Install

Look for **Windows11Alert_V3_Setup.exe** under **v3.0.3 → Assets** on [GitHub Releases](https://github.com/TutorialsAndroid/Windows11Alert/releases). If you have the source ZIP or the installer is unavailable, [build the installer](#build-from-source) first. The packaged app needs no separate Python installation.

Already using Windows11Alert? Follow the [upgrade instructions](#upgrade) before running Setup.

### 1. Connect a private Telegram chat

1. Open [@BotFather](https://t.me/BotFather) in Telegram. Send `/newbot` and follow the prompts to choose a name and username.
2. Save the **bot token** privately. Use a dedicated bot for this PC. Only one app should read updates from it.
3. Open your new bot's private chat and tap **Start**. You need your **positive numeric chat ID**. A username, group ID or channel name won't work.

<details>
<summary><strong>Find your private chat ID with Windows PowerShell</strong></summary>

Close any app using this bot first. Paste the whole block into Windows PowerShell. Enter the token at the masked prompt, then send the generated `pc-…` message to your new bot from your own Telegram account. Press Enter in PowerShell and copy the number it prints.

```powershell
& {
    $secret = Read-Host 'Bot token' -AsSecureString
    $token = [System.Net.NetworkCredential]::new('', $secret).Password.Trim()
    $marker = 'pc-' + [guid]::NewGuid().ToString('N').Substring(0, 8)
    [void](Read-Host "Send $marker in your bot's private chat, then press Enter")
    try {
        $uri = "https://api.telegram.org/bot$token/getUpdates"
        $updates = Invoke-RestMethod -Uri $uri -Method Post -TimeoutSec 15 -ErrorAction Stop
        $entry = $updates.result | Where-Object {
            $_.message.chat.type -eq 'private' -and
            $_.message.text -ceq $marker -and
            $_.message.from.id -eq $_.message.chat.id
        } | Select-Object -Last 1
        if ($entry) {
            $entry.message.chat.id
        } else {
            Write-Warning 'No match. Check the chat and try again with a new code.'
        }
    } catch {
        Write-Warning 'Check the token, connection and other bot listeners.'
    }
}
```

The lookup uses Telegram's [getUpdates](https://core.telegram.org/bots/api#getupdates). A bot with an active webhook cannot use this method. Send only the generated message in Telegram. Keep the token private.

</details>

### 2. Run Setup

1. Run `Windows11Alert_V3_Setup.exe` under the Windows account you use every day.
2. On **Connect your private Telegram chat**, enter the token and chat ID. Double-check the ID before continuing. That chat will receive PC details and can control the PC.
3. Leave **Start Windows11Alert when I sign in** selected for automatic monitoring. The desktop shortcut is optional.
4. Finish with **Start Windows11Alert V3.0.3 now** selected.

### 3. Verify the connection

Send `/menu` to display the buttons, `/status` to check the PC name and screen state, then `/alerts` to verify **V3.0.3** and see which monitors are available. On Windows, right-click the **Windows11Alert V3.0.3** tray icon and choose **Monitoring status**. Check the taskbar’s hidden icons if you don't see it.

<details>
<summary>Example startup report</summary>

```text
🟢 Windows11Alert V3.0.3 started • OFFICE-PC
User Alex
Windows 11 • 10.0.26100 • AMD64
Intel64 Family 6 Model 154 Stepping 3, GenuineIntel
RAM 6.4 of 16.0 GiB in use
Windows boot • 2026-12-23 08:42:13
Local IP 192.168.1.20
Public IP 203.0.113.42
Use /menu for buttons, /lock to lock the PC or /remind Take a break for a popup.
```

</details>

## Upgrade

| Current version | Before running V3.0.3 Setup | Telegram settings |
| --- | --- | --- |
| V3.0.0 to V3.0.2 | Choose **Exit Windows11Alert** from the tray. Keep V3 installed and run Setup under the same Windows account. | When Setup offers to reuse saved settings, leave **both fields blank**. Enter both values to change them. |
| V1 or V2 | Save your credentials privately. Disable the old entry in **Task Manager → Startup apps** and close the old process. V2 can block V3 from starting. | Enter both values during Setup. V3 leaves the old plaintext `.env` file in place. |

After upgrading, send `/menu` to refresh the buttons and `/alerts` to check the version. Keep older copies disabled if they use the same bot.

## Commands

| Telegram command | What happens |
| --- | --- |
| `/start`, `/menu`, `/help` | Show the controls and command guide. |
| `/status` | Check screen state, system usage, storage, uptime and monitoring status. |
| `/alerts`, `/settings` | View monitor availability and alert thresholds. |
| `/cpu`, `/ram`, `/disk`, `/battery` | Check one resource. |
| `/uptime`, `/lastboot` | See time since boot or review boot and shutdown details. |
| `/lock` | Request a screen lock. Wait for the separate lock alert. Unlock locally through Windows. |
| `/remind Take a break` | Display a desktop reminder. Send `/remind` alone to get a prompt. |
| `/shutdown` | Start a forced shutdown after a 30-second countdown. |
| `/cancel` | Cancel the current shutdown before Windows takes over. |

### Desktop reminders

Send `/remind Call the dentist before 5 pm` to display that text immediately. Times in the message are plain text. You can also tap **Remind** and reply directly to the prompt within five minutes.

Reminders wait while the PC is locked and stay visible until someone clicks **OK**. Each can contain up to 500 characters. Five more can wait in memory behind the active reminder. Exiting the app clears the queue.

### Force shutdown and cancellation

The Telegram warning lists the PC name and apps with visible desktop windows. It groups duplicate names and omits background services, document titles, paths and browser tabs. The list cannot tell you which files have unsaved changes.

- The timer starts when Telegram accepts the warning. Your phone may receive it later. There is no desktop prompt. The old `/confirm` command has no effect.
- To stop the countdown, tap **Cancel shutdown** on the current warning, send `/cancel` or choose **Cancel shutdown** from the tray. The cancellation must reach the app before it hands control to Windows.
- The app cancels if it cannot inspect the desktop, send the warning or keep polling Telegram, or if the app exits or Windows reports sleep or resume. It checks for cancellations once more before [forcing apps to close](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/shutdown).

`/forceshutdown` and `/force_shutdown` have the same effect as `/shutdown`.

## Automatic alerts

| Event | When you receive a message |
| --- | --- |
| App startup | At sign-in if enabled, or whenever you launch the app manually. The report includes the Windows boot time. |
| Previous shutdown or restart | On the next launch, when the app finds a new System event with ID 1074, 6006 or 6008. Recorded times can differ from the actual power-off time. |
| Screen lock or unlock | When Windows reports a session change or the app detects it during a check. |
| USB connection or removal | On device changes and checks about every three seconds. Brief connections may be missed. |
| Failed sign-ins | The app checks [Security event 4625](https://learn.microsoft.com/en-us/previous-versions/windows/it-pro/windows-10/security/threat-protection/auditing/event-4625) every 15 seconds and groups failures by logon type. Service and network attempts can count too. |
| Low battery | At 20% or less while unplugged. The alert resets at 25%. |
| Low disk space | At 10% free or less on each fixed drive. The alert resets at 13% free. |

## Build from source

Use **`build_v3.py`** to package and test the app. The same script can also build the installer.

Use **Windows**, [Python 3.11 or newer](https://www.python.org/downloads/windows/) with `pip` and `venv`, and internet access to download packages. Install [Inno Setup 6](https://jrsoftware.org/isdl.php) if you want the installer. You can build the app EXE without it.

Extract the entire V3.0.3 ZIP. Open **Command Prompt** in the folder containing `build_v3.py` and run these commands.

```bat
py --version
py build_v3.py
```

If `py` is unavailable, use `python build_v3.py`. To select a specific installed interpreter, use a command such as `py -3.12 build_v3.py`. No bot credentials or manual package installation are needed for the build.

### What build_v3.py does

| Step | What the builder checks or creates |
| --- | --- |
| 1. Prepare | Creates a temporary virtual environment inside `dist`, installs `psutil`, `requests`, `python-dotenv`, `pywin32` and `pyinstaller`, then checks imports, RAM and boot time. |
| 2. Test | Runs the 52 offline tests in `test_v3.py`. |
| 3. Package | Builds a single windowed executable with PyInstaller. Add `icons\alert.ico` before building to use a custom icon. |
| 4. Inspect | Checks the packaged modules and native extensions, including `psutil` and the Windows bindings. |
| 5. Validate | Starts the new EXE with `--self-test` and a 120-second timeout. Only a passing EXE replaces the previous file in `dist`. |
| 6. Compile | Looks for `ISCC.exe` in standard Inno Setup 6 folders and on `PATH`. If found, it compiles `Windows11Alert_V3.iss`. |

The local self-test checks Windows functions including protected storage, desktop window enumeration and the reminder API. It never sends Telegram messages, locks the PC or requests shutdown.

| Console result | What to do next |
| --- | --- |
| `EXE OK` | The tested app is at `dist\Windows11Alert_V3.exe`. If the compiler was missing, open `Windows11Alert_V3.iss` in Inno Setup 6 and choose **Build → Compile**. |
| `BUILD OK` | Run `Output\Windows11Alert_V3_Setup.exe` and follow [Install](#install) or [Upgrade](#upgrade). The builder does not start Setup automatically. |
| `BUILD FAILED` | Fix the first reported error and rerun the builder. An older installer may still be in `Output`. |

### Project files

| File | Purpose |
| --- | --- |
| `Windows11Alert_V3.py` | Starts the app, handles Telegram updates and runs the monitors. |
| `alert_core.py` | Checks command permissions, formats messages and defines alert rules. Change `BATTERY_LOW` or `DISK_LOW` here and rebuild to customize thresholds. |
| `win_bridge.py` | Connects to Windows APIs, event logs, the tray and protected storage. |
| `test_v3.py` | Tests commands, alerts and safety checks offline. |
| `build_v3.py` | Builds and verifies the EXE and invokes the installer compiler. |
| `Windows11Alert_V3.iss` | Defines per-user setup, shortcuts, startup and uninstall behavior. |

### Run locally without packaging

Exit any installed copy first. If you have no saved V3 settings, create a plaintext `.env` beside `Windows11Alert_V3.py` using your own values.

```dotenv
TELEGRAM_BOT_TOKEN=your_bot_token_here
TELEGRAM_CHAT_ID=your_positive_private_chat_id
```

Run these commands from the source folder in Command Prompt.

```bat
py -m venv .venv
.venv\Scripts\python.exe -m pip install requests psutil python-dotenv pywin32
.venv\Scripts\python.exe test_v3.py
.venv\Scripts\python.exe Windows11Alert_V3.py
```

A standalone EXE can also read `.env` from its own folder. Saved V3 settings take priority. Keep `.env` out of Git. Running the script directly leaves your Windows startup settings unchanged.

## Privacy and local files

The bot accepts commands only when both the private chat and the human sender match your configured ID. It ignores edited, forwarded, group and pre-launch messages. Commands expire after 60 seconds, or 15 seconds for shutdown requests. A command cannot wake a sleeping PC. Pending alerts can be lost during long outages or when the app exits.

Startup reports include the PC name, Windows username, system details and IP addresses. The public IP lookup contacts `api.ipify.org`. Telegram receives reports, commands and open app names in shutdown warnings. Protect your Telegram account. If the token leaks, revoke it through BotFather and rerun Setup with the replacement token and your private chat ID.

| Location | Contents |
| --- | --- |
| `%LOCALAPPDATA%\Programs\Windows11Alert_V3` | Default installation folder. |
| `%LOCALAPPDATA%\Windows11Alert_V3` | `settings.dat`, `alert.log`, rotated logs and the last reported event identifiers. |
| `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` | Optional `Windows11Alert_V3` sign-in entry managed by Setup. |

Setup passes new credentials through a temporary file and removes it after configuration. The app protects `settings.dat` with [Windows DPAPI](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata) for your account. Other software running as you may be able to decrypt it.

<details>
<summary>Recommended .gitignore entries</summary>

```gitignore
.env
settings.dat
settings.tmp
alert.log*
shutdown.txt
security.txt
.venv/
__pycache__/
build/
dist/
Output/
*.spec
```

</details>

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| No reply to `/status` | Check the tray, internet connection, PC clock and private chat ID. Allow about 30 seconds for the first poll, then send a fresh command. Check `%LOCALAPPDATA%\Windows11Alert_V3\alert.log`. |
| Telegram conflict or HTTP 409 | Stop other copies using this bot. Use a dedicated bot without a webhook, then restart V3. |
| Setup says the app is running | Choose **Exit Windows11Alert** in the tray and close any V2 process before retrying. |
| Failed sign-ins unavailable | Check `/alerts`. Windows must record failed logons and your account must be able to read the Security log. Other monitors can keep running. |
| `No module named 'psutil'` | Rebuild with `py build_v3.py`. Verify that the import and archive checks pass, then run the newly built installer. |
| Only the EXE was built | Install Inno Setup 6 and rerun the builder, or compile the `.iss` file manually. |

## Uninstall

Choose **Exit Windows11Alert** in the tray, then open **Settings → Apps → Installed apps → Windows11Alert V3 → Uninstall**. The Inno Setup uninstaller removes the installed app, startup entry, protected settings, logs and event markers. Delete any plaintext `.env` files you created separately. V3 requires no separate `uninstaller.exe`.

## Contributing

[Report a bug or suggest a feature](https://github.com/TutorialsAndroid/Windows11Alert/issues). Include the app version, Windows version and steps to reproduce the issue. Remove tokens, chat IDs, usernames and IP addresses from screenshots and logs.

## License

This project is free to use and modify.

Built by [TutorialsAndroid](https://github.com/TutorialsAndroid) with Python, the Telegram Bot API, PyInstaller and Inno Setup.
