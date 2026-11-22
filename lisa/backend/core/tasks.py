"""Background task execution with persistence, cancellation and results."""

from __future__ import annotations

import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Callable


class TaskManager:
    def __init__(self, store, workers: int = 3) -> None:
        self.store = store
        self._pool = ThreadPoolExecutor(max_workers=max(1, int(workers)), thread_name_prefix='lisa-task')
        self._cancelled: dict[int, threading.Event] = {}
        self._futures: dict[int, Future] = {}
        self._lock = threading.Lock()

    def open(self, goal: str, conversation_id: int | None = None) -> int:
        task_id = self.store.create_task(str(goal), [], conversation_id)
        with self._lock:
            self._cancelled[task_id] = threading.Event()
        return task_id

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

    def _wrap(self, task_id: int, runner: Callable[[int], object]) -> None:
        try:
            result = runner(task_id)
            current = self.store.get_task(task_id) or {}
            if current.get('status') not in ('done', 'failed', 'cancelled'):
                self.finish(task_id, 'done', str(result or ''))
        except Exception as exc:
            self.finish(task_id, 'failed', error=f'{type(exc).__name__}: {exc}')
        finally:
            with self._lock:
                self._cancelled.pop(task_id, None)

    def future(self, task_id: int) -> Future | None:
        with self._lock:
            return self._futures.get(task_id)

    def get(self, task_id: int) -> dict | None:
        return self.store.get_task(task_id)

    def recent(self, limit: int = 20) -> list[dict]:
        return self.store.list_tasks(limit=limit)

    def running(self) -> list[dict]:
        return [task for task in self.store.list_tasks(limit=50) if task.get('status') in ('running', 'cancelled')]

    def shutdown(self, wait: bool = False) -> None:
        self.stop_all()
        self._pool.shutdown(wait=wait, cancel_futures=True)
