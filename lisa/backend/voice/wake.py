"""Wake-word helpers shared by the voice loop and tests."""

from __future__ import annotations

import re

from config import ASSISTANT_NAME, WAKE_WORD

_NAME = ASSISTANT_NAME.lower()


def _phrases() -> tuple[str, ...]:
    candidates = [
        f'hey {_NAME}', f'ok {_NAME}', f'okay {_NAME}', f'hello {_NAME}', f'hi {_NAME}', _NAME,
        'hey lisa', 'ok lisa', 'okay lisa', 'hello lisa', 'hi lisa', 'lisa',
        'hey assistant', 'ok assistant', 'okay assistant', 'assistant',
        f'hey {WAKE_WORD.lower()}', f'ok {WAKE_WORD.lower()}', f'okay {WAKE_WORD.lower()}', WAKE_WORD.lower(),
        'హే లిసా', 'లిసా', 'हे लिसा', 'लिसा', 'ஹே லிசா', 'லிசா', 'ಹೇ ಲಿಸಾ', 'ಲಿಸಾ',
        'he lisa', 'hay lisa', 'hey leesa',
    ]
    return tuple(dict.fromkeys(item.strip() for item in candidates if item.strip()))


WAKE_PHRASES = _phrases()


def contains_wake(text: str) -> bool:
    lowered = str(text or '').lower().strip()
    return any(phrase in lowered for phrase in WAKE_PHRASES)


def extract_after_wake(text: str) -> str:
    lowered = str(text or '').lower()
    for phrase in sorted(WAKE_PHRASES, key=len, reverse=True):
        index = lowered.find(phrase)
        if index != -1:
            return text[index + len(phrase):].strip(' ,.!?;:-\t\n')
    return str(text or '').strip()


def clean_command(text: str) -> str:
    command = str(text or '').strip().strip(' ,.!?;:-\t\n')
    for pattern in (r'^(hey\s+)?lisa[\s,:-]+', r'^(hey\s+)?assistant[\s,:-]+'):
        command = re.sub(pattern, '', command, flags=re.IGNORECASE)
    return command.strip()


def wake_only(text: str) -> bool:
    stripped = extract_after_wake(text)
    return contains_wake(text) and not clean_command(stripped)
