import os
import platform
import subprocess
import webbrowser
import psutil
import pyautogui
import screen_brightness_control as sbc
from typing import Dict


def get_system_stats() -> Dict[str, object]:
    from backend.skills.hardware import get_disk_summary, get_gpu_stats

    battery = psutil.sensors_battery()
    stats: Dict[str, object] = {
        'cpu_percent': psutil.cpu_percent(interval=0.5),
        'memory_total': psutil.virtual_memory().total,
        'memory_used': psutil.virtual_memory().used,
        'memory_percent': psutil.virtual_memory().percent,
        'battery_percent': battery.percent if battery else None,
        'is_plugged': battery.power_plugged if battery else None,
        'disk': get_disk_summary(),
        'gpu': get_gpu_stats(),
    }
    return stats


def open_application(app_name: str) -> str:
    cleaned = app_name.lower().strip()
    if 'notepad' in cleaned:
        if platform.system() == 'Windows':
            os.startfile('notepad.exe')
            return 'Opening Notepad.'
    if 'calculator' in cleaned:
        if platform.system() == 'Windows':
            subprocess.Popen(['calc.exe'])
            return 'Opening Calculator.'
    if 'browser' in cleaned or 'chrome' in cleaned or 'edge' in cleaned:
        webbrowser.open('https://www.google.com')
        return 'Opening browser.'
    return f'I could not locate an application named {app_name}.'


def shutdown() -> str:
    if platform.system() == 'Windows':
        subprocess.Popen(['shutdown', '/s', '/t', '15'])
    elif platform.system() == 'Darwin':
        subprocess.Popen(['sudo', 'shutdown', '-h', 'now'])
    else:
        subprocess.Popen(['shutdown', '-h', 'now'])
    return 'Executing shutdown sequence.'


def restart() -> str:
    if platform.system() == 'Windows':
        subprocess.Popen(['shutdown', '/r', '/t', '15'])
    elif platform.system() == 'Darwin':
        subprocess.Popen(['sudo', 'shutdown', '-r', 'now'])
    else:
        subprocess.Popen(['shutdown', '-r', 'now'])
    return 'Rebooting system now.'


def adjust_volume(command: str) -> str:
    if 'up' in command or 'increase' in command:
        pyautogui.press('volumeup')
        return 'Increasing volume.'
    if 'down' in command or 'decrease' in command:
        pyautogui.press('volumedown')
        return 'Decreasing volume.'
    if 'mute' in command:
        pyautogui.press('volumemute')
        return 'Toggling mute.'
    return 'Volume command received.'


def adjust_brightness(command: str) -> str:
    try:
        current = sbc.get_brightness()[0]
        if 'up' in command or 'increase' in command:
            sbc.set_brightness(min(current + 10, 100))
            return 'Increasing screen brightness.'
        if 'down' in command or 'decrease' in command:
            sbc.set_brightness(max(current - 10, 0))
            return 'Decreasing screen brightness.'
        return 'Brightness control acknowledged.'
    except Exception:
        return 'Unable to change brightness on this device.'


def execute_system_command(command: str) -> str:
    from backend.skills.browser import open_website_from_command, web_search_from_command
    from backend.skills.hardware import (
        cpu_from_command,
        disk_from_command,
        gpu_from_command,
        system_temps_from_command,
    )
    from backend.skills.whatsapp import whatsapp_from_command

    lowered = command.lower()
    whatsapp = whatsapp_from_command(command)
    if whatsapp:
        return whatsapp
    disk = disk_from_command(lowered)
    if disk:
        return disk
    gpu = gpu_from_command(lowered)
    if gpu:
        return gpu
    cpu = cpu_from_command(lowered)
    if cpu:
        return cpu
    temps = system_temps_from_command(lowered)
    if temps:
        return temps
    site = open_website_from_command(lowered)
    if site:
        return site
    search = web_search_from_command(lowered)
    if search:
        return search
    if 'shutdown' in lowered:
        return shutdown()
    if 'restart' in lowered:
        return restart()
    if 'open' in lowered or 'launch' in lowered:
        return open_application(command)
    if 'volume' in lowered:
        return adjust_volume(command)
    if 'brightness' in lowered:
        return adjust_brightness(command)
    return 'Command acknowledged. Try "open YouTube" or "search for Python tutorials".'
