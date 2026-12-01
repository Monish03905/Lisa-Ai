"""Microphone capture and multilingual speech recognition."""

from __future__ import annotations

import time
from dataclasses import dataclass

import speech_recognition as sr

from backend.voice.language import speech_language_tags
from backend.voice.local_stt import LocalSTT
from config import LANGUAGE_AUTO, STT_ENGINE, VOSK_MODEL_PATH


@dataclass
class ListenResult:
    text: str
    language: str
    audio: object | None = None
    engine: str = 'google'
    latency_ms: float = 0.0


def _rms(raw: bytes) -> int:
    if not raw:
        return 0
    try:
        import audioop

        return audioop.rms(raw, 2)
    except Exception:
        return 0


class Listener:
    def __init__(self, *, on_status=None, languages: list[str] | None = None) -> None:
        self.on_status = on_status
        self.languages = speech_language_tags(languages)
        self.recognizer = sr.Recognizer()
        self.recognizer.dynamic_energy_threshold = True
        self.recognizer.pause_threshold = 0.7
        self.recognizer.phrase_threshold = 0.3
        self.recognizer.non_speaking_duration = 0.5
        self.microphone = None
        self.stt_engine = (STT_ENGINE or 'auto').strip().lower()
        self.local_stt = LocalSTT(VOSK_MODEL_PATH) if VOSK_MODEL_PATH else None
        self.last_latency_ms = 0.0
        self.last_engine = ''

    def _status(self, text: str) -> None:
        if self.on_status is not None:
            try:
                self.on_status(text)
            except Exception:
                pass

    def _mic(self):
        if self.microphone is None:
            self.microphone = sr.Microphone()
        return self.microphone

    # ------------------------------------------------------------------
    # Diagnostics
    # ------------------------------------------------------------------
    def local_available(self) -> tuple[bool, str]:
        if self.local_stt is None:
            return False, 'VOSK_MODEL_PATH is not set.'
        return self.local_stt.available()

    def engine(self) -> str:
        if self.stt_engine in ('local', 'vosk', 'offline'):
            return 'local' if self.local_available()[0] else 'google'
        if self.stt_engine == 'auto':
            return 'local' if self.local_available()[0] else 'google'
        return 'google'

    def describe(self) -> str:
        engine = self.engine()
        local_ok, note = self.local_available()
        detail = f'Speech: {engine}'
        if engine == 'local':
            detail += f' (offline, {self.local_stt.model_path.name})'
        elif local_ok:
            detail += ' (local model available)'
        elif self.stt_engine in ('local', 'vosk', 'offline'):
            detail += f' — local model unavailable: {note}'
        if self.last_latency_ms:
            detail += f' · last transcript {self.last_latency_ms:.0f} ms'
        return detail

    def diagnose(self) -> dict:
        try:
            names = sr.Microphone.list_microphone_names()
        except Exception as exc:
            return {'ok': False, 'error': str(exc), 'engine': self.engine()}
        local_ok, note = self.local_available()
        return {
            'ok': bool(names),
            'devices': names[:8],
            'engine': self.engine(),
            'local_model': local_ok,
            'local_note': note,
            'energy_threshold': round(float(self.recognizer.energy_threshold), 1),
            'last_latency_ms': round(self.last_latency_ms, 1),
        }

    # ------------------------------------------------------------------
    # Capture
    # ------------------------------------------------------------------
    def calibrate(self, duration: float = 0.5) -> tuple[bool, str]:
        try:
            with self._mic() as source:
                self.recognizer.adjust_for_ambient_noise(source, duration=duration)
            return True, ''
        except Exception as exc:
            return False, str(exc)

    def _has_speech(self, audio) -> bool:
        """Energy-based voice activity check; drops near-silent captures."""
        try:
            raw = audio.get_raw_data(convert_rate=16000, convert_width=2)
        except Exception:
            return True
        level = _rms(raw)
        floor = max(60.0, float(self.recognizer.energy_threshold) * 0.35)
        return level >= floor

    def listen(self, *, timeout: float = 1.0, phrase_limit: float = 8.0) -> ListenResult | None:
        try:
            self._status('Listening')
            with self._mic() as source:
                audio = self.recognizer.listen(source, timeout=timeout, phrase_time_limit=phrase_limit)
        except sr.WaitTimeoutError:
            return None
        except Exception as exc:
            self._status(f'Microphone error: {exc}')
            return None

        if not self._has_speech(audio):
            return None

        started = time.perf_counter()
        engine = self.engine()
        if engine == 'local':
            self._status('Recognizing speech (offline)')
            try:
                text = self.local_stt.transcribe(audio)
            except Exception as exc:
                print(f'[STT] Local recognition failed: {exc}')
                text = ''
            self.last_latency_ms = (time.perf_counter() - started) * 1000.0
            self.last_engine = 'local'
            cleaned = (text or '').strip()
            if cleaned:
                return ListenResult(cleaned, 'local', audio, 'local', self.last_latency_ms)
            if self.stt_engine in ('local', 'vosk', 'offline'):
                return None

        self._status('Recognizing speech')
        for language in self.languages:
            try:
                text = self.recognizer.recognize_google(audio, language=language)
            except sr.UnknownValueError:
                continue
            except sr.RequestError:
                self._status('Speech recognition unavailable — check internet access')
                return None
            except Exception:
                continue
            cleaned = (text or '').strip()
            if cleaned:
                self.last_latency_ms = (time.perf_counter() - started) * 1000.0
                self.last_engine = 'google'
                return ListenResult(cleaned, language, audio, 'google', self.last_latency_ms)
        if not LANGUAGE_AUTO and len(self.languages) > 1:
            self._status('No speech recognized')
        return None


def available() -> tuple[bool, str]:
    try:
        microphones = sr.Microphone.list_microphone_names()
        return (True, '') if microphones else (False, 'No microphone was found.')
    except Exception as exc:
        return False, str(exc)
