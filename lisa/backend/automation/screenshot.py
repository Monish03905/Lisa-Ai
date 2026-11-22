"""Screen capture helpers."""

from __future__ import annotations

import time
from pathlib import Path

from config import SCREENSHOT_DIR


def capture(path: str | Path | None = None, region: tuple[int, int, int, int] | None = None) -> Path:
    from PIL import ImageGrab

    target = Path(path) if path else SCREENSHOT_DIR / f'screenshot-{time.strftime("%Y%m%d-%H%M%S")}.png'
    target.parent.mkdir(parents=True, exist_ok=True)
    image = ImageGrab.grab(bbox=region, include_layered_windows=True, all_screens=True)
    image.save(target)
    return target


def capture_for_model() -> Path:
    return capture()
