"""
Lisa voice agent — always listening for "Hey Lisa".
"""

from __future__ import annotations

import re
import sys
import threading
import time
from pathlib import Path

import speech_recognition as sr

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config import ADDRESS_TITLE, ASSISTANT_NAME, SPEECH_LANGUAGE, WAKE_WORD
from backend.commands import confirm_shutdown, process_command
from backend.skills.system import restart, shutdown
from backend.voice import play_boot_sound, speak_text
from backend.dictation import GlobalDictationHotkey, paste_text


_assistant_lower = ASSISTANT_NAME.lower()


# ============================================================
# WAKE PHRASES
# ============================================================

WAKE_PHRASES = tuple(
    dict.fromkeys(
        (
            f"hey {_assistant_lower}",
            f"ok {_assistant_lower}",
            f"okay {_assistant_lower}",
            f"hello {_assistant_lower}",
            _assistant_lower,

            "hey lisa",
            "ok lisa",
            "okay lisa",
            "hello lisa",
            "lisa",

            "hey assistant",
            "ok assistant",
            "okay assistant",
            "assistant",

            f"hey {WAKE_WORD}",
            f"ok {WAKE_WORD}",
            f"okay {WAKE_WORD}",
            WAKE_WORD,
        )
    )
)


class LisaAssistant:

    def __init__(self, on_message=None, on_status=None):
        self.on_message = on_message
        self.on_status = on_status
        self._status = None
        self.stop_event = threading.Event()
        self.recognizer = sr.Recognizer()

        # Better behavior in different room/background noise
        self.recognizer.dynamic_energy_threshold = True
        self.recognizer.pause_threshold = 0.7
        self.recognizer.phrase_threshold = 0.3
        self.recognizer.non_speaking_duration = 0.5

        self.microphone = sr.Microphone()
        self.last_audio = None
        self.dictation_event = threading.Event()
        self.dictation_hotkey = None
        self._lock_notice_at = 0.0

    def _set_status(self, status: str) -> None:
        """Publish operational state without logging or retaining transcripts."""
        if status == self._status:
            return
        self._status = status
        if self.on_status:
            self.on_status(status)

    # ========================================================
    # LISTEN
    # ========================================================

    def _listen_once(
        self,
        timeout: float = 8,
        phrase_limit: float = 12
    ) -> str:

        try:
            self._set_status("Listening for ‘Hey Lisa’")
            with self.microphone as source:

                audio = self.recognizer.listen(
                    source,
                    timeout=timeout,
                    phrase_time_limit=phrase_limit
                )
                self.last_audio = audio

        except sr.WaitTimeoutError:
            return ""

        except Exception as exc:
            print(f"[MIC ERROR] {exc}")
            self._set_status("Microphone error — check the selected input device")
            return ""

        try:
            self._set_status("Recognizing speech…")

            try:
                text = self.recognizer.recognize_google(audio, language=SPEECH_LANGUAGE)
            except sr.UnknownValueError:
                if SPEECH_LANGUAGE.lower() == "te-in":
                    return ""
                text = self.recognizer.recognize_google(audio, language="te-IN")

            text = text.strip()

            if text:
                print(f"[HEARD] {text}")
                self._set_status("Speech recognized — listening for ‘Hey Lisa’")

            return text

        except sr.UnknownValueError:
            return ""

        except sr.RequestError as exc:
            print(f"[SPEECH API ERROR] {exc}")
            self._set_status("Speech recognition unavailable — check internet access")
            return ""

        except Exception as exc:
            print(f"[SPEECH ERROR] {exc}")
            self._set_status("Speech recognition error — see diagnostic console")
            return ""

    # ========================================================
    # WAKE WORD DETECTION
    # ========================================================

    def _contains_wake(self, text: str) -> bool:

        lowered = text.lower().strip()

        for phrase in WAKE_PHRASES:

            if phrase in lowered:
                return True

        return False

    # ========================================================
    # REMOVE WAKE WORD
    # ========================================================

    def _extract_after_wake(self, text: str) -> str:

        lowered = text.lower()

        # Longest phrase first
        for phrase in sorted(
            WAKE_PHRASES,
            key=len,
            reverse=True
        ):

            index = lowered.find(phrase)

            if index != -1:

                command = text[
                    index + len(phrase):
                ]

                command = command.strip(
                    " ,.!?;:-"
                )

                return command

        return text.strip()

    # ========================================================
    # CLEAN VOICE COMMAND
    # ========================================================

    def _clean_command(self, command: str) -> str:

        command = command.strip()

        # Remove accidental punctuation
        command = command.strip(
            " ,.!?;:-"
        )

        # Google speech recognition sometimes produces
        # repeated assistant names.
        patterns = [
            r"^(hey\s+)?lisa[\s,:-]+",
            r"^(hey\s+)?assistant[\s,:-]+",
        ]

        for pattern in patterns:

            command = re.sub(
                pattern,
                "",
                command,
                flags=re.IGNORECASE
            )

        return command.strip()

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
            if self.on_message:
                self.on_message(
                    ASSISTANT_NAME,
                    "Wake-word commands are locked until voice enrollment. "
                    "Ctrl+Shift+Space dictation still works.",
                )
        return False

    # ========================================================
    # HANDLE COMMAND
    # ========================================================

    def _handle(self, command: str, command_audio=None):

        command = self._clean_command(command)

        print()
        print("=" * 60)
        print(f"[COMMAND] {command}")
        print("=" * 60)

        if not command:

            speak_text(
                "What can I do for you?"
            )

            return

        from backend.speaker_auth import verify_audio
        self._set_status("Checking speaker match…")
        verified, score = verify_audio(command_audio if command_audio is not None else self.last_audio)
        print(f"[VOICE ID] {'accepted' if verified else 'rejected'}" + (f" score={score:.3f}" if score is not None else ""))
        if not verified:
            self._set_status("Voice match failed — command was not run")
            if self.on_message:
                self.on_message(ASSISTANT_NAME, "I heard a request, but couldn't match it to the enrolled voice. No action was taken.")
            return

        self._set_status("Working on your request…")

        if self.on_message:
            self.on_message(ADDRESS_TITLE, command)

        # ----------------------------------------------------
        # SHUTDOWN
        # ----------------------------------------------------

        lowered = command.lower()

        if any(word in lowered for word in ("shutdown", "shut down", "restart", "reboot")):

            action_word = "shut down" if "shutdown" in lowered or "shut down" in lowered else "restart"
            speak_text(f"{ADDRESS_TITLE}, are you sure you want to {action_word}? Say yes to confirm.")

            confirm = self._listen_once(
                timeout=6,
                phrase_limit=5
            )

            print(f"[CONFIRMATION] {confirm}")

            if (
                confirm
                and re.search(
                    r"\b(yes|yeah|confirm|affirmative)\b",
                    confirm.lower()
                )
            ):

                verified, _ = verify_audio(self.last_audio)
                if not verified:
                    speak_text("I couldn't verify your voice, so I cancelled that action.")
                    return
                if "shutdown" in lowered or "shut down" in lowered:
                    result = confirm_shutdown(True)
                    speak_text(result["response"])
                    shutdown()
                else:
                    speak_text(restart())

            else:

                result = confirm_shutdown(False)

                speak_text(
                    result["response"]
                )

            return

        # ----------------------------------------------------
        # NORMAL COMMAND
        # ----------------------------------------------------

        try:

            result = process_command(
                command,
                use_ai=True
            )

        except Exception as exc:

            print(
                f"[COMMAND ERROR] {exc}"
            )

            speak_text(
                "I couldn't complete that command."
            )

            return

        print(
            f"[RESULT] {result}"
        )

        response = result.get(
            "response",
            "Done."
        )

        if not response.lower().startswith(ADDRESS_TITLE.lower()):
            response = f"{ADDRESS_TITLE}, {response}"

        if self.on_message:
            self.on_message(ASSISTANT_NAME, response)

        speak_text(response)

    # ========================================================
    # MAIN LOOP
    # ========================================================

    def run(self):

        from backend.speaker_auth import enrolled

        voice_ready = enrolled()

        if not voice_ready:
            self._set_status("Enrollment needed for voice commands — dictation is ready")
            print("[VOICE ID] Not enrolled; wake-word commands are locked. Run enroll-voice.cmd.")
            if self.on_message:
                self.on_message(
                    ASSISTANT_NAME,
                    "Voice enrollment is required before I run wake-word commands. "
                    "Dictation with Ctrl+Shift+Space works now; run enroll-voice.cmd once to unlock voice commands.",
                )

        try:
            self._set_status("Calibrating microphone…")
            with self.microphone as source:
                self.recognizer.adjust_for_ambient_noise(source, duration=0.5)
        except Exception as exc:
            print(f"[MIC INIT ERROR] {exc}")
            self._set_status("Microphone unavailable — check Windows input settings")
            if self.on_message:
                self.on_message(ASSISTANT_NAME, f"Microphone calibration failed: {exc}. Check the selected Windows input device.")

        try:
            self.dictation_hotkey = GlobalDictationHotkey(self.dictation_event.set)
            self.dictation_hotkey.start()
            print("[DICTATION] Ctrl+Shift+Space: speak to paste into the focused app.")
        except Exception as exc:
            print(f"[DICTATION] Global hotkey unavailable: {exc}")
            if self.on_message:
                self.on_message(ASSISTANT_NAME, f"Global dictation shortcut unavailable: {exc}")

        play_boot_sound()

        if voice_ready:
            speak_text(
                f"Hi {ADDRESS_TITLE}, "
                f"{ASSISTANT_NAME} is online and listening."
            )
        else:
            speak_text(
                f"Hi {ADDRESS_TITLE}, {ASSISTANT_NAME} is online. "
                "Ctrl plus Shift plus Space dictates into any app. "
                "Run enroll-voice.cmd once to unlock voice commands."
            )

        print()
        print("=" * 60)
        print(
            f'Lisa integrated mode — say '
            f'"Hey {ASSISTANT_NAME}" anytime.'
        )
        print("=" * 60)
        print()
        print(
            f'Say "Hey {ASSISTANT_NAME}" '
            f'followed by your command.'
        )
        print(
            'Example: "Hey Lisa, open Notepad"'
        )
        print(
            'Example: "Hey Lisa, close Notepad"'
        )
        print()

        while not self.stop_event.is_set():

            self._set_status("Listening for ‘Hey Lisa’")

            try:

                dictation_pending = self.dictation_event.is_set()
                text = self._listen_once(
                    timeout=1.5 if dictation_pending else 1,
                    phrase_limit=30 if dictation_pending else 8
                )

            except KeyboardInterrupt:

                print()
                print("Lisa stopped.")

                break

            except Exception as exc:

                print(
                    f"[LOOP ERROR] {exc}"
                )

                time.sleep(0.5)

                continue

            if not text:
                continue

            if self.dictation_event.is_set():
                self.dictation_event.clear()
                try:
                    paste_text(text)
                    if self.on_message:
                        self.on_message(ASSISTANT_NAME, "Dictated text into the focused app.")
                except Exception as exc:
                    print(f"[DICTATION] Couldn't paste text: {exc}")
                continue

            # ------------------------------------------------
            # CHECK WAKE WORD
            # ------------------------------------------------

            if not self._contains_wake(text):
                continue

            print(
                f"[WAKE] Wake word detected."
            )

            if not self._wake_commands_ready():
                continue

            # ------------------------------------------------
            # EXTRACT COMMAND
            # ------------------------------------------------

            command = self._extract_after_wake(
                text
            )

            command = self._clean_command(
                command
            )

            print(
                f"[EXTRACTED COMMAND] "
                f"{command if command else '[none]'}"
            )

            # ------------------------------------------------
            # COMMAND ALREADY IN SAME SENTENCE
            # ------------------------------------------------

            if command:

                self._handle(command, self.last_audio)

            # ------------------------------------------------
            # WAKE WORD ONLY
            # ------------------------------------------------

            else:
                speak_text(f"Yes, {ADDRESS_TITLE}?")

                follow_up = self._listen_once(
                    timeout=8,
                    phrase_limit=12
                )

                if follow_up:

                    print(
                        f"[FOLLOW-UP] "
                        f"{follow_up}"
                    )

                    self._handle(follow_up, self.last_audio)

            time.sleep(0.15)


def main():

    assistant = LisaAssistant()

    try:
        assistant.run()

    except KeyboardInterrupt:

        print()
        print("Lisa stopped.")

    except Exception as exc:

        print(
            f"Fatal Lisa error: {exc}"
        )


if __name__ == "__main__":
    main()
