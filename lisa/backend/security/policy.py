"""Persistent permission policy shared by tools, orchestrator and UI."""

from __future__ import annotations

import json
import os
from pathlib import Path

from config import (
    AGENT_MAX_STEPS,
    ALLOWED_READ_ROOTS,
    ALLOWED_WRITE_ROOTS,
    POLICY_PATH,
)

LEVELS = ('allow', 'ask', 'deny')

DEFAULT_PERMISSIONS: dict[str, str] = {
    'fs.read': 'allow',
    'fs.write': 'ask',
    'fs.delete': 'ask',
    'apps.control': 'allow',
    'input.control': 'ask',
    'browser.control': 'allow',
    'screen.capture': 'allow',
    'clipboard.read': 'allow',
    'clipboard.write': 'allow',
    'system.power': 'ask',
    'system.settings': 'allow',
    'communication.send': 'ask',
    'mail.read': 'allow',
    'mail.send': 'ask',
    'calendar.read': 'allow',
    'calendar.write': 'ask',
    'audio.record': 'ask',
    'shell.execute': 'ask',
    'image.generate': 'allow',
    'plugins.install': 'ask',
    'memory.write': 'allow',
    'memory.delete': 'ask',
}

DEFAULT_SHELL_ALLOWLIST = [
    'git', 'python', 'py', 'pytest', 'pip', 'npm', 'node', 'npx',
    'dir', 'where', 'tasklist', 'echo', 'type',
]


class SecurityPolicy:
    def __init__(self, data: dict, path: str | Path = POLICY_PATH) -> None:
        self.path = Path(path)
        self.permissions = dict(DEFAULT_PERMISSIONS)
        self.permissions.update(data.get('permissions') or {})
        for key, value in list(self.permissions.items()):
            if value not in LEVELS:
                self.permissions[key] = 'ask'
        self.read_roots = [Path(item).expanduser() for item in (data.get('read_roots') or ALLOWED_READ_ROOTS)]
        self.write_roots = [Path(item).expanduser() for item in (data.get('write_roots') or ALLOWED_WRITE_ROOTS)]
        self.shell_allowlist = list(data.get('shell_allowlist') or DEFAULT_SHELL_ALLOWLIST)
        self.max_steps = int(data.get('max_steps') or AGENT_MAX_STEPS)

    @classmethod
    def defaults(cls, path: str | Path = POLICY_PATH) -> 'SecurityPolicy':
        return cls({}, path=path)

    @classmethod
    def load(cls, path: str | Path = POLICY_PATH) -> 'SecurityPolicy':
        target = Path(path)
        if not target.is_file():
            policy = cls.defaults(target)
            policy.save()
            return policy
        try:
            data = json.loads(target.read_text(encoding='utf-8'))
        except (OSError, json.JSONDecodeError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        return cls(data, path=target)

    def to_dict(self) -> dict:
        return {
            'version': 1,
            'permissions': self.permissions,
            'read_roots': [str(path) for path in self.read_roots],
            'write_roots': [str(path) for path in self.write_roots],
            'shell_allowlist': self.shell_allowlist,
            'max_steps': self.max_steps,
        }

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix('.tmp')
        temp.write_text(json.dumps(self.to_dict(), indent=2), encoding='utf-8')
        os.replace(temp, self.path)

    def level(self, permission: str) -> str:
        return self.permissions.get(permission, 'ask')

    def allows(self, permission: str) -> bool:
        return self.level(permission) == 'allow'

    def needs_approval(self, permission: str) -> bool:
        return self.level(permission) == 'ask'

    def denied(self, permission: str) -> bool:
        return self.level(permission) == 'deny'

    def set_permission(self, permission: str, level: str) -> None:
        if level not in LEVELS:
            raise ValueError(f'Unknown permission level: {level}')
        self.permissions[permission] = level
        self.save()
