import time

from backend.core.orchestrator import Orchestrator
from backend.core.tasks import TaskManager
from backend.core.tools import Tool
from backend.memory.store import MemoryStore
from backend.security.policy import SecurityPolicy


class Planner:
    def __init__(self, steps):
        self.steps = steps

    def plan(self, task, tools, **_kwargs):
        return list(self.steps)


class AI:
    def ask_text(self, prompt, **_kwargs):
        return 'final answer'


class Audit:
    def log(self, event, **fields):
        pass


def _orchestrator(store, steps):
    tasks = TaskManager(store, workers=1, timeout_seconds=5)
    orchestrator = Orchestrator(
        ai=AI(),
        planner=Planner(steps),
        tasks=tasks,
        policy=SecurityPolicy.defaults(store.path.parent / 'policy.json'),
        audit=Audit(),
    )
    return orchestrator, tasks


def test_expired_task_stops_before_running(tmp_path):
    store = MemoryStore(tmp_path / 'tasks.db')
    calls = []
    tools = [Tool('echo', 'Echo', 'fs.read', lambda text='': calls.append(text) or 'ok', {'text': 'string'})]
    orchestrator, tasks = _orchestrator(store, [{'thought': 'x', 'tool': 'echo', 'args': {'text': 'hi'}}])
    task_id = tasks.open('timeout goal')
    tasks._deadlines[task_id] = time.time() - 1

    result = orchestrator.run('timeout goal', tools, record_id=task_id)

    assert 'time limit' in result
    assert calls == []
    assert tasks.get(task_id)['status'] == 'failed'
    store.close()


def test_resume_skips_completed_steps(tmp_path):
    store = MemoryStore(tmp_path / 'tasks.db')
    calls = []
    tools = [Tool('echo', 'Echo', 'fs.read', lambda text='': calls.append(text) or f'echo:{text}', {'text': 'string'})]
    plan = [
        {'thought': 'one', 'tool': 'echo', 'args': {'text': 'one'}},
        {'thought': 'two', 'tool': 'echo', 'args': {'text': 'two'}},
    ]
    orchestrator, tasks = _orchestrator(store, plan)
    task_id = tasks.open('two-step goal')
    tasks.set_plan(task_id, plan)

    result = orchestrator.run(
        'two-step goal',
        tools,
        record_id=task_id,
        plan=plan,
        start_index=1,
        prior=[{'tool': 'echo', 'args': {'text': 'one'}, 'observation': 'echo:one'}],
    )

    assert calls == ['two']
    assert result == 'final answer'
    assert tasks.get(task_id)['status'] == 'done'
    store.close()


def test_restart_marks_running_tasks_paused(tmp_path):
    store = MemoryStore(tmp_path / 'tasks.db')
    tasks = TaskManager(store, workers=1)
    task_id = tasks.open('interrupted goal')
    assert tasks.get(task_id)['status'] == 'running'

    TaskManager(store, workers=1)

    assert tasks.get(task_id)['status'] == 'paused'
    store.close()


def test_verifying_status_is_emitted(tmp_path):
    store = MemoryStore(tmp_path / 'tasks.db')
    tools = [Tool('echo', 'Echo', 'fs.read', lambda text='': 'ok', {'text': 'string'})]
    orchestrator, _tasks = _orchestrator(store, [{'thought': 'x', 'tool': 'echo', 'args': {}}])
    events = []

    orchestrator.run('verify me', tools, on_event=events.append)

    names = [event['event'] for event in events]
    assert 'verifying' in names
    assert names[-1] == 'done'
    store.close()
