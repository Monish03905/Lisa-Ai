"""
Lisa — integrated voice assistant (always listening for "Hey Lisa").

  python run.py                 # Native Lisa window + voice listener
  python run.py --no-tray
  python run.py --minimized     # Start the window minimized (used at sign-in)
  python run.py --headless
"""

from __future__ import annotations

import argparse
import ctypes
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
_INSTANCE_HANDLE = None
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _acquire_single_instance() -> bool:
    """Prevent competing app windows/listeners in the same Windows session."""
    global _INSTANCE_HANDLE
    if os.name != "nt":
        return True
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    create_mutex = kernel32.CreateMutexW
    create_mutex.argtypes = (ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p)
    create_mutex.restype = ctypes.c_void_p
    close_handle = kernel32.CloseHandle
    close_handle.argtypes = (ctypes.c_void_p,)
    close_handle.restype = ctypes.c_bool
    ctypes.set_last_error(0)
    handle = create_mutex(None, False, "Local\\Lisa.DesktopAssistant.Singleton")
    if not handle:
        return True
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        close_handle(handle)
        return False
    _INSTANCE_HANDLE = handle
    return True


def main():
    parser = argparse.ArgumentParser(description='Lisa voice assistant')
    parser.add_argument('--no-tray', action='store_true', help='Disable system tray icon')
    parser.add_argument('--minimized', action='store_true', help='Start the native window minimized')
    parser.add_argument('--enroll-voice', action='store_true', help='Record and save your local speaker profile')
    parser.add_argument('--headless', action='store_true', help='Run voice listener without the native window')
    args = parser.parse_args()

    if args.enroll_voice:
        from backend.speaker_auth import enroll_from_microphone
        print(enroll_from_microphone())
        return

    if not _acquire_single_instance():
        print("Lisa is already running in this Windows session.")
        return

    if args.headless:
        from backend.integrated_app import run_integrated
        run_integrated(tray=not args.no_tray)
    else:
        from backend.desktop_app import run_app
        run_app(tray=not args.no_tray, minimized=args.minimized)


if __name__ == '__main__':
    main()
