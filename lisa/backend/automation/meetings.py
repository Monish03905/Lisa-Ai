"""Meeting recording, transcription and notes saved as markdown."""

from __future__ import annotations

import time
import wave
from datetime import datetime
from pathlib import Path

from config import MEETINGS_DIR
from backend.voice.audio import transcribe_wav


def record_wav(seconds: int = 60, *, rate: int = 16000, path: str | Path | None = None) -> Path:
    try:
        import pyaudio
    except Exception as exc:
        raise RuntimeError(f'Microphone recording needs PyAudio: {exc}') from exc

    length = max(5, min(int(seconds or 60), 1800))
    target = Path(path or MEETINGS_DIR / f'meeting-{datetime.now().strftime("%Y%m%d-%H%M%S")}.wav')
    target.parent.mkdir(parents=True, exist_ok=True)

    audio = pyaudio.PyAudio()
    stream = None
    frames: list[bytes] = []
    try:
        stream = audio.open(format=pyaudio.paInt16, channels=1, rate=rate, input=True, frames_per_buffer=1024)
        deadline = time.monotonic() + length
        while time.monotonic() < deadline:
            frames.append(stream.read(1024, exception_on_overflow=False))
    finally:
        if stream is not None:
            try:
                stream.stop_stream()
                stream.close()
            except Exception:
                pass
        audio.terminate()

    with wave.open(str(target), 'wb') as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(b''.join(frames))
    return target


def summarize(ctx, transcript: str, *, seconds: int) -> str:
    prompt = (
        f'A {seconds}-second meeting or dictation was transcribed below. Write concise meeting notes with '
        'these sections: Summary, Decisions, Action items, Open questions. Use only information that '
        'appears in the transcript; write "Not stated" where a section has no content.\n\n'
        f'Transcript:\n{transcript[:12000]}'
    )
    try:
        return ctx.ai.ask_text(prompt, task='summary', temperature=0.2)
    except Exception as exc:
        return f'(Summary model unavailable: {type(exc).__name__}. Raw transcript follows.)'


def take_notes(ctx, seconds: int = 60, *, transcript: str | None = None) -> dict:
    """Record (or use a supplied transcript), summarise, and save a markdown file."""
    length = max(5, min(int(seconds or 60), 1800))
    audio_path: Path | None = None
    text = str(transcript or '').strip()
    if not text:
        audio_path = record_wav(length)
        text = transcribe_wav(str(audio_path)).strip()
    if not text:
        raise RuntimeError(
            'No speech was detected. Check the microphone, or install Tesseract/Whisper '
            'for offline transcription and try again.'
        )

    notes = summarize(ctx, text, seconds=length)
    MEETINGS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
    notes_path = MEETINGS_DIR / f'meeting-{stamp}.md'
    notes_path.write_text(
        f'# Meeting notes — {datetime.now().strftime("%Y-%m-%d %H:%M")}\n\n'
        f'Duration: {length} seconds\n\n'
        f'{notes.strip()}\n\n'
        '## Transcript\n\n'
        f'{text}\n',
        encoding='utf-8',
    )
    return {
        'notes_path': str(notes_path),
        'audio_path': str(audio_path) if audio_path else '',
        'transcript': text,
        'summary': notes.strip(),
        'seconds': length,
    }
