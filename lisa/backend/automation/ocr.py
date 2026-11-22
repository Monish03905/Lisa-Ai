"""Optional OCR. Requires the pytesseract package and a Tesseract binary."""

from __future__ import annotations

import shutil
from pathlib import Path


def available() -> tuple[bool, str]:
    try:
        import pytesseract  # noqa: F401
    except ImportError:
        return False, 'OCR needs the optional pytesseract package (pip install pytesseract).'
    if not shutil.which('tesseract'):
        return False, 'Tesseract is not installed or not on PATH. Install it from UB-Mannheim/tesseract.'
    return True, ''


def extract_text(path: str | Path, language: str = 'eng') -> str:
    ok, reason = available()
    if not ok:
        raise RuntimeError(reason)
    import pytesseract
    from PIL import Image

    image = Image.open(path)
    text = pytesseract.image_to_string(image, lang=language)
    return text.strip()
