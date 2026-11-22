"""Windows global hotkey listener for push-to-dictate capture."""
from __future__ import annotations

import ctypes
import threading
from ctypes import wintypes

MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
VK_SPACE = 0x20
WM_HOTKEY = 0x0312


class GlobalDictationHotkey:
    """Register Ctrl+Shift+Space without installing a keyboard hook or admin rights."""
    def __init__(self, callback):
        self.callback = callback
        self.thread = None
        self.ready = threading.Event()
        self.error: str | None = None

    def start(self) -> None:
        self.thread = threading.Thread(target=self._loop, name="lisa-dictation-hotkey", daemon=True)
        self.thread.start()
        self.ready.wait(timeout=3)
        if self.error:
            raise RuntimeError(self.error)

    def _loop(self) -> None:
        user32 = ctypes.windll.user32
        if not user32.RegisterHotKey(None, 731, MOD_CONTROL | MOD_SHIFT, VK_SPACE):
            self.error = "Ctrl+Shift+Space is already registered by another app."
            self.ready.set()
            return
        self.ready.set()
        msg = wintypes.MSG()
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_HOTKEY and msg.wParam == 731:
                    self.callback()
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        finally:
            user32.UnregisterHotKey(None, 731)


def paste_text(text: str) -> None:
    """Paste recognized text into the currently focused Windows application."""
    import pyperclip

    if not text.strip():
        return
    pyperclip.copy(text.strip())
    user32 = ctypes.windll.user32
    user32.keybd_event(0x11, 0, 0, 0)       # Ctrl down
    user32.keybd_event(0x56, 0, 0, 0)       # V down
    user32.keybd_event(0x56, 0, 2, 0)       # V up
    user32.keybd_event(0x11, 0, 2, 0)       # Ctrl up
