"""Agent hub: one instance of each specialist, built once by services."""

from __future__ import annotations

from dataclasses import dataclass

from backend.agents.base import Agent
from backend.agents.browser import BrowserAgent
from backend.agents.coding import CodingAgent
from backend.agents.memory_agent import MemoryAgent
from backend.agents.research import ResearchAgent
from backend.agents.system import SystemAgent
from backend.agents.vision import VisionAgent


@dataclass
class Agents:
    system: SystemAgent
    research: ResearchAgent
    coding: CodingAgent
    vision: VisionAgent
    browser: BrowserAgent
    memory: MemoryAgent

    def get(self, name: str) -> Agent | None:
        return {
            'system': self.system,
            'research': self.research,
            'coding': self.coding,
            'vision': self.vision,
            'browser': self.browser,
            'memory': self.memory,
        }.get(str(name or '').strip().lower())

    def names(self) -> list[str]:
        return ['system', 'research', 'coding', 'vision', 'browser', 'memory']

    def describe(self) -> str:
        return '\n'.join(f'- {agent.name}: {agent.label}' for agent in self.get_all())

    def get_all(self) -> list[Agent]:
        return [self.system, self.research, self.coding, self.vision, self.browser, self.memory]


def build_agents(services) -> Agents:
    return Agents(
        system=SystemAgent(services),
        research=ResearchAgent(services),
        coding=CodingAgent(services),
        vision=VisionAgent(services),
        browser=BrowserAgent(services),
        memory=MemoryAgent(services),
    )


__all__ = ['Agents', 'Agent', 'build_agents']
