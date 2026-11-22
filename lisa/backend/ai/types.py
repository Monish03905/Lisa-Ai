"""Shared AI value objects and cost estimation."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ChatMessage:
    role: str
    content: str
    images: list[str] = field(default_factory=list)

    def as_text(self) -> str:
        return f'{self.role}: {self.content}'


@dataclass
class Usage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_usd: float = 0.0
    provider: str = ''
    model: str = ''

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens

    def add(self, other: 'Usage') -> None:
        self.prompt_tokens += other.prompt_tokens
        self.completion_tokens += other.completion_tokens
        self.cost_usd += other.cost_usd


@dataclass
class ChatResult:
    text: str
    provider: str
    model: str
    usage: Usage
    latency_ms: int = 0
    streamed: bool = False


class ProviderError(RuntimeError):
    def __init__(self, provider: str, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.provider = provider
        self.retryable = retryable


# Approximate USD per 1M tokens (input, output). Local models are free.
PRICING: dict[str, tuple[float, float]] = {
    'gpt-4o-mini': (0.15, 0.60),
    'gpt-4o': (2.50, 10.00),
    'claude-sonnet-4': (3.00, 15.00),
    'claude-3-5-sonnet': (3.00, 15.00),
    'claude-3-5-haiku': (0.80, 4.00),
    'gemini-2.5-flash': (0.075, 0.30),
    'gemini-2.0-flash': (0.10, 0.40),
    'gemini-3.6-flash': (0.075, 0.30),
    'gemini-2.5-pro': (1.25, 10.00),
    'text-embedding-3-small': (0.02, 0.0),
    'text-embedding-004': (0.0, 0.0),
}


def price_for(model: str) -> tuple[float, float]:
    lowered = (model or '').lower()
    for prefix, price in PRICING.items():
        if lowered.startswith(prefix) or prefix in lowered:
            return price
    return (0.0, 0.0)


def estimate_tokens(text: str) -> int:
    return max(1, (len(text or '') + 3) // 4)


def usage_cost(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    input_price, output_price = price_for(model)
    return (prompt_tokens * input_price + completion_tokens * output_price) / 1_000_000
