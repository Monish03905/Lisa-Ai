"""Append-only audit log for tool calls, approvals and automation."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from backend.security.secrets import scrub


class AuditLog:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def log(self, event: str, **fields) -> dict:
        record = {
            'ts': time.time(),
            'event': event,
            **scrub(fields),
        }
        line = json.dumps(record, ensure_ascii=False, default=str)
        with self._lock:
            with self.path.open('a', encoding='utf-8') as handle:
                handle.write(line + '\n')
        return record

    def recent(self, limit: int = 50) -> list[dict]:
        if limit <= 0 or not self.path.is_file():
            return []
        with self._lock:
            try:
                lines = self.path.read_text(encoding='utf-8').splitlines()[-limit:]
            except OSError:
                return []
        records: list[dict] = []
        for line in lines:
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(item, dict):
                records.append(item)
        return records
