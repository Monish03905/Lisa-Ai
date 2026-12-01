"""Optional offline speech-to-text using Vosk.

Enabled only when a Vosk model folder is configured (VOSK_MODEL_PATH) and the
`vosk` package is installed. No cloud calls are made in this mode.
"""

from __future__ import annotations

import json
import threading
from pathlib import Path


class LocalSTT:
    def __init__(self, model_path: str | Path) -> None:
        self.model_path = Path(model_path)
        self._model = None
        self._lock = threading.Lock()

    def available(self) -> tuple[bool, str]:
        if not str(self.model_path).strip():
            return False, 'VOSK_MODEL_PATH is not set.'
        if not self.model_path.is_dir():
            return False, f'Vosk model folder not found: {self.model_path}'
        try:
            import vosk  # noqa: F401
        except Exception:
            return False, 'The vosk package is not installed (pip install vosk).'
        return True, ''

    def _load(self):
        if self._model is None:
            import vosk

            vosk.SetLogLevel(-1)
            self._model = vosk.Model(str(self.model_path))
        return self._model

    def transcribe(self, audio) -> str:
        if not self.available()[0]:
            return ''
        import vosk

        raw = audio.get_raw_data(convert_rate=16000, convert_width=2)
        with self._lock:
            model = self._load()
            recognizer = vosk.KaldiRecognizer(model, 16000)
            recognizer.AcceptWaveform(bytes(raw))
            result = json.loads(recognizer.FinalResult() or '{}')
        return str(result.get('text', '') or '').strip()
