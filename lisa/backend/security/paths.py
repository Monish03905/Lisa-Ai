"""Path sandboxing and sensitive-file rules for Lisa tools."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Iterable

SENSITIVE_NAMES = {
    '.env',
    '.env.local',
    'credentials.json',
    'contacts.json',
    'voiceprint.npz',
    'id_rsa',
    'id_ed25519',
    'known_hosts',
    'policy.json',
}
SENSITIVE_SUFFIXES = {'.pem', '.key', '.pfx', '.p12', '.kdbx'}
SENSITIVE_PARTS = {
    '.ssh',
    '.aws',
    '.gnupg',
    '.azure',
    'microsoft\\credentials',
    'microsoft\\protect',
    'google\\chrome\\user data',
    'microsoft\\edge\\user data',
}


class PathAccessError(PermissionError):
    pass


def normalize(raw: str | os.PathLike) -> Path:
    text = str(raw).strip().strip('"')
    return Path(os.path.expandvars(os.path.expanduser(text))).resolve(strict=False)


def is_sensitive(path: Path) -> bool:
    lowered = str(path).casefold()
    if path.name.casefold() in SENSITIVE_NAMES:
        return True
    if path.suffix.casefold() in SENSITIVE_SUFFIXES:
        return True
    if any(part in lowered for part in SENSITIVE_PARTS):
        return True
    if path.name.casefold() == 'config' and path.parent.name.casefold() == '.git':
        return True
    return False


def is_within(path: Path, root: Path) -> bool:
    try:
        path.resolve(strict=False).relative_to(root.resolve(strict=False))
        return True
    except ValueError:
        return False


def ensure_within(path: Path, roots: Iterable[Path], *, label: str = 'path') -> Path:
    normalized = path.resolve(strict=False)
    for root in roots:
        if is_within(normalized, root):
            return normalized
    allowed = ', '.join(str(root) for root in roots) or '(none configured)'
    raise PathAccessError(f"{label} is outside the allowed folders: {allowed}")


def safe(
    raw: str | os.PathLike,
    roots: Iterable[Path],
    *,
    must_exist: bool = False,
    allow_sensitive: bool = False,
    label: str = 'path',
) -> Path:
    path = ensure_within(normalize(raw), roots, label=label)
    if must_exist and not path.exists():
        raise FileNotFoundError(path)
    if not allow_sensitive and is_sensitive(path):
        raise PathAccessError(f"{label} points to a protected file.")
    return path


def describe(path: Path) -> str:
    try:
        return str(path.relative_to(Path.home()))
    except ValueError:
        return str(path)
