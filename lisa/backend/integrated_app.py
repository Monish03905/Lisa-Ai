"""
Lisa integrated desktop agent — always listening for "Hey Lisa", no web UI required.

  python run.py
  python -m backend.integrated_app
"""

from __future__ import annotations

import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config import ASSISTANT_NAME, LHM_AUTO_START, USER_NAME
from backend.monitor import start_gpu_monitor
from backend.skills.libre_hardware import ensure_lhm_running, lhm_available


def _start_tray():
    try:
        import pystray
        from PIL import Image, ImageDraw

        def _icon_image():
            img = Image.new('RGB', (64, 64), color=(2, 9, 18))
            draw = ImageDraw.Draw(img)
            draw.ellipse((8, 8, 56, 56), outline=(56, 189, 248), width=3)
            draw.text((22, 20), 'L', fill=(103, 232, 249))
            return img

        lhm = 'LHM OK' if lhm_available() else 'LHM off'

        def on_quit(icon, _item):
            icon.stop()

        menu = pystray.Menu(
            pystray.MenuItem(f'{ASSISTANT_NAME} listening', None, enabled=False),
            pystray.MenuItem(lhm, None, enabled=False),
            pystray.MenuItem('Quit Lisa', on_quit),
        )
        icon = pystray.Icon('lisa', _icon_image(), f'{ASSISTANT_NAME} — say Hey {ASSISTANT_NAME}', menu)

        thread = threading.Thread(target=icon.run, name='lisa-tray', daemon=True)
        thread.start()
    except Exception:
        pass


def prepare_desktop_services(*, tray: bool = True) -> None:
    print(f'Lisa integrated mode — say "Hey {ASSISTANT_NAME}" anytime.')
    if LHM_AUTO_START:
        if ensure_lhm_running():
            print('LibreHardwareMonitor: connected.')
        else:
            print('LibreHardwareMonitor: not running (set LHM_EXE_PATH or enable Remote Web Server).')
    elif lhm_available():
        print('LibreHardwareMonitor: connected.')

    start_gpu_monitor()
    if tray:
        _start_tray()

def run_integrated(*, tray: bool = True) -> None:
    prepare_desktop_services(tray=tray)
    from backend.core.services import AssistantContext
    from backend.assistant import LisaAssistant

    context = AssistantContext()
    try:
        LisaAssistant(services=context).run()
    finally:
        context.close()


def main():
    run_integrated()


if __name__ == '__main__':
    main()
