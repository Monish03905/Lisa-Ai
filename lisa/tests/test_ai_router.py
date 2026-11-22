import pytest

import backend.ai.router as router_module
from backend.ai.providers import Provider
from backend.ai.router import AIRouter
from backend.ai.types import ChatMessage, ChatResult, Usage


class FakeProvider(Provider):
    supports_vision = True

    def __init__(self, name, *, fail=False, vision=True, model='fake-model'):
        self.name = name
        self._fail = fail
        self._vision = vision
        self.model = model
        self.calls = 0
        self.supports_vision = vision

    def available(self):
        return True

    def resolve_model(self, preferred):
        return preferred or self.model

    def chat(self, messages, *, system, model, temperature, max_tokens, stream=None):
        self.calls += 1
        if self._fail:
            raise RuntimeError('provider down')
        if stream:
            stream('partial')
        return ChatResult(
            f'ok from {self.name}',
            self.name,
            model,
            Usage(prompt_tokens=3, completion_tokens=2, provider=self.name, model=model),
            streamed=bool(stream),
        )

    def embed(self, texts, model):
        return [[0.1, 0.2, 0.3] for _ in texts], 'fake-embed'


def _configure(monkeypatch, order, primary=None, prefer_local=False):
    monkeypatch.setattr(router_module, 'AI_ORDER', list(order))
    monkeypatch.setattr(router_module, 'AI_PROVIDER', primary or '')
    monkeypatch.setattr(router_module, 'AI_PREFER_LOCAL', prefer_local)


def test_router_falls_back_when_first_provider_fails(monkeypatch):
    primary = FakeProvider('primary', fail=True)
    backup = FakeProvider('backup')
    _configure(monkeypatch, ['primary', 'backup'], primary='primary')
    router = AIRouter(providers={'primary': primary, 'backup': backup})

    result = router.ask('hello')

    assert result.text == 'ok from backup'
    assert primary.calls == 1
    assert backup.calls == 1
    assert any(error.startswith('primary:') for error in router.last_errors)


def test_router_records_usage_and_streams(monkeypatch):
    provider = FakeProvider('primary')
    _configure(monkeypatch, ['primary'], primary='primary')
    recorded = []
    chunks = []
    router = AIRouter(providers={'primary': provider}, usage_recorder=lambda usage, task: recorded.append((usage, task)))

    result = router.ask('hello', stream_cb=chunks.append)

    assert chunks == ['partial']
    assert result.usage.total_tokens == 5
    assert recorded and recorded[0][1] == 'chat'


def test_router_requires_vision_capable_provider(monkeypatch):
    blind = FakeProvider('blind', vision=False)
    seeing = FakeProvider('seeing')
    _configure(monkeypatch, ['blind', 'seeing'])
    router = AIRouter(providers={'blind': blind, 'seeing': seeing})

    result = router.ask([ChatMessage('user', 'describe', images=['screen.png'])])

    assert result.provider == 'seeing'
    assert blind.calls == 0


def test_router_reports_when_no_provider_available(monkeypatch):
    offline = FakeProvider('offline')
    offline.available = lambda: False
    _configure(monkeypatch, ['offline'])
    router = AIRouter(providers={'offline': offline})

    with pytest.raises(RuntimeError, match='No AI provider is available'):
        router.ask('hello')


def test_router_embed_uses_named_provider_then_falls_back_locally(monkeypatch):
    provider = FakeProvider('embedder')
    _configure(monkeypatch, ['embedder'])
    router = AIRouter(providers={'embedder': provider})

    vectors, model = router.embed(['hello'], provider='embedder')
    assert vectors and model == 'fake-embed'

    local_vectors, local_model = router.embed(['hello'], provider='missing')
    assert local_vectors and local_model
