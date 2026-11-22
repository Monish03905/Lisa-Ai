from backend.assistant import LisaAssistant, WAKE_PHRASES


def test_lisa_wake_phrase_registered():
    assert "hey lisa" in WAKE_PHRASES


def test_speaker_rejection_is_visible_and_never_runs_a_command():
    from unittest.mock import patch

    messages = []
    statuses = []
    assistant = LisaAssistant.__new__(LisaAssistant)
    assistant.on_message = lambda speaker, message: messages.append((speaker, message))
    assistant.on_status = statuses.append
    assistant._status = None
    assistant.last_audio = None

    with patch("backend.speaker_auth.verify_audio", return_value=(False, 0.12)), \
         patch("backend.assistant.process_command") as process, \
         patch("backend.assistant.speak_text"):
        assistant._handle("open Notepad", None)

    process.assert_not_called()
    assert "couldn't match" in messages[-1][1]
    assert statuses[-1] == "Voice match failed — command was not run"


def test_wake_commands_stay_locked_without_enrollment():
    from unittest.mock import patch

    messages = []
    assistant = LisaAssistant.__new__(LisaAssistant)
    assistant.on_message = lambda speaker, message: messages.append((speaker, message))
    assistant.on_status = lambda _status: None
    assistant._status = None
    assistant._lock_notice_at = 0.0

    with patch("backend.speaker_auth.enrolled", return_value=False), \
         patch("backend.assistant.speak_text"):
        assert assistant._wake_commands_ready() is False
        assert assistant._wake_commands_ready() is False

    assert "locked" in messages[0][1]
    assert len(messages) == 1
