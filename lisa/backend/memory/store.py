"""SQLite persistence for memories, conversations, tasks, schedules and usage."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS memories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    content TEXT NOT NULL,
    importance REAL NOT NULL DEFAULT 0.5,
    source TEXT NOT NULL DEFAULT 'user',
    tags TEXT NOT NULL DEFAULT '[]',
    embedding BLOB,
    embedding_model TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    last_used_at REAL
);
CREATE INDEX IF NOT EXISTS memories_kind ON memories(kind);

CREATE TABLE IF NOT EXISTS conversations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    tokens INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL,
    FOREIGN KEY(conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS messages_conversation ON messages(conversation_id, id);

CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    goal TEXT NOT NULL,
    plan_json TEXT NOT NULL DEFAULT '[]',
    conversation_id INTEGER,
    status TEXT NOT NULL DEFAULT 'pending',
    current_step INTEGER NOT NULL DEFAULT 0,
    result TEXT NOT NULL DEFAULT '',
    error TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS task_steps (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL,
    idx INTEGER NOT NULL,
    description TEXT NOT NULL,
    tool TEXT NOT NULL,
    args_json TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'pending',
    output TEXT NOT NULL DEFAULT '',
    error TEXT NOT NULL DEFAULT '',
    started_at REAL,
    finished_at REAL,
    FOREIGN KEY(task_id) REFERENCES tasks(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS task_steps_task ON task_steps(task_id, idx);

CREATE TABLE IF NOT EXISTS schedules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    when_ts REAL NOT NULL,
    prompt TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'once',
    status TEXT NOT NULL DEFAULT 'pending',
    created_at REAL NOT NULL,
    last_run REAL
);

CREATE TABLE IF NOT EXISTS usage (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    prompt_tokens INTEGER NOT NULL DEFAULT 0,
    completion_tokens INTEGER NOT NULL DEFAULT 0,
    cost_usd REAL NOT NULL DEFAULT 0,
    task TEXT NOT NULL DEFAULT 'chat'
);

CREATE TABLE IF NOT EXISTS prefs (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS projects (
    name TEXT PRIMARY KEY,
    root TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    updated_at REAL NOT NULL
);
"""


class MemoryStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute('PRAGMA journal_mode=WAL')
            self._conn.execute('PRAGMA foreign_keys=ON')
            self._conn.executescript(_SCHEMA)
            self._conn.commit()
        self._migrate()

    def _migrate(self) -> None:
        """Small forward migrations; new databases already have the columns."""
        with self._lock:
            columns = {row[1] for row in self._conn.execute('PRAGMA table_info(memories)')}
            if 'expires_at' not in columns:
                self._conn.execute('ALTER TABLE memories ADD COLUMN expires_at REAL')
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # ------------------------------------------------------------------
    # Preferences
    # ------------------------------------------------------------------
    def set_pref(self, key: str, value: str) -> None:
        with self._lock:
            self._conn.execute(
                'INSERT INTO prefs(key, value, updated_at) VALUES(?, ?, ?) '
                'ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at',
                (key, str(value), time.time()),
            )
            self._conn.commit()

    def get_pref(self, key: str, default: str = '') -> str:
        with self._lock:
            row = self._conn.execute('SELECT value FROM prefs WHERE key=?', (key,)).fetchone()
        return row['value'] if row else default

    def prefs(self) -> dict[str, str]:
        with self._lock:
            rows = self._conn.execute('SELECT key, value FROM prefs ORDER BY key').fetchall()
        return {row['key']: row['value'] for row in rows}

    # ------------------------------------------------------------------
    # Memories
    # ------------------------------------------------------------------
    def add_memory(
        self,
        kind: str,
        content: str,
        *,
        importance: float = 0.5,
        source: str = 'user',
        tags: list[str] | None = None,
        embedding: bytes | None = None,
        embedding_model: str = '',
        expires_at: float | None = None,
    ) -> int:
        now = time.time()
        with self._lock:
            cursor = self._conn.execute(
                'INSERT INTO memories(kind, content, importance, source, tags, embedding, embedding_model, created_at, updated_at, expires_at) '
                'VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                (kind, content, float(importance), source, json.dumps(tags or []), embedding, embedding_model, now, now, expires_at),
            )
            self._conn.commit()
            return int(cursor.lastrowid)

    def update_memory(
        self,
        memory_id: int,
        *,
        content: str | None = None,
        importance: float | None = None,
        embedding: bytes | None = None,
        embedding_model: str | None = None,
        source: str | None = None,
        expires_at: float | None = None,
    ) -> None:
        fields = ['updated_at=?']
        values: list = [time.time()]
        for column, value in (
            ('content', content),
            ('importance', importance),
            ('embedding', embedding),
            ('embedding_model', embedding_model),
            ('source', source),
            ('expires_at', expires_at),
        ):
            if value is not None:
                fields.append(f'{column}=?')
                values.append(value)
        values.append(memory_id)
        with self._lock:
            self._conn.execute(f'UPDATE memories SET {", ".join(fields)} WHERE id=?', values)
            self._conn.commit()

    def expired_memory_ids(self, now: float | None = None) -> list[int]:
        moment = time.time() if now is None else float(now)
        with self._lock:
            rows = self._conn.execute(
                'SELECT id FROM memories WHERE expires_at IS NOT NULL AND expires_at <= ?',
                (moment,),
            ).fetchall()
        return [int(row['id']) for row in rows]

    def purge_expired(self, now: float | None = None) -> int:
        moment = time.time() if now is None else float(now)
        with self._lock:
            cursor = self._conn.execute(
                'DELETE FROM memories WHERE expires_at IS NOT NULL AND expires_at <= ?',
                (moment,),
            )
            self._conn.commit()
            return int(cursor.rowcount or 0)

    # ------------------------------------------------------------------
    # Backup and restore
    # ------------------------------------------------------------------
    def backup(self, target: str | Path) -> Path:
        destination = Path(target)
        destination.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            handle = sqlite3.connect(str(destination))
            try:
                self._conn.backup(handle)
            finally:
                handle.close()
        return destination

    def restore(self, source: str | Path) -> Path:
        import shutil

        origin = Path(source)
        if not origin.is_file():
            raise ValueError(f'Backup file not found: {origin}')
        safety = self.path.with_name(self.path.name + '.pre-restore')
        self.backup(safety)
        with self._lock:
            self._conn.close()
            for suffix in ('-wal', '-shm'):
                sidecar = Path(str(self.path) + suffix)
                if sidecar.exists():
                    sidecar.unlink()
            shutil.copy2(origin, self.path)
            self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
            self._conn.row_factory = sqlite3.Row
            self._conn.execute('PRAGMA journal_mode=WAL')
            self._conn.execute('PRAGMA foreign_keys=ON')
            self._conn.commit()
        self._migrate()
        return safety

    def delete_memory(self, memory_id: int) -> bool:
        with self._lock:
            cursor = self._conn.execute('DELETE FROM memories WHERE id=?', (memory_id,))
            self._conn.commit()
            return cursor.rowcount > 0

    def get_memory(self, memory_id: int) -> dict | None:
        with self._lock:
            row = self._conn.execute('SELECT * FROM memories WHERE id=?', (memory_id,)).fetchone()
        return dict(row) if row else None

    def list_memories(self, limit: int = 100, kind: str | None = None) -> list[dict]:
        query = 'SELECT * FROM memories'
        params: list = []
        if kind:
            query += ' WHERE kind=?'
            params.append(kind)
        query += ' ORDER BY updated_at DESC LIMIT ?'
        params.append(limit)
        with self._lock:
            rows = self._conn.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    def all_memories(self, limit: int = 1000) -> list[dict]:
        with self._lock:
            rows = self._conn.execute('SELECT * FROM memories ORDER BY updated_at DESC LIMIT ?', (limit,)).fetchall()
        return [dict(row) for row in rows]

    def touch_memories(self, ids: list[int]) -> None:
        if not ids:
            return
        now = time.time()
        with self._lock:
            self._conn.executemany('UPDATE memories SET last_used_at=? WHERE id=?', [(now, item) for item in ids])
            self._conn.commit()

    def count_memories(self) -> int:
        with self._lock:
            row = self._conn.execute('SELECT COUNT(*) AS total FROM memories').fetchone()
        return int(row['total'])

    # ------------------------------------------------------------------
    # Conversations
    # ------------------------------------------------------------------
    def create_conversation(self, title: str = 'New conversation') -> int:
        now = time.time()
        with self._lock:
            cursor = self._conn.execute(
                'INSERT INTO conversations(title, created_at, updated_at) VALUES(?, ?, ?)',
                (title[:120], now, now),
            )
            self._conn.commit()
            return int(cursor.lastrowid)

    def latest_conversation(self) -> dict | None:
        with self._lock:
            row = self._conn.execute('SELECT * FROM conversations ORDER BY updated_at DESC LIMIT 1').fetchone()
        return dict(row) if row else None

    def conversations(self, limit: int = 20) -> list[dict]:
        with self._lock:
            rows = self._conn.execute('SELECT * FROM conversations ORDER BY updated_at DESC LIMIT ?', (limit,)).fetchall()
        return [dict(row) for row in rows]

    def add_message(self, conversation_id: int, role: str, content: str, tokens: int = 0) -> int:
        now = time.time()
        with self._lock:
            cursor = self._conn.execute(
                'INSERT INTO messages(conversation_id, role, content, tokens, created_at) VALUES(?, ?, ?, ?, ?)',
                (conversation_id, role, content, int(tokens), now),
            )
            self._conn.execute('UPDATE conversations SET updated_at=? WHERE id=?', (now, conversation_id))
            self._conn.commit()
            return int(cursor.lastrowid)

    def messages(self, conversation_id: int, limit: int = 50) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                'SELECT * FROM messages WHERE conversation_id=? ORDER BY id DESC LIMIT ?',
                (conversation_id, limit),
            ).fetchall()
        return [dict(row) for row in reversed(rows)]

    def message_count(self, conversation_id: int) -> int:
        with self._lock:
            row = self._conn.execute('SELECT COUNT(*) AS total FROM messages WHERE conversation_id=?', (conversation_id,)).fetchone()
        return int(row['total'])

    def set_summary(self, conversation_id: int, summary: str) -> None:
        with self._lock:
            self._conn.execute(
                'UPDATE conversations SET summary=?, updated_at=? WHERE id=?',
                (summary, time.time(), conversation_id),
            )
            self._conn.commit()

    def get_summary(self, conversation_id: int) -> str:
        with self._lock:
            row = self._conn.execute('SELECT summary FROM conversations WHERE id=?', (conversation_id,)).fetchone()
        return row['summary'] if row else ''

    def delete_conversation(self, conversation_id: int) -> None:
        with self._lock:
            self._conn.execute('DELETE FROM conversations WHERE id=?', (conversation_id,))
            self._conn.commit()

    # ------------------------------------------------------------------
    # Tasks
    # ------------------------------------------------------------------
    def create_task(self, goal: str, plan: list[dict], conversation_id: int | None = None) -> int:
        now = time.time()
        with self._lock:
            cursor = self._conn.execute(
                'INSERT INTO tasks(goal, plan_json, conversation_id, created_at, updated_at) VALUES(?, ?, ?, ?, ?)',
                (goal, json.dumps(plan), conversation_id, now, now),
            )
            task_id = int(cursor.lastrowid)
            for index, step in enumerate(plan):
                self._conn.execute(
                    'INSERT INTO task_steps(task_id, idx, description, tool, args_json) VALUES(?, ?, ?, ?, ?)',
                    (
                        task_id,
                        index,
                        str(step.get('description', '')),
                        str(step.get('tool', 'answer')),
                        json.dumps(step.get('args') or {}),
                    ),
                )
            self._conn.commit()
        return task_id

    def update_task(self, task_id: int, **fields) -> None:
        allowed = {'status', 'current_step', 'result', 'error'}
        updates = {key: value for key, value in fields.items() if key in allowed}
        if not updates:
            return
        assignments = ', '.join(f'{key}=?' for key in updates)
        values = list(updates.values()) + [time.time(), task_id]
        with self._lock:
            self._conn.execute(f'UPDATE tasks SET {assignments}, updated_at=? WHERE id=?', values)
            self._conn.commit()

    def get_task(self, task_id: int) -> dict | None:
        with self._lock:
            row = self._conn.execute('SELECT * FROM tasks WHERE id=?', (task_id,)).fetchone()
        if not row:
            return None
        task = dict(row)
        task['plan'] = json.loads(task.get('plan_json') or '[]')
        task['steps'] = self.steps_for(task_id)
        return task

    def list_tasks(self, limit: int = 30) -> list[dict]:
        with self._lock:
            rows = self._conn.execute('SELECT * FROM tasks ORDER BY updated_at DESC LIMIT ?', (limit,)).fetchall()
        result = []
        for row in rows:
            task = dict(row)
            task['plan'] = json.loads(task.get('plan_json') or '[]')
            result.append(task)
        return result

    def steps_for(self, task_id: int) -> list[dict]:
        with self._lock:
            rows = self._conn.execute('SELECT * FROM task_steps WHERE task_id=? ORDER BY idx', (task_id,)).fetchall()
        return [dict(row) for row in rows]

    def set_plan(self, task_id: int, plan: list[dict]) -> None:
        with self._lock:
            self._conn.execute('DELETE FROM task_steps WHERE task_id=?', (task_id,))
            for index, step in enumerate(plan):
                self._conn.execute(
                    'INSERT INTO task_steps(task_id, idx, description, tool, args_json, status) VALUES(?, ?, ?, ?, ?, ?)',
                    (
                        task_id,
                        index,
                        str(step.get('description', '')),
                        str(step.get('tool', '')),
                        json.dumps(step.get('args') or {}, ensure_ascii=False),
                        'pending',
                    ),
                )
            self._conn.execute(
                'UPDATE tasks SET plan_json=?, current_step=0, updated_at=? WHERE id=?',
                (json.dumps(plan), time.time(), task_id),
            )
            self._conn.commit()

    def update_step(self, step_id: int, **fields) -> None:
        allowed = {'status', 'output', 'error', 'started_at', 'finished_at'}
        updates = {key: value for key, value in fields.items() if key in allowed}
        if not updates:
            return
        assignments = ', '.join(f'{key}=?' for key in updates)
        with self._lock:
            self._conn.execute(f'UPDATE task_steps SET {assignments} WHERE id=?', list(updates.values()) + [step_id])
            self._conn.commit()

    # ------------------------------------------------------------------
    # Schedules
    # ------------------------------------------------------------------
    def add_schedule(self, when_ts: float, prompt: str, kind: str = 'once') -> int:
        with self._lock:
            cursor = self._conn.execute(
                'INSERT INTO schedules(when_ts, prompt, kind, created_at) VALUES(?, ?, ?, ?)',
                (float(when_ts), prompt, kind, time.time()),
            )
            self._conn.commit()
            return int(cursor.lastrowid)

    def due_schedules(self, now: float | None = None) -> list[dict]:
        now = time.time() if now is None else now
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM schedules WHERE status='pending' AND when_ts<=? ORDER BY when_ts",
                (now,),
            ).fetchall()
        return [dict(row) for row in rows]

    def mark_schedule(self, schedule_id: int, status: str, when_ts: float | None = None) -> None:
        with self._lock:
            if when_ts is not None:
                self._conn.execute(
                    'UPDATE schedules SET status=?, last_run=?, when_ts=? WHERE id=?',
                    (status, time.time(), when_ts, schedule_id),
                )
            else:
                self._conn.execute(
                    'UPDATE schedules SET status=?, last_run=? WHERE id=?',
                    (status, time.time(), schedule_id),
                )
            self._conn.commit()

    def cancel_schedule(self, schedule_id: int) -> None:
        self.mark_schedule(schedule_id, 'cancelled')

    def list_schedules(self, limit: int = 30) -> list[dict]:
        with self._lock:
            rows = self._conn.execute('SELECT * FROM schedules ORDER BY when_ts LIMIT ?', (limit,)).fetchall()
        return [dict(row) for row in rows]

    # ------------------------------------------------------------------
    # Usage
    # ------------------------------------------------------------------
    def record_usage(
        self,
        provider: str,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        cost_usd: float,
        task: str = 'chat',
    ) -> None:
        with self._lock:
            self._conn.execute(
                'INSERT INTO usage(ts, provider, model, prompt_tokens, completion_tokens, cost_usd, task) '
                'VALUES(?, ?, ?, ?, ?, ?, ?)',
                (time.time(), provider, model, int(prompt_tokens), int(completion_tokens), float(cost_usd), task),
            )
            self._conn.commit()

    def usage_totals(self, since_ts: float | None = None) -> dict:
        query = 'SELECT COUNT(*) AS calls, COALESCE(SUM(prompt_tokens),0) AS prompt_tokens, ' \
                'COALESCE(SUM(completion_tokens),0) AS completion_tokens, COALESCE(SUM(cost_usd),0) AS cost_usd FROM usage'
        params: list = []
        if since_ts is not None:
            query += ' WHERE ts>=?'
            params.append(since_ts)
        with self._lock:
            row = self._conn.execute(query, params).fetchone()
        return dict(row) if row else {}

    def usage_recent(self, limit: int = 20) -> list[dict]:
        with self._lock:
            rows = self._conn.execute('SELECT * FROM usage ORDER BY id DESC LIMIT ?', (limit,)).fetchall()
        return [dict(row) for row in rows]

    # ------------------------------------------------------------------
    # Projects
    # ------------------------------------------------------------------
    def remember_project(self, name: str, root: str, notes: str = '') -> None:
        with self._lock:
            self._conn.execute(
                'INSERT INTO projects(name, root, notes, updated_at) VALUES(?, ?, ?, ?) '
                'ON CONFLICT(name) DO UPDATE SET root=excluded.root, notes=excluded.notes, updated_at=excluded.updated_at',
                (name[:80], root, notes, time.time()),
            )
            self._conn.commit()

    def list_projects(self, limit: int = 20) -> list[dict]:
        with self._lock:
            rows = self._conn.execute('SELECT * FROM projects ORDER BY updated_at DESC LIMIT ?', (limit,)).fetchall()
        return [dict(row) for row in rows]
