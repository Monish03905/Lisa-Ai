from backend.security.gateway import AuthorizationGateway
from backend.security.policy import SecurityPolicy


class FakeOwner:
    def __init__(self, active: bool = False) -> None:
        self.active = active

    def session_valid(self) -> bool:
        return self.active


def _policy(**levels) -> SecurityPolicy:
    return SecurityPolicy({'permissions': dict(levels)})


def test_low_risk_read_needs_no_owner():
    decision = AuthorizationGateway(_policy()).check('fs.read')
    assert decision.allowed and decision.risk == 'low'
    assert decision.needs_owner is False


def test_high_risk_requires_owner_session():
    policy = _policy()
    gateway = AuthorizationGateway(policy, FakeOwner(False))
    decision = gateway.check('fs.delete')
    assert decision.risk == 'high'
    assert decision.allowed is False
    assert decision.needs_owner is True
    allowed, reason = gateway.authorize('fs.delete')
    assert allowed is False
    assert reason == 'owner authentication required for high-risk action'


def test_high_risk_with_owner_still_needs_approval():
    policy = _policy(**{'fs.delete': 'allow'})
    gateway = AuthorizationGateway(policy, FakeOwner(True))
    decision = gateway.check('fs.delete')
    assert decision.allowed is True
    assert decision.needs_approval is True
    assert gateway.authorize('fs.delete')[1] == 'needs_confirmation'
    assert gateway.authorize('fs.delete', confirmed=True) == (True, 'ok')


def test_denied_permission_blocks_even_low_risk():
    gateway = AuthorizationGateway(_policy(**{'fs.read': 'deny'}))
    allowed, reason = gateway.authorize('fs.read')
    assert allowed is False and reason == 'blocked by security policy'


def test_medium_risk_follows_policy():
    allow = AuthorizationGateway(_policy(**{'fs.write': 'allow'}))
    assert allow.check('fs.write').needs_approval is False
    ask = AuthorizationGateway(_policy())
    assert ask.check('fs.write').needs_approval is True


class _Planner:
    def __init__(self, steps):
        self.steps = steps

    def plan(self, task, tools, **_kwargs):
        return list(self.steps)


class _AI:
    def ask_text(self, prompt, **_kwargs):
        return 'final answer'


class _Audit:
    def log(self, event, **fields):
        pass


def _orchestrator(tmp_path, steps, policy, authorize):
    from backend.core.orchestrator import Orchestrator
    from backend.core.tasks import TaskManager
    from backend.memory.store import MemoryStore

    store = MemoryStore(tmp_path / 'tasks.db')
    tasks = TaskManager(store, workers=1)
    orchestrator = Orchestrator(
        ai=_AI(),
        planner=_Planner(steps),
        tasks=tasks,
        policy=policy,
        audit=_Audit(),
        authorize=authorize,
    )
    return orchestrator, tasks, store


def test_orchestrator_blocks_high_risk_without_owner(tmp_path):
    from backend.core.tools import Tool

    tools = [Tool('wipe', 'Delete things', 'fs.delete', lambda: 'wiped', {})]
    orchestrator, tasks, store = _orchestrator(
        tmp_path,
        [{'thought': 'delete', 'tool': 'wipe', 'args': {}}],
        _policy(),
        lambda permission, tool_id='': (False, 'owner authentication required for high-risk action'),
    )

    result = orchestrator.run('delete everything', tools)

    assert 'owner authentication required' in result
    assert tasks.recent()[0]['status'] == 'blocked'
    store.close()


def test_orchestrator_honours_gateway_review_when_policy_allows(tmp_path):
    from backend.core.tools import Tool

    tools = [Tool('cleanup', 'Delete old files', 'fs.delete', lambda: 'wiped', {})]
    orchestrator, tasks, store = _orchestrator(
        tmp_path,
        [{'thought': 'delete', 'tool': 'cleanup', 'args': {}}],
        _policy(**{'fs.delete': 'allow'}),
        lambda permission, tool_id='': (False, 'needs_confirmation'),
    )

    result = orchestrator.run('clean temp files', tools, require_approval=lambda tool, args: False)

    assert 'Approval denied' in result
    assert tasks.recent()[0]['status'] == 'blocked'
    store.close()
