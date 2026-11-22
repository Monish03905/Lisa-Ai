"""Command router tests — website opens must win over generic AI."""

from unittest.mock import patch

from backend.commands import process_command


@patch('backend.skills.browser.webbrowser.open')
def test_wake_phrase_open_youtube(mock_open):
    result = process_command('hey lisa open youtube', use_ai=False)
    assert result['action'] == 'open_website'
    assert 'Opening' in result['response']
    mock_open.assert_called_once()


@patch('backend.skills.browser.webbrowser.open')
def test_search_action(mock_open):
    result = process_command('search for open source assistants', use_ai=False)
    assert result['action'] == 'web_search'
    mock_open.assert_called_once()


def test_restart_requires_confirmation():
    result = process_command("restart", use_ai=False)
    assert result["action"] == "confirmation_required"


@patch("backend.commands.restart", return_value="Restarting.")
def test_confirmed_restart_runs_only_after_confirmation(mock_restart):
    result = process_command("restart", use_ai=False, confirm_destructive=True)
    assert result["action"] == "restart"
    mock_restart.assert_called_once()


@patch("backend.commands.get_weather_summary")
def test_weather_requires_a_location_instead_of_guessing(mock_weather):
    result = process_command("what is the weather", use_ai=False)
    assert result["action"] == "clarification_required"
    mock_weather.assert_not_called()


@patch("backend.commands.get_weather_summary", return_value="Hyderabad: Clear, 30°C")
def test_weather_uses_the_requested_location(mock_weather):
    result = process_command("weather in Hyderabad", use_ai=False)
    assert result["action"] == "weather"
    mock_weather.assert_called_once_with("Hyderabad")
