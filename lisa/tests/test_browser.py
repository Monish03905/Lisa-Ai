"""Run: cd lisa && set PYTHONPATH=. && python -m pytest tests/ -q"""

from unittest.mock import patch

from backend.skills.browser import open_website_from_command, resolve_url, web_search_from_command


def test_resolve_aliases():
    assert resolve_url('youtube') == 'https://www.youtube.com'
    assert resolve_url('github.com') == 'https://github.com'


@patch('backend.skills.browser.webbrowser.open')
def test_open_command(_mock_open):
    assert open_website_from_command('open youtube') is not None
    assert 'Opening' in open_website_from_command('go to github')


@patch('backend.skills.browser.webbrowser.open')
def test_search_command(_mock_open):
    result = web_search_from_command('search for lisa assistant')
    assert result and 'Searching' in result
