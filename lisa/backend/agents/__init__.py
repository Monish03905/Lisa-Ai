"""Agent hub: one instance of each specialist, built once by services."""

from __future__ import annotations

from dataclasses import dataclass

from backend.agents.base import Agent
from backend.agents.browser import BrowserAgent
from backend.agents.coding import CodingAgent
from backend.agents.memory_agent import MemoryAgent
from backend.agents.research import ResearchAgent
from backend.agents.specialists import (
    DebuggerAgent,
    DocumentationAgent,
    PlannerAgent,
    SecurityReviewerAgent,
    SupervisorAgent,
    TesterAgent,
    WindowsAgent,
)
from backend.agents.system import SystemAgent
from backend.agents.vision import VisionAgent

SPECIALIST_NAMES = (
    'system', 'research', 'coding', 'vision', 'browser', 'memory',
    'planner', 'debugger', 'tester', 'security_reviewer', 'documentation',
    'windows', 'supervisor',
)


@dataclass
class Agents:
    system: SystemAgent
    research: ResearchAgent
    coding: CodingAgent
    vision: VisionAgent
    browser: BrowserAgent
    memory: MemoryAgent
    planner: PlannerAgent
    debugger: DebuggerAgent
    tester: TesterAgent
    security_reviewer: SecurityReviewerAgent
    documentation: DocumentationAgent
    windows: WindowsAgent
    supervisor: SupervisorAgent

    def get(self, name: str) -> Agent | None:
        return {
            agent.name: agent
            for agent in self.get_all()
        }.get(str(name or '').strip().lower())

    def names(self) -> list[str]:
        return list(SPECIALIST_NAMES)

    def describe(self) -> str:
        return '\n'.join(f'- {agent.name}: {agent.label}' for agent in self.get_all())

    def get_all(self) -> list[Agent]:
        return [
            self.system, self.research, self.coding, self.vision, self.browser, self.memory,
            self.planner, self.debugger, self.tester, self.security_reviewer,
            self.documentation, self.windows, self.supervisor,
        ]


def build_agents(services) -> Agents:
    return Agents(
        system=SystemAgent(services),
        research=ResearchAgent(services),
        coding=CodingAgent(services),
        vision=VisionAgent(services),
        browser=BrowserAgent(services),
        memory=MemoryAgent(services),
        planner=PlannerAgent(services),
        debugger=DebuggerAgent(services),
        tester=TesterAgent(services),
        security_reviewer=SecurityReviewerAgent(services),
        documentation=DocumentationAgent(services),
        windows=WindowsAgent(services),
        supervisor=SupervisorAgent(services),
    )


__all__ = ['Agents', 'Agent', 'SPECIALIST_NAMES', 'build_agents']
