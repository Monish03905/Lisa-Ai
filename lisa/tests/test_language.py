from backend.skills.language import normalize_bilingual


def test_roman_telugu_open_phrase():
    assert normalize_bilingual("YouTube open cheyyi") == "open youtube"


def test_telugu_script_open_phrase():
    assert normalize_bilingual("తెరువు YouTube") == "open youtube"


def test_roman_telugu_message_phrase():
    assert normalize_bilingual("message pampu") == "send message"
