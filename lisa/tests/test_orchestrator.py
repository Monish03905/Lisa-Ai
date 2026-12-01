from backend.core.orchestrator import Orchestrator
from backend.core.tasks import TaskManager
from backend.core.tools import Tool
from backend.memory.store import MemoryStore
from backend.security.policy import SecurityPolicy


class FakePlanner:
    def __init__(self, steps):
        self.steps = steps

    def plan(self, task, tools, *, agent='lisa', instructions='', context=''):
        return list(self.steps)


class FakeAI:
    def ask_text(self, prompt, *, system='', task='chat', temperature=None):
        return 'final answer'


class FakeAudit:
    def log(self, event, **fields):
        pass


def _build(tmp_path, steps, *, permission='fs.read'):
    store = MemoryStore(tmp_path / 'tasks.db')
    tasks = TaskManager(store, workers=1)
    policy = SecurityPolicy.defaults(tmp_path / 'policy.json')
    registry_tools = [
        Tool('echo', 'Echo text', permission, lambda text='': f'echo:{text}', {'text': 'string'}),
    ]
    orchestrator = Orchestrator(
        ai=FakeAI(),
        planner=FakePlanner(steps),
        tasks=tasks,
        policy=policy,
        audit=FakeAudit(),
    )
    return orchestrator, tasks, store, registry_tools


def test_orchestrator_runs_plan_and_emits_events(tmp_path):
    orchestrator, tasks, store, tools = _build(tmp_path, [{'thought': 'echo', 'tool': 'echo', 'args': {'text': 'hi'}}])
    events = []

    result = orchestrator.run('say hi', tools, on_event=events.append)

    assert result == 'final answer'
    assert [event['event'] for event in events] == ['plan', 'step_start', 'step_done', 'verifying', 'done']
    task = tasks.recent()[0]
    assert task['status'] == 'done'
    assert task['result'] == 'final answer'
    store.close()


def test_orchestrator_blocks_when_approval_missing(tmp_path):
    orchestrator, tasks, store, tools = _build(
        tmp_path,
        [{'thought': 'write', 'tool': 'echo', 'args': {'text': 'x'}}],
        permission='fs.write',
    )
    result = orchestrator.run('write something', tools)

    assert 'needs your approval' in result
    task = tasks.recent()[0]
    assert task['status'] == 'blocked'
    store.close()


def test_orchestrator_denies_with_callback(tmp_path):
    orchestrator, tasks, store, tools = _build(
        tmp_path,
        [{'thought': 'write', 'tool': 'echo', 'args': {'text': 'x'}}],
        permission='fs.write',
    )

    result = orchestrator.run('write something', tools, require_approval=lambda tool, args: False)

    assert 'Approval denied' in result
    assert tasks.recent()[0]['status'] == 'blocked'
    store.close()


def test_orchestrator_honours_cancelled_task(tmp_path):
    orchestrator, tasks, store, tools = _build(tmp_path, [{'thought': 'echo', 'tool': 'echo', 'args': {}}])
    record_id = tasks.open('cancelled goal')
    tasks.cancel(record_id)

    result = orchestrator.run('cancelled goal', tools, record_id=record_id)

    assert 'Task cancelled' in result
    assert tasks.get(record_id)['status'] == 'cancelled'
    store.close()


def test_orchestrator_retries_transient_tools(tmp_path):
    store = MemoryStore(tmp_path / 'tasks.db')
    tasks = TaskManager(store, workers=1)
    attempts = {'count': 0}

    def flaky():
        attempts['count'] += 1
        if attempts['count'] == 1:
            raise RuntimeError('temporary')
        return 'recovered'

    tools = [Tool('system_stats', 'Stats', 'fs.read', flaky)]
    orchestrator = Orchestrator(
        ai=FakeAI(),
        planner=FakePlanner([{'thought': 'stats', 'tool': 'system_stats', 'args': {}}]),
        tasks=tasks,
        policy=SecurityPolicy.defaults(tmp_path / 'policy.json'),
        audit=FakeAudit(),
    )

    orchestrator.run('check stats', tools)

    assert attempts['count'] == 2
    assert tasks.recent()[0]['status'] == 'done'
    store.close()
