from unittest.mock import patch

from backend.skills.apps import close_application


@patch("backend.skills.apps.subprocess.run")
def test_close_application_does_not_force_kill_unsaved_work(mock_run):
    mock_run.return_value.returncode = 0
    assert close_application("notepad") == "Closed notepad."
    command = mock_run.call_args.args[0]
    assert "/F" not in command
