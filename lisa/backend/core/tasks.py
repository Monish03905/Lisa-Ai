"""Background task execution with persistence, cancellation and results."""

from __future__ import annotations

import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Callable

from config import TASK_TIMEOUT_SEC

ACTIVE_STATUSES = ('planning', 'waiting_for_approval', 'running', 'verifying')


class TaskManager:
    def __init__(self, store, workers: int = 3, timeout_seconds: int | None = None) -> None:
        self.store = store
        self.timeout_seconds = int(timeout_seconds if timeout_seconds is not None else TASK_TIMEOUT_SEC)
        self._pool = ThreadPoolExecutor(max_workers=max(1, int(workers)), thread_name_prefix='lisa-task')
        self._cancelled: dict[int, threading.Event] = {}
        self._futures: dict[int, Future] = {}
        self._deadlines: dict[int, float] = {}
        self._lock = threading.Lock()
        self.recover()

    def open(self, goal: str, conversation_id: int | None = None) -> int:
        task_id = self.store.create_task(str(goal), [], conversation_id)
        self.store.update_task(task_id, status='running')
        with self._lock:
            self._cancelled[task_id] = threading.Event()
            if self.timeout_seconds:
                self._deadlines[task_id] = time.time() + self.timeout_seconds
        return task_id

    # ------------------------------------------------------------------
    # Timeouts and recovery
    # ------------------------------------------------------------------
    def expired(self, task_id: int | None) -> bool:
        if task_id is None:
            return False
        with self._lock:
            deadline = self._deadlines.get(task_id)
        return bool(deadline and time.time() > deadline)

    def deadline(self, task_id: int) -> float | None:
        with self._lock:
            return self._deadlines.get(task_id)

    def describe_timeout(self, task_id: int) -> str:
        seconds = self.timeout_seconds
        return f'Task exceeded its {seconds // 60}m {seconds % 60}s time limit and was stopped safely.'

    def mark_verifying(self, task_id: int) -> None:
        self.store.update_task(task_id, status='verifying')

    def renew(self, task_id: int) -> None:
        """Give a resumed task a fresh timeout window and cancellation event."""
        with self._lock:
            self._cancelled.setdefault(task_id, threading.Event())
            if self.timeout_seconds:
                self._deadlines[task_id] = time.time() + self.timeout_seconds

    def recover(self) -> list[dict]:
        """Flag tasks interrupted by a restart so they can be resumed explicitly."""
        recovered: list[dict] = []
        for task in self.store.list_tasks(limit=100):
            if task.get('status') in ACTIVE_STATUSES:
                self.store.update_task(task_id=task['id'], status='paused', error='interrupted by restart')
                recovered.append(task)
        return recovered

    def steps(self, task_id: int) -> list[dict]:
        return self.store.steps_for(task_id)

    def set_plan(self, task_id: int, plan: list[dict]) -> list[dict]:
        self.store.set_plan(task_id, plan)
        return self.store.steps_for(task_id)

    def begin_step(self, task_id: int, step_id: int, index: int) -> None:
        self.store.update_step(step_id, status='running', started_at=time.time())
        self.store.update_task(task_id, current_step=index)

    def finish_step(self, step_id: int, output: str = '', error: str = '', status: str = 'done') -> None:
        self.store.update_step(
            step_id,
            status=status,
            output=str(output)[:8000],
            error=str(error)[:2000],
            finished_at=time.time(),
        )

    def finish(self, task_id: int, status: str, result: str = '', error: str = '') -> None:
        self.store.update_task(task_id, status=status, result=str(result)[:12000], error=str(error)[:2000])

    def cancel(self, task_id: int) -> bool:
        with self._lock:
            event = self._cancelled.get(task_id)
        if event is None:
            return False
        event.set()
        self.store.update_task(task_id, status='cancelled')
        return True

    def is_cancelled(self, task_id: int | None) -> bool:
        if task_id is None:
            return False
        with self._lock:
            event = self._cancelled.get(task_id)
        return bool(event and event.is_set())

    def stop_all(self) -> int:
        with self._lock:
            events = list(self._cancelled.values())
        for event in events:
            event.set()
        return len(events)

    def submit(self, goal: str, runner: Callable[[int], object], conversation_id: int | None = None) -> int:
        task_id = self.open(goal, conversation_id)
        future = self._pool.submit(self._wrap, task_id, runner)
        with self._lock:
            self._futures[task_id] = future
        return task_id

    def run_existing(self, task_id: int, runner: Callable[[int], object]) -> None:
        self.renew(task_id)
        future = self._pool.submit(self._wrap, task_id, runner)
        with self._lock:
            self._futures[task_id] = future

    def _wrap(self, task_id: int, runner: Callable[[int], object]) -> None:
        try:
            result = runner(task_id)
            current = self.store.get_task(task_id) or {}
            if current.get('status') not in ('done', 'failed', 'cancelled'):
                if self.expired(task_id):
                    self.finish(task_id, 'failed', error='timeout', result=str(result or ''))
                else:
                    self.finish(task_id, 'done', str(result or ''))
        except Exception as exc:
            self.finish(task_id, 'failed', error=f'{type(exc).__name__}: {exc}')
        finally:
            with self._lock:
                self._cancelled.pop(task_id, None)
                self._deadlines.pop(task_id, None)

    def future(self, task_id: int) -> Future | None:
        with self._lock:
            return self._futures.get(task_id)

    def get(self, task_id: int) -> dict | None:
        return self.store.get_task(task_id)

    def recent(self, limit: int = 20) -> list[dict]:
        return self.store.list_tasks(limit=limit)

    def running(self) -> list[dict]:
        return [
            task for task in self.store.list_tasks(limit=50)
            if task.get('status') in ('running', 'cancelled', 'verifying', 'waiting_for_approval', 'paused')
        ]

    def shutdown(self, wait: bool = False) -> None:
        self.stop_all()
        self._pool.shutdown(wait=wait, cancel_futures=True)
