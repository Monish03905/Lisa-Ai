"""Specialist agents: planning, debugging, testing, security, docs, Windows.

Each is a scoped tool set plus a persona; the supervisor picks one per task.
"""

from __future__ import annotations

import json

from backend.agents.base import Agent


class PlannerAgent(Agent):
    name = 'planner'
    label = 'Planner — breaks work into safe, ordered steps'
    tool_ids = ['answer', 'read_file', 'list_files', 'search_files', 'code_search', 'recall', 'list_preferences']

    def instructions(self) -> str:
        return (
            'You are the planning agent. Inspect the project read-only, then produce a concrete '
            'ordered plan with the tools and permissions each step needs. Do not modify anything; '
            'do not mark anything done that has not run.'
        )


class DebuggerAgent(Agent):
    name = 'debugger'
    label = 'Debugger — reproduces failures and proposes minimal fixes'
    tool_ids = ['read_file', 'search_files', 'code_search', 'list_files', 'run_shell', 'git', 'answer']

    def instructions(self) -> str:
        return (
            'You are the debugging agent. Reproduce the failure from logs or commands, identify '
            'the root cause, and keep fixes minimal. Read code before editing. Never claim a test '
            'or command passed unless the tool output shows it.'
        )


class TesterAgent(Agent):
    name = 'tester'
    label = 'Tester — runs the test suite and reports verified results'
    tool_ids = ['run_shell', 'read_file', 'list_files', 'search_files', 'answer']

    def instructions(self) -> str:
        return (
            'You are the testing agent. Run the project test command (for example '
            '".venv\\Scripts\\python.exe -m pytest tests -q" in project folders), quote the real '
            'output, and report failures with file and test names. Never invent results.'
        )


class SecurityReviewerAgent(Agent):
    name = 'security_reviewer'
    label = 'Security reviewer — checks secrets, permissions and risky patterns'
    tool_ids = ['read_file', 'search_files', 'code_search', 'list_files', 'answer']

    def instructions(self) -> str:
        return (
            'You are the security review agent. Look for committed secrets, unsafe shell use, '
            'path escapes, over-broad permissions and unauthenticated entry points. Report '
            'findings with file paths and concrete fixes; do not weaken authentication.'
        )


class DocumentationAgent(Agent):
    name = 'documentation'
    label = 'Documentation writer — updates docs from verified behavior'
    tool_ids = ['read_file', 'write_file', 'summarize_file', 'list_files', 'search_files', 'answer']

    def instructions(self) -> str:
        return (
            'You are the documentation agent. Base every statement on code or verified behavior, '
            'keep existing structure, and write repo-relative paths. Do not document features '
            'that are not implemented.'
        )


class WindowsAgent(Agent):
    name = 'windows'
    label = 'Windows operator — windows, keyboard, screen and system state'
    tool_ids = [
        'open_application', 'close_application', 'list_windows', 'window_control',
        'mouse_click', 'keyboard_type', 'press_key', 'hotkey', 'scroll',
        'screenshot', 'read_screen', 'ocr_screen', 'clipboard_get', 'clipboard_set',
        'system_stats', 'open_path',
    ]

    def instructions(self) -> str:
        return (
            'You operate the Windows desktop for the user. Prefer keyboard input over blind '
            'clicks, inspect the screen before and after acting, and stop if a step needs '
            'approval. Never perform destructive or irreversible actions without approval.'
        )


class SupervisorAgent(Agent):
    name = 'supervisor'
    label = 'Supervisor — delegates tasks to the best specialist agent'
    tool_ids: list[str] = []

    _SPECIALISTS = (
        'planner', 'coding', 'debugger', 'tester', 'security_reviewer',
        'documentation', 'research', 'vision', 'browser', 'windows', 'system', 'memory',
    )

    def choose(self, task: str) -> str:
        try:
            reply = self.services.ai.ask_text(
                'Pick the single best agent for the task. Agents: ' + ', '.join(self._SPECIALISTS) +
                '. Reply with JSON only: {"agent": "<name>", "why": "<short>"}.',
                system='You route work to specialist agents. Answer with JSON only.',
                task='chat',
                temperature=0.1,
                max_tokens=80,
            )
            start = reply.find('{')
            end = reply.rfind('}')
            if start != -1 and end > start:
                choice = str(json.loads(reply[start:end + 1]).get('agent', '')).strip().lower()
                if choice in self._SPECIALISTS:
                    return choice
        except Exception:
            pass
        lowered = str(task or '').lower()
        if any(word in lowered for word in ('test', 'pytest', 'failing test')):
            return 'tester'
        if any(word in lowered for word in ('bug', 'error', 'traceback', 'exception', 'fix')):
            return 'debugger'
        if any(word in lowered for word in ('security', 'secret', 'permission', 'vulnerab')):
            return 'security_reviewer'
        if any(word in lowered for word in ('document', 'readme', 'docs')):
            return 'documentation'
        if any(word in lowered for word in ('window', 'screenshot', 'click', 'keyboard')):
            return 'windows'
        if any(word in lowered for word in ('code', 'project', 'refactor')):
            return 'coding'
        return 'coding'

    def run(
        self,
        task: str,
        conversation_id: str | None = None,
        require_approval=None,
        max_steps: int | None = None,
        record_id: int | None = None,
    ) -> str:
        choice = self.choose(task)
        agent = self.services.agents.get(choice)
        if agent is None or agent is self:
            agent = self.services.agents.coding
        result = agent.run(
            task,
            conversation_id=conversation_id,
            require_approval=require_approval,
            max_steps=max_steps,
            record_id=record_id,
        )
        self.services.audit.log('supervisor.delegate', agent=choice, task=str(task)[:200])
        return f'[Delegated to {choice}]\n\n{result}'
