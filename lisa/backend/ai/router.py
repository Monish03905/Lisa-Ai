"""Task-aware multi-provider router with fallback, retries and usage accounting."""

from __future__ import annotations

import time

from config import (
    AI_MAX_OUTPUT_TOKENS,
    AI_MAX_RETRIES,
    AI_ORDER,
    AI_PREFER_LOCAL,
    AI_PROVIDER,
    AI_STREAMING,
    LISA_PROMPT,
)
from backend.ai.embeddings import LocalHashEmbedder
from backend.ai.providers import Provider, build_providers
from backend.ai.types import ChatMessage, ChatResult, ProviderError
from backend.security.rate_limit import RateLimiter

TASK_PROFILES: dict[str, dict] = {
    'chat': {'temperature': 0.6, 'max_tokens': AI_MAX_OUTPUT_TOKENS},
    'plan': {'temperature': 0.2, 'max_tokens': max(1200, AI_MAX_OUTPUT_TOKENS)},
    'coding': {'temperature': 0.2, 'max_tokens': max(1500, AI_MAX_OUTPUT_TOKENS)},
    'summary': {'temperature': 0.2, 'max_tokens': 500},
    'vision': {'temperature': 0.3, 'max_tokens': 800},
    'research': {'temperature': 0.3, 'max_tokens': 1000},
}

_LOCAL_PROVIDERS = {'ollama', 'lmstudio'}


class AIRouter:
    def __init__(self, *, usage_recorder=None, emergency=None, providers: dict[str, Provider] | None = None) -> None:
        self.providers = providers or build_providers()
        self.usage_recorder = usage_recorder
        self.emergency = emergency
        self.limiter = RateLimiter(default_per_minute=120)
        self._availability: dict[str, tuple[bool, float]] = {}
        self.last_errors: list[str] = []

    # ------------------------------------------------------------------
    # Discovery
    # ------------------------------------------------------------------
    def _available(self, name: str) -> bool:
        cached = self._availability.get(name)
        now = time.monotonic()
        if cached and now - cached[1] < 30:
            return cached[0]
        provider = self.providers.get(name)
        if provider is None:
            return False
        try:
            available = bool(provider.available())
        except Exception:
            available = False
        self._availability[name] = (available, now)
        return available

    def status(self) -> list[dict]:
        rows = []
        for name, provider in self.providers.items():
            rows.append(
                {
                    'id': name,
                    'available': self._available(name),
                    'model': provider.resolve_model(''),
                    'local': name in _LOCAL_PROVIDERS,
                }
            )
        return rows

    def configured(self) -> list[str]:
        return [row['id'] for row in self.status() if row['available']]

    def _order(self, task: str, *, prefer_local: bool, vision: bool, model_provider: str | None) -> list[str]:
        names = [AI_PROVIDER] if AI_PROVIDER else []
        names.extend(name for name in AI_ORDER if name not in names)
        names.extend(name for name in self.providers if name not in names)

        def key(name: str) -> int:
            return 0 if name == model_provider else 1

        names = sorted(dict.fromkeys(names), key=key)
        if prefer_local or task in ('private', 'local'):
            names = [name for name in names if name in _LOCAL_PROVIDERS] + [name for name in names if name not in _LOCAL_PROVIDERS]
        result: list[str] = []
        for name in names:
            provider = self.providers.get(name)
            if provider is None:
                continue
            if vision and not provider.supports_vision:
                continue
            if not self._available(name):
                continue
            result.append(name)
        return result

    # ------------------------------------------------------------------
    # Chat
    # ------------------------------------------------------------------
    def ask(
        self,
        messages: str | list[ChatMessage],
        *,
        system: str = '',
        task: str = 'chat',
        stream_cb=None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        model: str = '',
        provider: str | None = None,
        prefer_local: bool | None = None,
    ) -> ChatResult:
        if self.emergency is not None:
            self.emergency.check()
        normalized = [ChatMessage('user', messages)] if isinstance(messages, str) else list(messages)
        vision = any(message.images for message in normalized)
        profile = TASK_PROFILES.get(task, TASK_PROFILES['chat'])
        order = self._order(
            task,
            prefer_local=AI_PREFER_LOCAL if prefer_local is None else prefer_local,
            vision=vision,
            model_provider=provider,
        )
        if not order:
            raise RuntimeError(
                'No AI provider is available. Configure a cloud key in lisa/.env '
                'or start Ollama / LM Studio locally.'
            )
        self.last_errors = []
        for name in order:
            provider_obj = self.providers[name]
            resolved_model = provider_obj.resolve_model(model)
            for attempt in range(AI_MAX_RETRIES + 1):
                if not self.limiter.allow(f'ai:{name}', cost=1):
                    self.last_errors.append(f'{name}: rate limited locally')
                    break
                started = time.monotonic()
                try:
                    callback = stream_cb if AI_STREAMING else None
                    result = provider_obj.chat(
                        normalized,
                        system=system,
                        model=resolved_model,
                        temperature=profile['temperature'] if temperature is None else temperature,
                        max_tokens=profile['max_tokens'] if max_tokens is None else max_tokens,
                        stream=callback,
                    )
                    result.latency_ms = int((time.monotonic() - started) * 1000)
                    if self.usage_recorder is not None:
                        try:
                            self.usage_recorder(result.usage, task)
                        except Exception:
                            pass
                    return result
                except ProviderError as exc:
                    self.last_errors.append(f'{name}: {exc}')
                    if not exc.retryable or attempt >= AI_MAX_RETRIES:
                        break
                    time.sleep(min(2 ** attempt, 4))
                except Exception as exc:
                    self.last_errors.append(f'{name}: {type(exc).__name__}: {exc}')
                    break
        raise RuntimeError('All configured AI providers failed. ' + ' | '.join(self.last_errors[-4:]))

    def ask_text(
        self,
        prompt: str,
        *,
        system: str = LISA_PROMPT,
        task: str = 'chat',
        stream_cb=None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        model: str = '',
        provider: str | None = None,
    ) -> str:
        return self.ask(
            prompt,
            system=system,
            task=task,
            stream_cb=stream_cb,
            temperature=temperature,
            max_tokens=max_tokens,
            model=model,
            provider=provider,
        ).text

    # ------------------------------------------------------------------
    # Embeddings
    # ------------------------------------------------------------------
    def embed(self, texts: list[str], *, provider: str | None = None) -> tuple[list[list[float]], str]:
        if not texts:
            return [], 'none'
        local = LocalHashEmbedder()
        candidates: list[str]
        if provider:
            candidates = [provider]
        else:
            candidates = [name for name in ('gemini', 'openai') if self._available(name)]
        for name in candidates:
            adapter = self.providers.get(name)
            if adapter is None or not self._available(name):
                continue
            try:
                return adapter.embed(texts, '')
            except Exception:
                continue
        return local.embed(texts), local.name

    # ------------------------------------------------------------------
    # Introspection
    # ------------------------------------------------------------------
    def models(self) -> list[dict]:
        return [
            {'provider': row['id'], 'model': row['model'], 'available': row['available'], 'local': row['local']}
            for row in self.status()
        ]
