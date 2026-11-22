"""Memory agent: recall, save, edit and forget durable knowledge."""

from __future__ import annotations

from backend.agents.base import Agent


class MemoryAgent(Agent):
    name = 'memory'
    label = 'Memory agent'
    tool_ids = ['remember', 'recall', 'forget', 'list_memories', 'set_preference', 'list_preferences']

    def instructions(self) -> str:
        return (
            'Manage long-term memory. Save only durable, useful facts. Delete only when the user '
            'explicitly asks, and confirm what was removed.'
        )
