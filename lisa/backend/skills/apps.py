"""
Windows desktop application launcher for Lisa.

This module deliberately handles desktop applications separately
from browser/website commands so that commands such as
"open Notepad" do not get interpreted as websites.
"""

import os
import subprocess
from typing import Optional


APP_ALIASES = {
    "notepad": [
        "C:\\Windows\\System32\\notepad.exe",
        "C:\\Windows\\notepad.exe",
    ],

    "calculator": [
        "C:\\Windows\\System32\\calc.exe",
    ],

    "calc": [
        "C:\\Windows\\System32\\calc.exe",
    ],

    "file explorer": [
        "C:\\Windows\\explorer.exe",
    ],

    "explorer": [
        "C:\\Windows\\explorer.exe",
    ],

    "task manager": [
        "C:\\Windows\\System32\\Taskmgr.exe",
    ],

    "terminal": [
        "C:\\Windows\\System32\\wt.exe",
    ],

    "windows terminal": [
        "C:\\Windows\\System32\\wt.exe",
    ],

    "powershell": [
        "C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe",
    ],

    "command prompt": [
        "C:\\Windows\\System32\\cmd.exe",
    ],

    "cmd": [
        "C:\\Windows\\System32\\cmd.exe",
    ],

    "chrome": [
        os.path.expandvars(
            r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"
        ),
        os.path.expandvars(
            r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"
        ),
        os.path.expandvars(
            r"%LocalAppData%\Google\Chrome\Application\chrome.exe"
        ),
    ],

    "google chrome": [
        os.path.expandvars(
            r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"
        ),
        os.path.expandvars(
            r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"
        ),
        os.path.expandvars(
            r"%LocalAppData%\Google\Chrome\Application\chrome.exe"
        ),
    ],

    "edge": [
        os.path.expandvars(
            r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"
        ),
        os.path.expandvars(
            r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"
        ),
        os.path.expandvars(
            r"%LocalAppData%\Microsoft\Edge\Application\msedge.exe"
        ),
    ],

    "microsoft edge": [
        os.path.expandvars(
            r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"
        ),
        os.path.expandvars(
            r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"
        ),
        os.path.expandvars(
            r"%LocalAppData%\Microsoft\Edge\Application\msedge.exe"
        ),
    ],

    "vs code": [
        os.path.expandvars(
            r"%LocalAppData%\Programs\Microsoft VS Code\Code.exe"
        ),
        os.path.expandvars(
            r"%ProgramFiles%\Microsoft VS Code\Code.exe"
        ),
    ],

    "visual studio code": [
        os.path.expandvars(
            r"%LocalAppData%\Programs\Microsoft VS Code\Code.exe"
        ),
        os.path.expandvars(
            r"%ProgramFiles%\Microsoft VS Code\Code.exe"
        ),
    ],

    "vscode": [
        os.path.expandvars(
            r"%LocalAppData%\Programs\Microsoft VS Code\Code.exe"
        ),
        os.path.expandvars(
            r"%ProgramFiles%\Microsoft VS Code\Code.exe"
        ),
    ],

    "spotify": [
        os.path.expandvars(
            r"%AppData%\Spotify\Spotify.exe"
        ),
    ],

    "discord": [
        os.path.expandvars(
            r"%LocalAppData%\Discord\Update.exe"
        ),
    ],
}


PROCESS_ALIASES = {
    "notepad": ["notepad.exe"],
    "calculator": ["CalculatorApp.exe", "calc.exe"],
    "calc": ["CalculatorApp.exe", "calc.exe"],
    "chrome": ["chrome.exe"],
    "google chrome": ["chrome.exe"],
    "edge": ["msedge.exe"],
    "microsoft edge": ["msedge.exe"],
    "vs code": ["Code.exe"],
    "visual studio code": ["Code.exe"],
    "vscode": ["Code.exe"],
    "spotify": ["Spotify.exe"],
    "discord": ["Discord.exe"],
    "file explorer": ["explorer.exe"],
    "explorer": ["explorer.exe"],
    "task manager": ["Taskmgr.exe"],
    "terminal": ["WindowsTerminal.exe", "wt.exe"],
    "windows terminal": ["WindowsTerminal.exe", "wt.exe"],
    "powershell": ["powershell.exe"],
    "command prompt": ["cmd.exe"],
    "cmd": ["cmd.exe"],
}


def _normalize(name: str) -> str:
    return " ".join(str(name).strip().lower().split())


def _start_menu_app(name: str) -> Optional[str]:
    """
    Try to find an installed Windows application through Start Menu.
    """

    target = _normalize(name)

    ps_script = (
        "$apps = Get-StartApps; "
        "$match = $apps | Where-Object { "
        "$_.Name -like '*"
        + target.replace("'", "''")
        + "*' "
        "} | Select-Object -First 1; "
        "if ($match) { "
        "Write-Output $match.AppID "
        "}"
    )

    try:
        result = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                ps_script,
            ],
            capture_output=True,
            text=True,
            timeout=5,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )

        app_id = result.stdout.strip()

        if app_id:
            return app_id

    except Exception:
        pass

    return None


def open_application(name: str) -> str:
    """
    Open a Windows desktop application.

    Returns a human-readable result for Lisa.
    """

    normalized = _normalize(name)

    if not normalized:
        return "I need an application name."

    # Windows Settings
    if normalized in {
        "settings",
        "windows settings",
        "system settings",
    }:
        try:
            os.startfile("ms-settings:")
            return "Opened Windows Settings."
        except Exception as exc:
            return f"Could not open Settings: {exc}"

    # First try known applications.
    paths = APP_ALIASES.get(normalized, [])

    for path in paths:
        if os.path.exists(path):
            try:
                os.startfile(path)
                return f"Opened {name}."
            except Exception as exc:
                return f"Could not open {name}: {exc}"

    # Try executable directly through Windows PATH.
    try:
        subprocess.Popen(
            [normalized],
            shell=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return f"Opened {name}."
    except Exception:
        pass

    # Try Start Menu.
    app_id = _start_menu_app(normalized)

    if app_id:
        try:
            subprocess.Popen(
                [
                    "explorer.exe",
                    f"shell:AppsFolder\\{app_id}",
                ]
            )
            return f"Opened {name}."
        except Exception:
            pass

    return (
        f"I couldn't find the desktop application '{name}'. "
        "It may not be installed or may need another alias."
    )


def close_application(name: str) -> str:
    """
    Safely close a known Windows application.
    """

    normalized = _normalize(name)

    process_names = PROCESS_ALIASES.get(normalized)

    if not process_names:
        return (
            f"I don't have a safe process mapping for '{name}' yet."
        )

    closed = False

    for process_name in process_names:
        try:
            result = subprocess.run(
                [
                    "taskkill",
                    "/IM",
                    process_name,
                    "/T",
                ],
                capture_output=True,
                text=True,
                timeout=5,
            )

            if result.returncode == 0:
                closed = True

        except Exception:
            pass

    if closed:
        return f"Closed {name}."

    return f"I couldn't close {name}; it may not be running or may need you to handle a save prompt."
