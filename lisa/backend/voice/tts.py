"""Interruptible text-to-speech with personalities and Indian language voices."""

from __future__ import annotations

import asyncio
import os
import re
import tempfile
import threading
import time
import unicodedata
from pathlib import Path

from backend.voice.language import detect_language, edge_voice, language_key, speech_name
from config import VOICE_ENGINE, VOICE_NAME, VOICE_PERSONALITY, VOICE_PITCH, VOICE_RATE, VOICE_VOLUME

PERSONALITIES = {
    'calm': {'rate': 0.92, 'pitch': '-2Hz', 'volume': 1.0, 'label': 'Calm'},
    'friendly': {'rate': 1.02, 'pitch': '+8Hz', 'volume': 1.05, 'label': 'Friendly'},
    'energetic': {'rate': 1.15, 'pitch': '+18Hz', 'volume': 1.1, 'label': 'Energetic'},
    'professional': {'rate': 1.0, 'pitch': '+0Hz', 'volume': 1.0, 'label': 'Professional'},
    'news': {'rate': 1.04, 'pitch': '-3Hz', 'volume': 1.05, 'label': 'Newsreader'},
}

_LANGUAGE_WORDS = {
    'te': ('telugu', 'te-in'),
    'hi': ('hindi', 'hi-in'),
    'ta': ('tamil', 'ta-in'),
    'kn': ('kannada', 'kn-in'),
    'en': ('english', 'en-us', 'en-gb'),
}


def clean_for_speech(text: str) -> str:
    value = str(text or '')
    value = re.sub(r'```.*?```', ' Code block omitted. ', value, flags=re.DOTALL)
    value = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', value)
    value = re.sub(r'https?://\S+', 'link', value)
    value = re.sub(r'[*_#`>]+', '', value)
    value = re.sub(r'^\s*[-•]\s*', '', value, flags=re.MULTILINE)
    value = ''.join(char for char in value if unicodedata.category(char) != 'So')
    value = re.sub(r'\s+', ' ', value).strip()
    return value[:6000]


def _edge_rate(multiplier: float) -> str:
    percent = max(-50, min(80, round((multiplier - 1.0) * 100)))
    return f'{percent:+d}%'


def _edge_volume(multiplier: float) -> str:
    percent = max(0, min(100, round((multiplier - 0.5) * 100)))
    return f'{percent:+d}%'


def personality_names() -> list[str]:
    return list(PERSONALITIES.keys())


