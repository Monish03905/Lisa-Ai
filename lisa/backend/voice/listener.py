"""Microphone capture and multilingual speech recognition."""

from __future__ import annotations

from dataclasses import dataclass

import speech_recognition as sr

from backend.voice.language import speech_language_tags
from config import LANGUAGE_AUTO


@dataclass
class ListenResult:
    text: str
    language: str
    audio: object | None = None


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

    def calibrate(self, duration: float = 0.5) -> tuple[bool, str]:
        try:
            with self._mic() as source:
                self.recognizer.adjust_for_ambient_noise(source, duration=duration)
            return True, ''
        except Exception as exc:
            return False, str(exc)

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
                return ListenResult(cleaned, language, audio)
        if not LANGUAGE_AUTO and len(self.languages) > 1:
            self._status('No speech recognized')
        return None


def available() -> tuple[bool, str]:
    try:
        microphones = sr.Microphone.list_microphone_names()
        return (True, '') if microphones else (False, 'No microphone was found.')
    except Exception as exc:
        return False, str(exc)
