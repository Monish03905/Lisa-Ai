"""Secret detection and redaction for logs, prompts and UI output."""

from __future__ import annotations

import re

_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ('google_api_key', re.compile(r'AIza[0-9A-Za-z_\-]{30,45}')),
    ('openai_key', re.compile(r'\bsk-(?:proj-)?[A-Za-z0-9_\-]{16,}')),
    ('anthropic_key', re.compile(r'\bsk-ant-[A-Za-z0-9_\-]{16,}')),
    ('github_token', re.compile(r'\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}')),
    ('aws_key', re.compile(r'\bAKIA[0-9A-Z]{16}\b')),
    ('slack_token', re.compile(r'\bxox[baprs]-[A-Za-z0-9\-]{10,}')),
    ('private_key', re.compile(r'-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]{0,4096}?-----END [A-Z ]*PRIVATE KEY-----')),
    ('assignment', re.compile(r'(?i)\b(api[_-]?key|secret|token|password)\s*[=:]\s*["\']?([^\s"\']{8,})')),
)

REPLACEMENT = '[redacted]'


def redact(text: object) -> str:
    if text is None:
        return ''
    value = str(text)
    for name, pattern in _PATTERNS:
        if name == 'assignment':
            value = pattern.sub(lambda m: f"{m.group(1)}={REPLACEMENT}", value)
        else:
            value = pattern.sub(REPLACEMENT, value)
    return value


def contains_secret(text: object) -> bool:
    value = str(text or '')
    return any(pattern.search(value) for label, pattern in _PATTERNS if label != 'assignment')


def scrub(value: object) -> object:
    """Recursively redact strings in JSON-like structures."""
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, dict):
        return {key: scrub(item) for key, item in value.items()}
    if isinstance(value, list):
        return [scrub(item) for item in value]
    return value
