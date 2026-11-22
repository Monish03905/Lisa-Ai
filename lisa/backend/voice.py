"""
Lisa speech I/O.

TTS is deliberately fault-tolerant:
a failure in ElevenLabs, Edge TTS, audio playback,
or PyAudio must never terminate the Lisa agent.
"""

from __future__ import annotations

import os
import tempfile

import requests
import speech_recognition as sr

from config import (
    BOOT_SOUND_PATH,
    EDGE_TTS_VOICE,
    ELEVENLABS_API_KEY,
    ELEVENLABS_VOICE_ID,
    VOICE_NAME,
    VOICE_RATE,
    VOICE_VOLUME,
)

_WHISPER_MODEL = None
_TTS_ENGINE = None

recognizer = sr.Recognizer()


# ============================================================
# LOCAL PYTTSX3
# ============================================================

def _get_tts_engine():
    global _TTS_ENGINE

    if _TTS_ENGINE is not None:
        return (
            _TTS_ENGINE
            if _TTS_ENGINE is not False
            else None
        )

    try:
        import pyttsx3

        engine = pyttsx3.init()

        engine.setProperty(
            "rate",
            VOICE_RATE
        )

        engine.setProperty(
            "volume",
            VOICE_VOLUME
        )

        for voice in engine.getProperty("voices"):

            if VOICE_NAME.lower() in voice.name.lower():

                engine.setProperty(
                    "voice",
                    voice.id
                )

                break

        _TTS_ENGINE = engine

    except Exception as exc:

        print(
            f"[TTS] pyttsx3 unavailable: {exc}"
        )

        _TTS_ENGINE = False

    return (
        _TTS_ENGINE
        if _TTS_ENGINE is not False
        else None
    )


# ============================================================
# WHISPER
# ============================================================

def _get_whisper():

    global _WHISPER_MODEL

    if _WHISPER_MODEL is not None:
        return (
            _WHISPER_MODEL
            if _WHISPER_MODEL is not False
            else None
        )

    try:

        import whisper

        print("[VOICE] Loading Whisper...")

        _WHISPER_MODEL = whisper.load_model(
            "base"
        )

    except Exception as exc:

        print(
            f"[VOICE] Whisper unavailable: {exc}"
        )

        _WHISPER_MODEL = False

    return (
        _WHISPER_MODEL
        if _WHISPER_MODEL is not False
        else None
    )


# ============================================================
# BOOT SOUND
# ============================================================

def play_boot_sound():

    if (
        not BOOT_SOUND_PATH
        or not os.path.exists(BOOT_SOUND_PATH)
    ):
        return

    if os.name == "nt" and BOOT_SOUND_PATH.lower().endswith(".wav"):
        try:
            import winsound

            winsound.PlaySound(
                BOOT_SOUND_PATH,
                winsound.SND_FILENAME | winsound.SND_ASYNC,
            )
            return
        except Exception as exc:
            print(f"[TTS] Boot sound skipped: {exc}")

    try:

        from pydub import AudioSegment
        from pydub.playback import play

        play(
            AudioSegment.from_file(
                BOOT_SOUND_PATH
            )
        )

    except BaseException as exc:

        print(
            f"[TTS] Boot sound skipped: {exc}"
        )


# ============================================================
# AUDIO CONVERSION
# ============================================================

def _to_wav_path(source_path: str) -> str:

    if source_path.lower().endswith(".wav"):
        return source_path

    try:

        from pydub import AudioSegment

        audio = AudioSegment.from_file(
            source_path
        )

        wav_path = source_path + ".wav"

        audio.export(
            wav_path,
            format="wav"
        )

        return wav_path

    except Exception:

        return source_path


# ============================================================
# AUDIO TRANSCRIPTION
# ============================================================

def transcribe_audio(file) -> str:

    audio_data = file.file.read()

    suffix = (
        ".webm"
        if "webm" in (file.content_type or "")
        else ".wav"
    )

    with tempfile.NamedTemporaryFile(
        suffix=suffix,
        delete=False
    ) as tmp:

        tmp.write(audio_data)

        temp_path = tmp.name

    wav_path = _to_wav_path(
        temp_path
    )

    cleanup = {temp_path}

    if wav_path != temp_path:
        cleanup.add(wav_path)

    model = _get_whisper()

    if model:

        try:

            result = model.transcribe(
                wav_path
            )

            text = result.get(
                "text",
                ""
            ).strip()

            if text:

                for path in cleanup:

                    try:
                        os.remove(path)

                    except OSError:
                        pass

                return text

        except Exception as exc:

            print(
                f"[VOICE] Whisper failed: {exc}"
            )

    with sr.AudioFile(wav_path) as source:

        audio = recognizer.record(
            source
        )

    try:

        result = recognizer.recognize_google(
            audio
        )

    except (
        sr.UnknownValueError,
        sr.RequestError
    ):

        result = ""

    finally:

        for path in cleanup:

            try:
                os.remove(path)

            except OSError:
                pass

    return result


