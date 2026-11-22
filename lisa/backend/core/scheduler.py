"""Reminders and recurring scheduled agent runs."""

from __future__ import annotations

import re
import threading
import time
from datetime import datetime, timedelta
from typing import Callable


def parse_when(when: str, now: datetime | None = None) -> tuple[float, str]:
    """Return (epoch_seconds, kind). Raises ValueError with a usable message."""
    text = ' '.join(str(when or '').strip().lower().split())
    current = now or datetime.now()
    if not text:
        raise ValueError('Give a time like 18:30, tomorrow 09:00, daily 08:00 or "in 20 minutes".')

    relative = re.match(r'^(?:in\s+)?(\d+)\s*(m|min|mins|minute|minutes|h|hr|hrs|hour|hours)$', text)
    if relative:
        amount = int(relative.group(1))
        unit = relative.group(2)
        delta = timedelta(minutes=amount) if unit.startswith('m') else timedelta(hours=amount)
        return (current + delta).timestamp(), 'once'

    daily = re.match(r'^(?:daily|every day)\s+(?:at\s+)?(\d{1,2}):(\d{2})$', text)
    if daily:
        hour, minute = int(daily.group(1)), int(daily.group(2))
        target = current.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if target <= current:
            target += timedelta(days=1)
        return target.timestamp(), 'daily'

    tomorrow = re.match(r'^tomorrow\s+(?:at\s+)?(\d{1,2}):(\d{2})$', text)
    if tomorrow:
        hour, minute = int(tomorrow.group(1)), int(tomorrow.group(2))
        target = (current + timedelta(days=1)).replace(hour=hour, minute=minute, second=0, microsecond=0)
        return target.timestamp(), 'once'

    clock = re.match(r'^(?:today\s+)?(?:at\s+)?(\d{1,2}):(\d{2})$', text)
    if clock:
        hour, minute = int(clock.group(1)), int(clock.group(2))
        if not (0 <= hour < 24 and 0 <= minute < 60):
            raise ValueError('That clock time is not valid.')
        target = current.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if target <= current:
            target += timedelta(days=1)
        return target.timestamp(), 'once'

    try:
        parsed = datetime.fromisoformat(text)
        return parsed.timestamp(), 'once'
    except ValueError:
        pass

    raise ValueError('I could not read that time. Try 18:30, tomorrow 09:00, daily 08:00 or "in 20 minutes".')


class Scheduler:
    def __init__(self, store, runner: Callable[[str], str], *, interval: int = 20, audit=None) -> None:
        self.store = store
        self.runner = runner
        self.interval = max(5, int(interval))
        self.audit = audit
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    def add(self, prompt: str, when: str, *, kind: str | None = None) -> int:
        text = str(prompt or '').strip()
        if not text:
            raise ValueError('A reminder needs some text.')
        when_ts, parsed_kind = parse_when(when)
        return self.store.add_schedule(when_ts, text, kind or parsed_kind)

    def list(self) -> list[dict]:
        rows = self.store.list_schedules(limit=50)
        result = []
        for row in rows:
            result.append(
                {
                    'id': row['id'],
                    'when': datetime.fromtimestamp(row['when_ts']).strftime('%Y-%m-%d %H:%M'),
                    'prompt': row['prompt'],
                    'kind': row.get('kind', 'once'),
                    'status': row.get('status', 'pending'),
                }
            )
        return result

    def cancel(self, schedule_id: int) -> bool:
        for row in self.store.list_schedules(limit=200):
            if int(row['id']) == int(schedule_id) and row.get('status') == 'pending':
                self.store.cancel_schedule(int(schedule_id))
                return True
        return False

    # ------------------------------------------------------------------
    # Runtime
    # ------------------------------------------------------------------
    def start(self) -> None:
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            self._stop.clear()
            self._thread = threading.Thread(target=self._loop, name='lisa-scheduler', daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        thread = self._thread
        if thread and thread.is_alive():
            thread.join(timeout=2)
        self._thread = None

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.tick()
            except Exception:
                pass
            self._stop.wait(self.interval)

    def tick(self) -> list[int]:
        fired: list[int] = []
        for row in self.store.due_schedules():
            self.store.mark_schedule(int(row['id']), 'running')
            fired.append(int(row['id']))
            threading.Thread(target=self._run, args=(row,), daemon=True).start()
        return fired

    def _run(self, row: dict) -> None:
        prompt = str(row['prompt'])
        error = ''
        result = ''
        try:
            result = self.runner(prompt)
        except Exception as exc:
            error = f'{type(exc).__name__}: {exc}'
        if self.audit is not None:
            self.audit.log('schedule.run', schedule_id=row['id'], prompt=prompt, error=error, result=str(result)[:2000])
        if str(row.get('kind')) == 'daily' and not error:
            self.store.mark_schedule(int(row['id']), 'pending', when_ts=float(row['when_ts']) + 86400)
        else:
            self.store.mark_schedule(int(row['id']), 'failed' if error else 'done')
