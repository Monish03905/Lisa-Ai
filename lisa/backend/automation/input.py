"""Mouse, keyboard and clipboard control with lazy pyautogui loading."""

from __future__ import annotations

import time

from backend.security.emergency import EMERGENCY

_module = None
_error: str | None = None


def _gui():
    global _module, _error
    if _module is not None:
        return _module
    try:
        import pyautogui

        pyautogui.FAILSAFE = True
        pyautogui.PAUSE = 0.05
        _module = pyautogui
    except Exception as exc:
        _error = f'Desktop input is unavailable: {exc}'
        raise RuntimeError(_error) from exc
    return _module


def available() -> tuple[bool, str]:
    global _error
    try:
        _gui()
        return True, ''
    except Exception as exc:
        return False, str(exc)


def _guard() -> None:
    EMERGENCY.check()


def screen_size() -> tuple[int, int]:
    gui = _gui()
    size = gui.size()
    return int(size.width), int(size.height)


def position() -> tuple[int, int]:
    point = _gui().position()
    return int(point.x), int(point.y)


def move(x: int, y: int, duration: float = 0.2) -> str:
    _guard()
    _gui().moveTo(int(x), int(y), duration=max(0.0, float(duration)))
    return f'Moved the pointer to {x}, {y}.'


def click(x: int | None = None, y: int | None = None, *, button: str = 'left', clicks: int = 1) -> str:
    _guard()
    gui = _gui()
    if x is not None and y is not None:
        gui.click(int(x), int(y), clicks=max(1, int(clicks)), interval=0.08, button=button)
    else:
        gui.click(clicks=max(1, int(clicks)), interval=0.08, button=button)
    return f'Clicked {button} {clicks}x' + (f' at {x}, {y}.' if x is not None else ' at the current pointer.')


def double_click(x: int | None = None, y: int | None = None) -> str:
    return click(x, y, clicks=2)


def scroll(amount: int) -> str:
    _guard()
    _gui().scroll(int(amount))
    return f'Scrolled {amount}.'


def drag(x1: int, y1: int, x2: int, y2: int, duration: float = 0.4) -> str:
    _guard()
    gui = _gui()
    gui.moveTo(int(x1), int(y1))
    gui.dragTo(int(x2), int(y2), duration=max(0.1, float(duration)), button='left')
    return f'Dragged from {x1}, {y1} to {x2}, {y2}.'


def press(key: str, presses: int = 1) -> str:
    _guard()
    _gui().press(key, presses=max(1, int(presses)), interval=0.05)
    return f'Pressed {key}.'


def hotkey(*keys: str) -> str:
    _guard()
    if not keys:
        raise ValueError('No keys provided.')
    _gui().hotkey(*keys)
    return f'Pressed {"+".join(keys)}.'


def type_text(text: str, interval: float = 0.01) -> str:
    _guard()
    if not text:
        return 'Nothing to type.'
    gui = _gui()
    if text.isascii():
        gui.write(text, interval=max(0.0, float(interval)))
    else:
        import pyperclip

        pyperclip.copy(text)
        time.sleep(0.1)
        gui.hotkey('ctrl', 'v')
    return f'Typed {len(text)} characters.'


def clipboard_get() -> str:
    import pyperclip

    return pyperclip.paste() or ''


def clipboard_set(text: str) -> str:
    import pyperclip

    pyperclip.copy(text)
    return f'Copied {len(text)} characters to the clipboard.'
