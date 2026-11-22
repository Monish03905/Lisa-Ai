"""Public entry point for building Lisa's tool registry."""

from __future__ import annotations

from backend.core import builtin_tools
from backend.core.tools import ToolRegistry


def register_tools(ctx, registry: ToolRegistry | None = None) -> ToolRegistry:
    target = registry or ToolRegistry()
    builtin_tools.build_builtin_tools(ctx, target)
    return target


__all__ = ['register_tools']
