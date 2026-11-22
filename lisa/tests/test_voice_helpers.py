from backend.voice.language import (
    detect_language,
    edge_voice,
    language_key,
    script_language,
    speech_language_tags,
)
from backend.voice.tts import clean_for_speech
from backend.voice.wake import clean_command, contains_wake, extract_after_wake, wake_only


def test_language_detection_for_indic_scripts():
    assert detect_language('హలో లిసా') == 'te'
    assert detect_language('नमस्ते लिसा') == 'hi'
    assert detect_language('வணக்கம் லிசா') == 'ta'
    assert detect_language('ನಮಸ್ಕಾರ ಲಿಸಾ') == 'kn'
    assert detect_language('hello lisa') == 'en'
    assert script_language('plain english') is None


def test_voice_selection_helpers():
    assert language_key('Telugu') == 'te'
    assert language_key('en-US') == 'en'
    assert language_key('') == 'en'
    assert edge_voice('te') == edge_voice('Telugu')
    assert speech_language_tags(['Telugu', 'english']) == ['te-IN', 'en-IN']


def test_wake_word_extraction_and_cleanup():
    assert contains_wake('Hey Lisa, open YouTube')
    assert not contains_wake('open YouTube')

    assert extract_after_wake('Hey Lisa, open YouTube') == 'open YouTube'
    assert clean_command('Lisa: open YouTube') == 'open YouTube'
    assert wake_only('hey lisa') is True
    assert wake_only('hey lisa, open youtube') is False


def test_clean_for_speech_strips_markup_and_emoji():
    raw = 'Hello **world** [docs](https://example.com) https://example.com 🎉\n```python\nprint(1)\n```'
    cleaned = clean_for_speech(raw)

    assert '**' not in cleaned
    assert 'https://' not in cleaned
    assert '🎉' not in cleaned
    assert 'print(1)' not in cleaned
    assert 'Hello world docs link' in cleaned