class SpeechBackend:
    def __init__(self, *, on_status=None, on_speaking=None) -> None:
        self.on_status = on_status
        self.on_speaking = on_speaking
        self.personality = VOICE_PERSONALITY if VOICE_PERSONALITY in PERSONALITIES else 'calm'
        self._lock = threading.Lock()
        self._speaking = False
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._engine = None
        self._last_ok = False

    # ------------------------------------------------------------------
    # State
    # ------------------------------------------------------------------
    @property
    def is_speaking(self) -> bool:
        with self._lock:
            return self._speaking

    def set_personality(self, name: str) -> str:
        key = str(name or '').strip().lower()
        if key in PERSONALITIES:
            self.personality = key
        return self.personality

    def describe(self) -> str:
        parts = [f'Personality: {PERSONALITIES[self.personality]["label"]}', f'Engine: {VOICE_ENGINE}']
        return ', '.join(parts)

    def _notify(self, speaking: bool) -> None:
        with self._lock:
            self._speaking = speaking
        if self.on_speaking is not None:
            try:
                self.on_speaking(speaking)
            except Exception:
                pass

    def _status(self, text: str) -> None:
        if self.on_status is not None:
            try:
                self.on_status(text)
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Public speak
    # ------------------------------------------------------------------
    def speak(
        self,
        text: str,
        *,
        language: str | None = None,
        personality: str | None = None,
        wait: bool = False,
    ) -> bool:
        spoken = clean_for_speech(text)
        if not spoken:
            return False
        if personality:
            self.set_personality(personality)
        self.stop()
        stop = threading.Event()
        with self._lock:
            self._stop = stop
            self._last_ok = False
        language_key_value = language_key(language or detect_language(spoken))
        thread = threading.Thread(
            target=self._run,
            args=(spoken, language_key_value, stop),
            name='lisa-speech',
            daemon=True,
        )
        self._thread = thread
        thread.start()
        if wait:
            thread.join()
            return self._last_ok
        return True

    say = speak

    def stop(self) -> None:
        with self._lock:
            stop = self._stop
        stop.set()
        engine = self._engine
        if engine is not None:
            try:
                engine.stop()
            except Exception:
                pass
        if os.name == 'nt':
            try:
                import winsound

                winsound.PlaySound(None, 0)
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Worker
    # ------------------------------------------------------------------
    def _run(self, text: str, language: str, stop: threading.Event) -> None:
        self._notify(True)
        self._status(f'Speaking in {speech_name(language)}')
        profile = PERSONALITIES[self.personality]
        edge_first = VOICE_ENGINE == 'edge' or (VOICE_ENGINE == 'auto' and language != 'en')
        ok = False
        try:
            if edge_first:
                ok = self._speak_edge(text, language, profile, stop)
                if not ok and not stop.is_set():
                    ok = self._speak_local(text, language, profile, stop)
            else:
                ok = self._speak_local(text, language, profile, stop)
                if not ok and not stop.is_set():
                    ok = self._speak_edge(text, language, profile, stop)
        finally:
            with self._lock:
                self._last_ok = bool(ok and not stop.is_set())
            self._notify(False)
            self._status('' if ok else 'Text-to-speech unavailable')

    # ------------------------------------------------------------------
    # Local SAPI voice
    # ------------------------------------------------------------------
    def _engine_instance(self):
        with self._lock:
            if self._engine is not None:
                return self._engine
        try:
            import pyttsx3

            engine = pyttsx3.init()
            with self._lock:
                self._engine = engine
            return engine
        except Exception:
            return None

    def _apply_local_voice(self, engine, language: str, profile: dict) -> None:
        try:
            engine.setProperty('rate', max(90, int(VOICE_RATE * profile['rate'])))
            engine.setProperty('volume', max(0.1, min(1.0, VOICE_VOLUME * profile['volume'])))
            words = _LANGUAGE_WORDS.get(language, ())
            voices = engine.getProperty('voices') or []
            chosen = None
            for voice in voices:
                haystack = f'{voice.name} {voice.id}'.lower()
                if any(word in haystack for word in words):
                    chosen = voice.id
                    break
            if chosen is None and language == 'en':
                for voice in voices:
                    if VOICE_NAME.lower() in voice.name.lower():
                        chosen = voice.id
                        break
            if chosen is not None:
                engine.setProperty('voice', chosen)
        except Exception:
            pass

    def _speak_local(self, text: str, language: str, profile: dict, stop: threading.Event) -> bool:
        engine = self._engine_instance()
        if engine is None:
            return False
        try:
            self._apply_local_voice(engine, language, profile)
            if stop.is_set():
                return False
            engine.say(text)
            engine.runAndWait()
            return not stop.is_set()
        except Exception:
            self._engine = None
            return False

    # ------------------------------------------------------------------
    # Edge neural voice
    # ------------------------------------------------------------------
    def _speak_edge(self, text: str, language: str, profile: dict, stop: threading.Event) -> bool:
        try:
            import edge_tts
        except ImportError:
            return False

        voice = edge_voice(language)
        rate = _edge_rate(profile['rate'])
        pitch = profile['pitch'] if VOICE_PITCH in ('', '+0Hz') else VOICE_PITCH
        volume = _edge_volume(profile['volume'])
        path = None

        async def synth() -> str:
            handle = tempfile.NamedTemporaryFile(suffix='.mp3', delete=False)
            target = handle.name
            handle.close()
            try:
                communicate = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, volume=volume)
            except TypeError:
                communicate = edge_tts.Communicate(text, voice)
            await asyncio.wait_for(communicate.save(target), timeout=25)
            return target

        try:
            path = asyncio.run(synth())
        except Exception:
            return False
        if stop.is_set():
            self._remove(path)
            return False
        try:
            return self._play_file(path, stop)
        finally:
            self._remove(path)

    @staticmethod
    def _remove(path: str | None) -> None:
        if path and os.path.exists(path):
            try:
                os.remove(path)
            except OSError:
                pass

    def _play_file(self, path: str, stop: threading.Event) -> bool:
        if os.name == 'nt':
            wav_path = path
            converted = None
            if not path.lower().endswith('.wav'):
                try:
                    from pydub import AudioSegment

                    audio = AudioSegment.from_file(path)
                    converted = path + '.wav'
                    audio.export(converted, format='wav')
                    wav_path = converted
                except Exception:
                    wav_path = ''
            if wav_path:
                try:
                    import wave

                    import winsound

                    duration = 30.0
                    try:
                        with wave.open(wav_path, 'rb') as handle:
                            duration = handle.getnframes() / max(1, handle.getframerate())
                    except Exception:
                        pass
                    self._status('Speaking')
                    winsound.PlaySound(wav_path, winsound.SND_FILENAME | winsound.SND_ASYNC)
                    deadline = time.monotonic() + duration + 2
                    while not stop.is_set() and time.monotonic() < deadline:
                        time.sleep(0.08)
                    if stop.is_set():
                        winsound.PlaySound(None, 0)
                    self._remove(converted)
                    return not stop.is_set()
                except Exception:
                    self._remove(converted)
        try:
            from pydub import AudioSegment
            from pydub.playback import play

            if stop.is_set():
                return False
            play(AudioSegment.from_file(path))
            return not stop.is_set()
        except Exception:
            return False
