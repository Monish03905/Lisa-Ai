"""Agent base class. Agents are tool scopes plus a planning persona."""

from __future__ import annotations


class Agent:
    name = 'agent'
    label = 'Lisa agent'
    tool_ids: list[str] = []

    def __init__(self, services) -> None:
        self.services = services

    def instructions(self) -> str:
        return ''

    def tools(self):
        return self.services.tools.subset(self.tool_ids)

    def run(
        self,
        task: str,
        conversation_id: str | None = None,
        require_approval=None,
        max_steps: int | None = None,
        record_id: int | None = None,
    ) -> str:
        return self.services.orchestrator.run(
            task=str(task),
            tools=self.tools(),
            agent_name=self.name,
            conversation_id=conversation_id,
            instructions=self.instructions(),
            require_approval=require_approval,
            max_steps=max_steps,
            record_id=record_id,
            on_event=self.services.emit_task_event,
        )
