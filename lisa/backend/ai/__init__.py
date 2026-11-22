"""Multi-provider AI layer."""

from backend.ai.embeddings import LocalHashEmbedder, cosine, decode, encode
from backend.ai.router import AIRouter, TASK_PROFILES
from backend.ai.types import (
    ChatMessage,
    ChatResult,
    PRICING,
    ProviderError,
    Usage,
    estimate_tokens,
    price_for,
    usage_cost,
)

__all__ = [
    'AIRouter',
    'ChatMessage',
    'ChatResult',
    'LocalHashEmbedder',
    'PRICING',
    'ProviderError',
    'TASK_PROFILES',
    'Usage',
    'cosine',
    'decode',
    'encode',
    'estimate_tokens',
    'price_for',
    'usage_cost',
]
