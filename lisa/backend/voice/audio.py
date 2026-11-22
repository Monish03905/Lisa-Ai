"""Boot sound, audio transcription and a blocking TTS compatibility shim."""

from __future__ import annotations

import os
import tempfile
import threading

import speech_recognition as sr

from config import BOOT_SOUND_PATH
from backend.voice.tts import SpeechBackend

recognizer = sr.Recognizer()
_WHISPER_MODEL = None
_whisper_lock = threading.Lock()

_compat_backend: SpeechBackend | None = None
_compat_lock = threading.Lock()


def _backend() -> SpeechBackend:
    global _compat_backend
    with _compat_lock:
        if _compat_backend is None:
            _compat_backend = SpeechBackend()
        return _compat_backend


def speak_text(text: str) -> bool:
    """Blocking TTS for callers that expect speech to finish before returning."""
    return _backend().speak(text, wait=True)


def stop_speaking() -> None:
    _backend().stop()


def play_boot_sound() -> None:
    if not BOOT_SOUND_PATH or not os.path.exists(BOOT_SOUND_PATH):
        return
    if os.name == 'nt' and BOOT_SOUND_PATH.lower().endswith('.wav'):
        try:
            import winsound

            winsound.PlaySound(BOOT_SOUND_PATH, winsound.SND_FILENAME | winsound.SND_ASYNC)
            return
        except Exception as exc:
            print(f'[TTS] Boot sound skipped: {exc}')
    try:
        from pydub import AudioSegment
        from pydub.playback import play

        play(AudioSegment.from_file(BOOT_SOUND_PATH))
    except BaseException as exc:
        print(f'[TTS] Boot sound skipped: {exc}')


def _get_whisper():
    global _WHISPER_MODEL
    with _whisper_lock:
        if _WHISPER_MODEL is not None:
            return _WHISPER_MODEL if _WHISPER_MODEL is not False else None
        try:
            import whisper

            print('[VOICE] Loading Whisper...')
            _WHISPER_MODEL = whisper.load_model('base')
        except Exception as exc:
            print(f'[VOICE] Whisper unavailable: {exc}')
            _WHISPER_MODEL = False
        return _WHISPER_MODEL if _WHISPER_MODEL is not False else None


def _to_wav_path(source_path: str) -> str:
    if source_path.lower().endswith('.wav'):
        return source_path
    try:
        from pydub import AudioSegment

        wav_path = source_path + '.wav'
        AudioSegment.from_file(source_path).export(wav_path, format='wav')
        return wav_path
    except Exception:
        return source_path


def transcribe_wav(wav_path: str) -> str:
    """Transcribe a WAV file with Whisper, then Google recognition."""
    model = _get_whisper()
    if model:
        try:
            text = (model.transcribe(wav_path).get('text') or '').strip()
            if text:
                return text
        except Exception as exc:
            print(f'[VOICE] Whisper failed: {exc}')

    with sr.AudioFile(wav_path) as source:
        audio = recognizer.record(source)
    try:
        return recognizer.recognize_google(audio)
    except (sr.UnknownValueError, sr.RequestError):
        return ''


def transcribe_audio(file) -> str:
    """Transcribe an uploaded audio file (webm/wav) with Whisper, then Google."""
    audio_data = file.file.read()
    suffix = '.webm' if 'webm' in (file.content_type or '') else '.wav'
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(audio_data)
        temp_path = tmp.name

    wav_path = _to_wav_path(temp_path)
    cleanup = {temp_path, wav_path}
    try:
        return transcribe_wav(wav_path)
    finally:
        for path in cleanup:
            try:
                os.remove(path)
            except OSError:
                pass
