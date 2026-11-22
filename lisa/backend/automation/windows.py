"""Window enumeration and control using the Windows API directly."""

from __future__ import annotations

import ctypes
import os
from dataclasses import dataclass

import psutil

SW_MINIMIZE = 6
SW_MAXIMIZE = 3
SW_RESTORE = 9
WM_CLOSE = 0x0010

if os.name == 'nt':
    _user32 = ctypes.windll.user32
else:
    _user32 = None


@dataclass
class WindowInfo:
    handle: int
    title: str
    pid: int
    process: str

    def as_dict(self) -> dict:
        return {'handle': self.handle, 'title': self.title, 'pid': self.pid, 'process': self.process}


def _process_name(pid: int) -> str:
    try:
        return psutil.Process(pid).name()
    except (psutil.Error, ValueError):
        return ''


def _title(handle: int) -> str:
    length = _user32.GetWindowTextLengthW(handle)
    if length <= 0:
        return ''
    buffer = ctypes.create_unicode_buffer(length + 1)
    _user32.GetWindowTextW(handle, buffer, length + 1)
    return buffer.value.strip()


def list_windows(*, visible_only: bool = True) -> list[WindowInfo]:
    if _user32 is None:
        return []
    windows: list[WindowInfo] = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def _callback(handle, _param):
        if visible_only and not _user32.IsWindowVisible(handle):
            return True
        title = _title(handle)
        if not title:
            return True
        pid = ctypes.c_ulong()
        _user32.GetWindowThreadProcessId(handle, ctypes.byref(pid))
        windows.append(WindowInfo(int(handle), title, int(pid.value), _process_name(int(pid.value))))
        return True

    _user32.EnumWindows(_callback, 0)
    return windows


def find_window(query: str) -> WindowInfo | None:
    needle = str(query or '').strip().casefold()
    if not needle:
        return None
    matches = [
        window for window in list_windows()
        if needle in window.title.casefold() or needle in window.process.casefold()
    ]
    if not matches:
        return None
    matches.sort(key=lambda window: (not window.title.casefold().startswith(needle), len(window.title)))
    return matches[0]


def active_window() -> WindowInfo | None:
    if _user32 is None:
        return None
    handle = _user32.GetForegroundWindow()
    if not handle:
        return None
    pid = ctypes.c_ulong()
    _user32.GetWindowThreadProcessId(handle, ctypes.byref(pid))
    return WindowInfo(int(handle), _title(handle), int(pid.value), _process_name(int(pid.value)))


def _require_windows() -> None:
    if _user32 is None:
        raise RuntimeError('Window control is only available on Windows.')


def activate(query: str) -> str:
    _require_windows()
    window = find_window(query)
    if window is None:
        return f'I could not find a window matching "{query}".'
    if _user32.IsIconic(window.handle):
        _user32.ShowWindow(window.handle, SW_RESTORE)
    _user32.ShowWindow(window.handle, SW_RESTORE)
    _user32.BringWindowToTop(window.handle)
    _user32.SetForegroundWindow(window.handle)
    return f'Activated {window.title}.'


def minimize(query: str) -> str:
    _require_windows()
    window = find_window(query)
    if window is None:
        return f'I could not find a window matching "{query}".'
    _user32.ShowWindow(window.handle, SW_MINIMIZE)
    return f'Minimized {window.title}.'


def maximize(query: str) -> str:
    _require_windows()
    window = find_window(query)
    if window is None:
        return f'I could not find a window matching "{query}".'
    _user32.ShowWindow(window.handle, SW_MAXIMIZE)
    return f'Maximized {window.title}.'


def close(query: str) -> str:
    _require_windows()
    window = find_window(query)
    if window is None:
        return f'I could not find a window matching "{query}".'
    _user32.PostMessageW(window.handle, WM_CLOSE, 0, 0)
    return f'Asked {window.title} to close.'


def describe_windows(limit: int = 12) -> str:
    windows = list_windows()
    if not windows:
        return 'No visible application windows were found (or window control is unavailable).'
    seen: set[str] = set()
    lines: list[str] = []
    for window in windows:
        key = window.title.casefold()
        if key in seen:
            continue
        seen.add(key)
        lines.append(f'- {window.title} ({window.process or "unknown"})')
        if len(lines) >= limit:
            break
    return 'Open windows:\n' + '\n'.join(lines)