# ============================================================
# PYTTSX3 SPEECH
# ============================================================

def _speak_pyttsx3(text: str):

    engine = _get_tts_engine()

    if not engine:
        return False

    try:

        engine.say(text)
        engine.runAndWait()

        return True

    except BaseException as exc:

        print(
            f"[TTS] pyttsx3 playback failed: {exc}"
        )

        return False


# ============================================================
# EDGE TTS
# ============================================================

def _speak_edge_tts(text: str):

    import asyncio
    import edge_tts

    async def _run():

        path = None

        try:

            communicate = edge_tts.Communicate(
                text,
                EDGE_TTS_VOICE
            )

            with tempfile.NamedTemporaryFile(
                suffix=".mp3",
                delete=False
            ) as tmp:

                path = tmp.name

            await communicate.save(path)

            from pydub import AudioSegment
            from pydub.playback import play

            audio = AudioSegment.from_file(
                path,
                format="mp3"
            )

            play(audio)

            return True

        finally:

            if path and os.path.exists(path):

                try:
                    os.remove(path)

                except OSError:
                    pass

    try:

        return asyncio.run(
            _run()
        )

    except BaseException as exc:

        print(
            f"[TTS] Edge TTS failed: {exc}"
        )

        return False


# ============================================================
# ELEVENLABS
# ============================================================

def _speak_elevenlabs(text: str):

    if (
        not ELEVENLABS_API_KEY
        or not ELEVENLABS_VOICE_ID
    ):

        return _speak_edge_tts(
            text
        )

    url = (
        "https://api.elevenlabs.io/v1/"
        f"text-to-speech/{ELEVENLABS_VOICE_ID}"
    )

    headers = {
        "xi-api-key":
            ELEVENLABS_API_KEY,

        "Content-Type":
            "application/json",
    }

    payload = {
        "text": text,
        "model_id":
            "eleven_monolingual_v1",
    }

    try:

        response = requests.post(
            url,
            headers=headers,
            json=payload,
            timeout=30
        )

        if response.status_code != 200:

            print(
                f"[TTS] ElevenLabs HTTP "
                f"{response.status_code}"
            )

            return _speak_edge_tts(
                text
            )

        tmp_path = None

        try:

            with tempfile.NamedTemporaryFile(
                suffix=".mp3",
                delete=False
            ) as tmp:

                tmp.write(
                    response.content
                )

                tmp_path = tmp.name

            from pydub import AudioSegment
            from pydub.playback import play

            play(
                AudioSegment.from_file(
                    tmp_path,
                    format="mp3"
                )
            )

            return True

        finally:

            if (
                tmp_path
                and os.path.exists(tmp_path)
            ):

                try:
                    os.remove(tmp_path)

                except OSError:
                    pass

    except BaseException as exc:

        print(
            f"[TTS] ElevenLabs failed: {exc}"
        )

        return _speak_edge_tts(
            text
        )


# ============================================================
# PUBLIC SPEAK FUNCTION
# ============================================================

def speak_text(text: str):

    """
    Speak text without ever allowing TTS failure
    to terminate the Lisa agent.

    Returns:
        True  -> speech successfully played
        False -> all TTS methods failed
    """

    if not text:
        return False

    # --------------------------------------------------------
    # Local speech first to keep command replies fast and private.
    # --------------------------------------------------------

    try:
        if _speak_pyttsx3(text):
            return True
    except BaseException as exc:
        print(f"[TTS] Local voice failed: {exc}")

    # --------------------------------------------------------
    # Network voice fallback
    # --------------------------------------------------------

    try:

        if (
            ELEVENLABS_API_KEY
            and ELEVENLABS_VOICE_ID
        ):

            if _speak_elevenlabs(text):
                return True

        else:

            if _speak_edge_tts(text):
                return True

    except BaseException as exc:

        print(
            f"[TTS] Primary voice failed: {exc}"
        )

    # --------------------------------------------------------
    # No voice available
    # --------------------------------------------------------

    print(
        f"[TTS] Unable to speak: {text}"
    )

    return False
