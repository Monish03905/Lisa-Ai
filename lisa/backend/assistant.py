"""
Lisa voice agent — always listening for "Hey Lisa".

Speech capture, wake-word handling, barge-in and confirmations live here;
all actual work is delegated to the command router with the shared
AssistantContext, so voice and the desktop UI share memory, tasks and tools.
"""

from __future__ import annotations

import re
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config import ADDRESS_TITLE, ASSISTANT_NAME
from backend.commands import process_command
from backend.voice import (
    Listener,
    SpeechBackend,
    WAKE_PHRASES,
    clean_command,
    contains_wake,
    extract_after_wake,
    play_boot_sound,
    speak_text,
)
from backend.dictation import GlobalDictationHotkey, paste_text

_QUIET_PHRASES = {
    "stop",
    "stop talking",
    "be quiet",
    "quiet",
    "silence",
    "shut up",
    "enough",
    "never mind",
}
_CONFIRM_WORDS = re.compile(r"\b(yes|yeah|yep|confirm|approved?|affirmative|go ahead|do it)\b", re.IGNORECASE)


class LisaAssistant:

    def __init__(self, on_message=None, on_status=None, services=None):
        self.on_message = on_message
        self.on_status = on_status
        self._status = None
        self.stop_event = threading.Event()
        self.paused_event = threading.Event()
        self.services = services
        self.speech = SpeechBackend(on_status=self._speech_status)
        self.listener = Listener(on_status=self._listen_status)
        self._language = None
        self.last_audio = None
        self.dictation_event = threading.Event()
        self.dictation_hotkey = None
        self._lock_notice_at = 0.0

    # ========================================================
    # STATE
    # ========================================================

    def _set_status(self, status: str) -> None:
        """Publish operational state without logging or retaining transcripts."""
        if status == self._status:
            return
        self._status = status
        if self.on_status:
            self.on_status(status)

    def _speech_status(self, status: str) -> None:
        if status:
            self._set_status(status)

    def _listen_status(self, status: str) -> None:
        if status == "Listening":
            self._set_status("Listening for ‘Hey Lisa’")
        elif status:
            self._set_status(status)

    def _notify(self, message: str) -> None:
        if self.on_message:
            self.on_message(ASSISTANT_NAME, message)

    def _say(self, text: str, *, wait: bool = False) -> None:
        self.speech.speak(text, language=self._language, wait=wait)

    def _context(self):
        services = getattr(self, "services", None)
        if services is None:
            from backend.core.services import AssistantContext

            services = AssistantContext()
            self.services = services
        return services

    def _bind_callbacks(self, services) -> None:
        """Voice acts as the approval/schedule surface unless a UI already claimed it."""
        if services.approval_handler is None:
            services.approval_handler = self._voice_approval
        if services.schedule_handler is None:
            services.schedule_handler = self._announce
        if services.stop_handler is None:
            services.stop_handler = self._announce

    def _announce(self, text: str) -> None:
        self._set_status(text)
        self._notify(text)

    # ========================================================
    # LISTEN
    # ========================================================

    def _listen_once(self, timeout: float = 8, phrase_limit: float = 12) -> str:
        result = self.listener.listen(timeout=timeout, phrase_limit=phrase_limit)
        if result is None:
            return ""
        self.last_audio = result.audio
        self._language = result.language
        print(f"[HEARD] {result.text}")
        return result.text

    def _clean_command(self, command: str) -> str:
        return clean_command(command)

    # ========================================================
    # ENROLLMENT GATE FOR WAKE COMMANDS
    # ========================================================

    def _wake_commands_ready(self) -> bool:
        """Dictation needs no voiceprint, but wake-word commands do."""
        from backend.speaker_auth import enrolled

        if enrolled():
            return True

        now = time.monotonic()
        if now - self._lock_notice_at > 30:
            self._lock_notice_at = now
            self._set_status("Voice commands locked — run enroll-voice.cmd")
            speak_text("Voice commands are locked until you enroll once. Run enroll-voice dot cmd.")
            self._notify(
                "Wake-word commands are locked until voice enrollment. "
                "Ctrl+Shift+Space dictation still works."
            )
        return False

    # ========================================================
    # CONFIRMATIONS AND APPROVALS
    # ========================================================

    def _confirmed_by_voice(self, prompt: str) -> bool:
        from backend.speaker_auth import verify_audio

        self._set_status("Waiting for confirmation")
        self._say(prompt, wait=True)
        answer = self._listen_once(timeout=7, phrase_limit=5)
        if not _CONFIRM_WORDS.search(answer or ""):
            return False
        verified, _score = verify_audio(self.last_audio)
        if not verified:
            self._say("I couldn't verify your voice, so I cancelled that action.")
            return False
        return True

    def _voice_approval(self, tool, args: dict) -> bool:
        label = getattr(tool, "description", None) or getattr(tool, "id", "this action")
        return self._confirmed_by_voice(
            f"{ADDRESS_TITLE}, may I run this: {label}? Say approve or no."
        )

    # ========================================================
    # HANDLE COMMAND
    # ========================================================

    def _handle(self, command: str, command_audio=None, language: str | None = None):
        from backend.speaker_auth import verify_audio

        command = self._clean_command(command)

        print()
        print("=" * 60)
        print(f"[COMMAND] {command}")
        print("=" * 60)

        if not command:
            self._say("What can I do for you?")
            return

        services = getattr(self, "services", None)
        self._set_status("Checking speaker match…")
        audio = command_audio if command_audio is not None else self.last_audio
        owner = getattr(services, "owner", None) if services is not None else None
        reason = "ok"
        if owner is not None and owner.enrolled():
            verified, score, reason = owner.verify_audio(audio)
        else:
            verified, score = verify_audio(audio)
        print(f"[VOICE ID] {'accepted' if verified else 'rejected'}" + (f" score={score:.3f}" if score is not None else ""))
        if not verified:
            if reason == "locked":
                self._set_status("Owner locked after repeated verification failures")
            elif reason == "replayed audio":
                self._set_status("Replayed audio rejected")
            else:
                self._set_status("Voice match failed — command was not run")
            self._notify(
                "I heard a request, but couldn't match it to the enrolled voice. No action was taken."
            )
            return

        if language:
            self._language = language
        self._set_status("Working on your request…")
        if self.on_message:
            self.on_message(ADDRESS_TITLE, command)

        services = self._context()
        self._bind_callbacks(services)

        try:
            result = process_command(command, use_ai=True, services=services)
        except Exception as exc:
            print(f"[COMMAND ERROR] {exc}")
            self._say("I couldn't complete that command.")
            return

        print(f"[RESULT] {result}")

        if result.get("action") == "confirmation_required":
            if self._confirmed_by_voice(f"{result.get('response', '')} Say yes to confirm."):
                try:
                    result = process_command(command, use_ai=True, confirm_destructive=True, services=services)
                except Exception as exc:
                    print(f"[COMMAND ERROR] {exc}")
                    self._say("I couldn't complete that command.")
                    return
            else:
                result = {"response": "Cancelled."}

        response = result.get("response", "Done.")
        if not response.lower().startswith(ADDRESS_TITLE.lower()):
            response = f"{ADDRESS_TITLE}, {response}"

        self._notify(response)
        self._say(response)

    def handle_text(self, text: str, language: str | None = None) -> None:
        """Entry point for the desktop UI: typed requests skip the voiceprint check."""
        command = self._clean_command(text)
        if not command:
            return
        if language:
            self._language = language
        services = self._context()
        self._bind_callbacks(services)
        try:
            result = process_command(command, use_ai=True, services=services)
        except Exception as exc:
            print(f"[COMMAND ERROR] {exc}")
            self._say("I couldn't complete that command.")
            return
        if result.get("action") == "confirmation_required":
            return
        response = result.get("response", "Done.")
        if not response.lower().startswith(ADDRESS_TITLE.lower()):
            response = f"{ADDRESS_TITLE}, {response}"
        self._notify(response)
        self._say(response)

    # ========================================================
    # MAIN LOOP
    # ========================================================

    def run(self):
        from backend.speaker_auth import enrolled

        services = self._context()
        self._bind_callbacks(services)
        voice_ready = enrolled()

        if not voice_ready:
            self._set_status("Enrollment needed for voice commands — dictation is ready")
            print("[VOICE ID] Not enrolled; wake-word commands are locked. Run enroll-voice.cmd.")
            self._notify(
                "Voice enrollment is required before I run wake-word commands. "
                "Dictation with Ctrl+Shift+Space works now; run enroll-voice.cmd once to unlock voice commands."
            )

        self._set_status("Calibrating microphone…")
        ok, error = self.listener.calibrate()
        if not ok:
            print(f"[MIC INIT ERROR] {error}")
            self._set_status("Microphone unavailable — check Windows input settings")
            self._notify(f"Microphone calibration failed: {error}. Check the selected Windows input device.")

        try:
            self.dictation_hotkey = GlobalDictationHotkey(self.dictation_event.set)
            self.dictation_hotkey.start()
            print("[DICTATION] Ctrl+Shift+Space: speak to paste into the focused app.")
        except Exception as exc:
            print(f"[DICTATION] Global hotkey unavailable: {exc}")
            self._notify(f"Global dictation shortcut unavailable: {exc}")

        play_boot_sound()

        if voice_ready:
            self._say(f"Hi {ADDRESS_TITLE}, {ASSISTANT_NAME} is online and listening.")
        else:
            self._say(
                f"Hi {ADDRESS_TITLE}, {ASSISTANT_NAME} is online. "
                "Ctrl plus Shift plus Space dictates into any app. "
                "Run enroll-voice.cmd once to unlock voice commands."
            )

        print()
        print("=" * 60)
        print(f'Lisa integrated mode — say "Hey {ASSISTANT_NAME}" anytime.')
        print("=" * 60)
        print(f'Say "Hey {ASSISTANT_NAME}" followed by your command.')
        print('Example: "Hey Lisa, open Notepad"')
        print()

        while not self.stop_event.is_set():
            if self.paused_event.is_set():
                if self._status != "Voice paused":
                    self._set_status("Voice paused")
                time.sleep(0.2)
                continue
            try:
                dictation_pending = self.dictation_event.is_set()
                result = self.listener.listen(
                    timeout=1.5 if dictation_pending else 1.0,
                    phrase_limit=30 if dictation_pending else 8.0,
                )
            except KeyboardInterrupt:
                print()
                print("Lisa stopped.")
                break
            except Exception as exc:
                print(f"[LOOP ERROR] {exc}")
                time.sleep(0.5)
                continue

            if result is None:
                continue

            text = result.text
            self.last_audio = result.audio

            if self.dictation_event.is_set():
                self.dictation_event.clear()
                try:
                    paste_text(text)
                    self._notify("Dictated text into the focused app.")
                except Exception as exc:
                    print(f"[DICTATION] Couldn't paste text: {exc}")
                continue

            if not contains_wake(text):
                continue

            # Barge-in: a new wake word interrupts Lisa mid-sentence.
            self.speech.stop()
            print("[WAKE] Wake word detected.")

            if not self._wake_commands_ready():
                continue

            command = clean_command(extract_after_wake(text))
            print(f"[EXTRACTED COMMAND] {command if command else '[none]'}")

            if command.lower().strip(" .!?") in _QUIET_PHRASES:
                self._language = result.language
                self._say("Okay.")
                continue

            if command:
                self._handle(command, result.audio, result.language)
                continue

            self._language = result.language
            self._say(f"Yes, {ADDRESS_TITLE}?")
            follow = self.listener.listen(timeout=8, phrase_limit=12)
            if follow is not None:
                self.last_audio = follow.audio
                print(f"[FOLLOW-UP] {follow.text}")
                self._handle(follow.text, follow.audio, follow.language)

            time.sleep(0.15)

        self.speech.stop()


def main():
    assistant = LisaAssistant()
    try:
        assistant.run()
    except KeyboardInterrupt:
        print()
        print("Lisa stopped.")
    except Exception as exc:
        print(f"Fatal Lisa error: {exc}")


if __name__ == "__main__":
    main()
