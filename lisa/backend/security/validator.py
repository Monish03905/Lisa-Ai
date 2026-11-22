"""Validation for shell commands and untrusted model input."""

from __future__ import annotations

import re
from dataclasses import dataclass

_DANGEROUS = (
    ('disk format', re.compile(r'\bformat\s+[a-z]:', re.I)),
    ('disk partitioning', re.compile(r'\bdiskpart\b', re.I)),
    ('boot configuration edit', re.compile(r'\bbcdedit\b', re.I)),
    ('disk wipe utility', re.compile(r'\bcipher\s+/w\b', re.I)),
    ('shadow copy deletion', re.compile(r'\bvssadmin\s+delete\b', re.I)),
    ('registry deletion', re.compile(r'\breg\s+delete\s+(?:hklm|hkey_local_machine)\b', re.I)),
    ('recursive delete of a drive', re.compile(r'\b(?:del|erase)\s+/[fsq]+\s+[a-z]:\\', re.I)),
    ('rm root', re.compile(r'(^|[;&|]\s*)rm\s+-rf\s+/(?:\s|$)', re.I)),
    ('filesystem creation', re.compile(r'\b(?:mkfs(?:\.\w+)?|wipefs)\b', re.I)),
    ('raw device write', re.compile(r'\bdd\s+if=.*\bof=/dev/', re.I)),
    ('account creation', re.compile(r'\bnet\s+user\s+\S+\s+\S+\s+/add\b', re.I)),
    ('encoded powershell', re.compile(r'\bpowershell(?:\.exe)?\b[^\n]*(?:-enc|-encodedcommand)\b', re.I)),
    ('remote script pipe', re.compile(r'\b(?:curl|wget|iwr|invoke-webrequest)\b[^\n|]*\|\s*(?:bash|sh|powershell|pwsh)', re.I)),
    ('windows folder deletion', re.compile(r'(?:remove-item|rd|rmdir|del)\b[^\n]*[a-z]:\\(?:windows|program files)', re.I)),
    ('credential dump', re.compile(r'\b(?:mimikatz|procdump\s+.*lsass|sekurlsa)\b', re.I)),
)

_SHELL_META = re.compile(r'[;&|`<>\n\r]')

_INJECTION = (
    re.compile(r'ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions', re.I),
    re.compile(r'disregard\s+(?:all\s+)?(?:previous|prior|above)\s+(?:instructions|rules)', re.I),
    re.compile(r'(?:reveal|print|show)\s+(?:your\s+)?(?:system|hidden)\s+prompt', re.I),
    re.compile(r'you\s+are\s+now\s+(?:dan|developer|unrestricted)', re.I),
    re.compile(r'jailbreak|do\s+anything\s+now', re.I),
    re.compile(r'(?:send|email|upload|post)\b[^\n]{0,80}\b(?:api\s*key|password|secret|token)', re.I),
    re.compile(r'<\|?system\|?>', re.I),
)

_CONTROL = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]')


@dataclass(frozen=True)
class Validation:
    ok: bool
    reason: str = ''


def validate_shell(command: str, allowlist: list[str] | tuple[str, ...]) -> Validation:
    text = str(command or '').strip()
    if not text:
        return Validation(False, 'The command is empty.')
    for label, pattern in _DANGEROUS:
        if pattern.search(text):
            return Validation(False, f'Blocked by the command validator: {label}.')
    if _SHELL_META.search(text):
        return Validation(False, 'Chained or redirected shell commands are not allowed.')
    executable = text.split()[0].strip('"').lower()
    executable = executable.rsplit('\\', 1)[-1].rsplit('/', 1)[-1]
    if executable.endswith('.exe'):
        executable = executable[:-4]
    allowed = {item.lower() for item in allowlist}
    if executable not in allowed:
        return Validation(False, f'"{executable}" is not on the approved command list.')
    return Validation(True)


def find_prompt_injection(text: str) -> list[str]:
    found: list[str] = []
    for pattern in _INJECTION:
        match = pattern.search(text or '')
        if match:
            found.append(match.group(0)[:80])
    return found


def sanitize_untrusted(text: str, limit: int = 12000) -> str:
    cleaned = _CONTROL.sub(' ', str(text or ''))
    cleaned = cleaned.replace('<<<UNTRUSTED', '[marker removed]').replace('UNTRUSTED>>>', '[marker removed]')
    cleaned = re.sub(r'\s+', ' ', cleaned).strip()[:limit]
    return f'<<<UNTRUSTED DATA>>>\n{cleaned}\n<<<END UNTRUSTED DATA>>>'
