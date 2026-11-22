"""Language detection and voice selection for English and Indian languages."""

from __future__ import annotations

import re

from config import EDGE_TTS_VOICES, SPEECH_LANGUAGES

_SCRIPTS = {
    'te': ('\u0c00', '\u0c7f'),
    'hi': ('\u0900', '\u097f'),
    'ta': ('\u0b80', '\u0bff'),
    'kn': ('\u0c80', '\u0cff'),
}

_LANGUAGE_NAMES = {
    'telugu': 'te',
    'hindi': 'hi',
    'tamil': 'ta',
    'kannada': 'kn',
    'english': 'en',
}

_ROMAN_TELUGU = {
    'chey', 'cheyyi', 'cheyandi', 'chesi', 'chesai', 'chudu', 'chudandi', 'chusthuna',
    'ela', 'elaa', 'enti', 'emiti', 'undi', 'unnayi', 'kavali', 'kaavali', 'vaddu',
    'pettu', 'pettandi', 'matladu', 'matladandi', 'cheppu', 'cheppandi', 'koraku',
    'gurinchi', 'ippudu', 'tarvata', 'ledu', 'avunu', 'kadu', 'baagunna', 'bagunna',
    'ra', 'raa', 'andi', 'garu', 'anna', 'akka', 'ayya', 'ammā', 'em', 'enti',
}

_ROMAN_HINDI = {
    'karo', 'karna', 'kijiye', 'hai', 'nahi', 'kya', 'kaise', 'acha', 'theek',
    'batao', 'dikhao', 'kholo', 'band', 'chalao', 'banao', 'mujhe', 'mera', 'meri',
}


def script_language(text: str) -> str | None:
    for code, (start, end) in _SCRIPTS.items():
        if any(start <= char <= end for char in str(text or '')):
            return code
    return None


def looks_roman_indic(text: str) -> str | None:
    words = set(re.findall(r'[a-z]+', str(text or '').lower()))
    if not words:
        return None
    telugu = len(words & _ROMAN_TELUGU)
    hindi = len(words & _ROMAN_HINDI)
    if telugu >= 2 and telugu >= hindi:
        return 'telugu-roman'
    if hindi >= 2:
        return 'hindi-roman'
    return None


def detect_language(text: str, default: str = 'en') -> str:
    scripted = script_language(text)
    if scripted:
        return scripted
    return default


def language_key(value: str) -> str:
    lowered = str(value or '').strip().lower()
    if not lowered:
        return 'en'
    for name, code in _LANGUAGE_NAMES.items():
        if name in lowered:
            return code
    head = re.split(r'[-_]', lowered)[0]
    return head if head in EDGE_TTS_VOICES else 'en'


def speech_language_tags(preferred: list[str] | None = None) -> list[str]:
    tags: list[str] = []
    for item in preferred or list(SPEECH_LANGUAGES):
        code = language_key(item)
        tag = item if re.search(r'-[A-Za-z]{2}$', str(item)) else {
            'en': 'en-IN',
            'te': 'te-IN',
            'hi': 'hi-IN',
            'ta': 'ta-IN',
            'kn': 'kn-IN',
        }.get(code, 'en-IN')
        if tag not in tags:
            tags.append(tag)
    return tags or ['en-IN']


def edge_voice(language: str) -> str:
    return EDGE_TTS_VOICES.get(language_key(language), EDGE_TTS_VOICES['en'])


def speech_name(language: str) -> str:
    return {
        'en': 'English',
        'te': 'Telugu',
        'hi': 'Hindi',
        'ta': 'Tamil',
        'kn': 'Kannada',
    }.get(language_key(language), 'English')
