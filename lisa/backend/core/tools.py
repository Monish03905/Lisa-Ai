"""Tool descriptors and the registry used by the planner and orchestrator."""

from __future__ import annotations

import inspect
import json
from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class Tool:
    id: str
    description: str
    permission: str
    handler: Callable[..., Any]
    args_schema: dict[str, str] = field(default_factory=dict)
    requires_approval: bool | None = None

    def describe(self) -> str:
        arguments = json.dumps(self.args_schema, ensure_ascii=False) if self.args_schema else '{}'
        return f'{self.id}: {self.description} Arguments: {arguments}'

    def call(self, args: dict | None = None) -> Any:
        payload = dict(args or {})
        allowed = set(inspect.signature(self.handler).parameters)
        unknown = set(payload) - allowed
        for key in unknown:
            payload.pop(key, None)
        return self.handler(**payload)


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        if not tool.id or not callable(tool.handler):
            raise ValueError('Invalid tool registration.')
        self._tools[tool.id] = tool

    def register_many(self, tools: list[Tool]) -> None:
        for tool in tools:
            self.register(tool)

    def get(self, tool_id: str) -> Tool | None:
        return self._tools.get(tool_id)

    def all(self) -> list[Tool]:
        return list(self._tools.values())

    def ids(self) -> list[str]:
        return list(self._tools.keys())

    def subset(self, ids: list[str] | None) -> list[Tool]:
        if not ids:
            return self.all()
        return [self._tools[item] for item in ids if item in self._tools]

    def describe(self, ids: list[str] | None = None) -> str:
        return '\n'.join(f'- {tool.describe()}' for tool in self.subset(ids))
