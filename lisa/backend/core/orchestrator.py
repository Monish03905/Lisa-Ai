"""Plan, execute and verify tool steps with approvals, audit and cancellation."""

from __future__ import annotations

import json
from typing import Callable

from backend.security.emergency import EmergencyStopped
from backend.security.secrets import redact
from config import LISA_PROMPT

RETRY_ONCE = {
    'web_search',
    'browser_extract',
    'extract_links',
    'research_topic',
    'system_stats',
    'disk_usage',
    'gpu_status',
    'read_screen',
    'ocr_screen',
    'list_windows',
    'list_files',
    'search_files',
    'recent_files',
    'read_file',
    'weather',
    'news',
}


def _snippet(value, limit: int = 300) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
    text = redact(text)
    return text if len(text) <= limit else text[:limit] + '…'


class Orchestrator:
    def __init__(self, *, ai, planner, tasks, policy, audit, memory=None, emergency=None, authorize=None) -> None:
        self.ai = ai
        self.planner = planner
        self.tasks = tasks
        self.policy = policy
        self.audit = audit
        self.memory = memory
        self.emergency = emergency
        self.authorize = authorize

    # ------------------------------------------------------------------
    # Public entry point
    # ------------------------------------------------------------------
    def run(
        self,
        task: str,
        tools,
        *,
        agent_name: str = 'lisa',
        conversation_id: int | None = None,
        instructions: str = '',
        require_approval: Callable | None = None,
        max_steps: int | None = None,
        plan: list[dict] | None = None,
        record_id: int | None = None,
        on_event: Callable | None = None,
        start_index: int = 0,
        prior: list[dict] | None = None,
    ) -> str:
        goal = str(task or '').strip()
        if not goal:
            return 'What should I do?'

        task_id = record_id or self.tasks.open(goal, conversation_id)
        steps: list[dict] = []
        executed: list[dict] = list(prior or [])

        try:
            if self.emergency is not None:
                self.emergency.check()
            steps = plan or self.planner.plan(
                goal,
                tools,
                agent=agent_name,
                instructions=instructions,
                context=self._context(goal, conversation_id),
            )
            limit = max(1, min(int(max_steps or self.policy.max_steps or 8), 12))
            steps = steps[:limit]
            step_rows = self.tasks.steps(task_id) if start_index else self.tasks.set_plan(task_id, steps)
            self._emit(on_event, {'event': 'plan', 'task_id': task_id, 'agent': agent_name, 'steps': steps})
            self.audit.log('task.plan', task_id=task_id, agent=agent_name, goal=goal, steps=steps,
                           resumed=bool(start_index))

            if not steps:
                self.tasks.finish(task_id, 'failed', error='planner returned no steps')
                return "I couldn't work out a safe plan for that. Could you rephrase it?"

            lookup = {tool.id: tool for tool in tools}
            outcome = 'done'

            for index, step in enumerate(steps):
                if index < start_index:
                    continue
                if self._cancelled(task_id):
                    outcome = 'cancelled'
                    break
                if self.tasks.expired(task_id):
                    final = self.tasks.describe_timeout(task_id)
                    self.tasks.finish(task_id, 'failed', result=final, error='timeout')
                    self._emit(on_event, {'event': 'done', 'task_id': task_id, 'text': final, 'failed': True})
                    return final
                if self.emergency is not None:
                    self.emergency.check()

                tool = lookup.get(step['tool'])
                row = step_rows[index] if index < len(step_rows) else None
                if tool is None:
                    executed.append({'tool': step['tool'], 'args': step.get('args', {}), 'observation': 'Unknown tool.'})
                    if row:
                        self.tasks.finish_step(row['id'], error='unknown tool', status='failed')
                    continue

                gateway_review = False
                if self.authorize is not None:
                    try:
                        allowed, reason = self.authorize(tool.permission, tool.id)
                    except Exception as exc:
                        allowed, reason = False, f'authorization gateway error: {type(exc).__name__}'
                    if not allowed and reason != 'needs_confirmation':
                        observation = f'Blocked before running {tool.id}: {reason} ({tool.permission}).'
                        executed.append({'tool': tool.id, 'args': step.get('args', {}), 'observation': observation})
                        if row:
                            self.tasks.finish_step(row['id'], output=observation, status='blocked')
                        self._emit(on_event, {'event': 'blocked', 'task_id': task_id, 'tool': tool.id, 'reason': observation})
                        self.tasks.finish(task_id, 'blocked', error=reason)
                        return observation
                    gateway_review = reason == 'needs_confirmation'
                if self.policy.denied(tool.permission):
                    observation = f'Blocked by security policy: {tool.permission} is set to deny.'
                    executed.append({'tool': tool.id, 'args': step.get('args', {}), 'observation': observation})
                    if row:
                        self.tasks.finish_step(row['id'], output=observation, status='blocked')
                    self._emit(on_event, {'event': 'blocked', 'task_id': task_id, 'tool': tool.id, 'reason': observation})
                    outcome = 'blocked'
                    break

                if self.policy.needs_approval(tool.permission) or gateway_review:
                    approved, observation = self._ask_approval(tool, step.get('args', {}), require_approval, task_id)
                    if not approved:
                        executed.append({'tool': tool.id, 'args': step.get('args', {}), 'observation': observation})
                        if row:
                            self.tasks.finish_step(row['id'], output=observation, status='blocked')
                        final = self._approval_reply(goal, executed, observation)
                        self.tasks.finish(task_id, 'blocked', result=final, error='approval required')
                        return final

                if row:
                    self.tasks.begin_step(task_id, row['id'], index)
                self._emit(
                    on_event,
                    {'event': 'step_start', 'task_id': task_id, 'index': index, 'tool': tool.id, 'args': step.get('args', {})},
                )
                self.audit.log(
                    'tool.start',
                    task_id=task_id,
                    agent=agent_name,
                    tool=tool.id,
                    permission=tool.permission,
                    args=step.get('args', {}),
                )

                observation, error = self._execute(tool, step.get('args', {}))
                observation = redact(observation)
                if row:
                    self.tasks.finish_step(row['id'], output=observation, error=error, status='failed' if error else 'done')
                self.audit.log(
                    'tool.finish',
                    task_id=task_id,
                    tool=tool.id,
                    error=error,
                    observation=observation[:2000],
                )
                executed.append({'tool': tool.id, 'args': step.get('args', {}), 'observation': observation, 'error': error})
                self._emit(
                    on_event,
                    {
                        'event': 'step_done',
                        'task_id': task_id,
                        'index': index,
                        'tool': tool.id,
                        'observation': observation,
                        'error': error,
                    },
                )
                if error:
                    break

            if self._cancelled(task_id):
                outcome = 'cancelled'

            if outcome == 'cancelled':
                final = 'Task cancelled. Completed steps are recorded in task history.'
                self.tasks.finish(task_id, 'cancelled', result=final)
                return final

            answer_step = next((item for item in reversed(executed) if item['tool'] == 'answer' and not item.get('error')), None)
            if answer_step and executed[-1] is answer_step:
                final = answer_step['observation']
            else:
                final = self._synthesize(goal, agent_name, instructions, executed, len(steps))
            failed = bool(executed and executed[-1].get('error'))
            if not failed:
                self.tasks.mark_verifying(task_id)
                self._emit(on_event, {'event': 'verifying', 'task_id': task_id})
                self.audit.log('task.verify', task_id=task_id, steps=len(executed))
            self.tasks.finish(task_id, 'failed' if failed else 'done', result=final)
            self._emit(on_event, {'event': 'done', 'task_id': task_id, 'text': final, 'failed': failed})
            return final

        except EmergencyStopped:
            self.tasks.finish(task_id, 'cancelled', error='emergency stop')
            return 'Emergency stop engaged. Nothing else will run until you resume.'
        except Exception as exc:
            self.tasks.finish(task_id, 'failed', error=f'{type(exc).__name__}: {exc}')
            return f'The task failed safely: {type(exc).__name__}: {exc}'

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _cancelled(self, task_id: int) -> bool:
        return self.tasks.is_cancelled(task_id)

    @staticmethod
    def _emit(callback, event: dict) -> None:
        if callback is None:
            return
        try:
            callback(event)
        except Exception:
            pass

    def _execute(self, tool, args: dict) -> tuple[str, str]:
        attempts = 2 if tool.id in RETRY_ONCE else 1
        last = ''
        for attempt in range(attempts):
            try:
                result = tool.call(args)
                text = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False, default=str)
                return text or '(no output)', ''
            except Exception as exc:
                last = f'{type(exc).__name__}: {exc}'
                if attempt + 1 >= attempts:
                    break
        return last, last

    def _ask_approval(self, tool, args: dict, callback, task_id: int) -> tuple[bool, str]:
        detail = self.describe_call(tool, args)
        if callback is None:
            self.audit.log('approval.missing', task_id=task_id, tool=tool.id, permission=tool.permission)
            return False, (
                f'Approval required for {tool.permission} before running {tool.id} in this context. '
                'Ask me from the chat window so you can confirm.'
            )
        try:
            approved = bool(callback(tool, dict(args or {})))
        except Exception:
            approved = False
        self.audit.log('approval.decision', task_id=task_id, tool=tool.id, approved=approved)
        if approved:
            return True, ''
        return False, f'Approval denied for {tool.id}. Nothing was run.\n{detail}'

    def describe_call(self, tool, args: dict) -> str:
        lines = [f'Action: {tool.description}']
        for key, value in (args or {}).items():
            lines.append(f'- {key}: {_snippet(value)}')
        lines.append(f'Permission: {tool.permission}')
        return '\n'.join(lines)

    def _approval_reply(self, goal: str, executed: list[dict], observation: str) -> str:
        done = '\n'.join(f"- {item['tool']}" for item in executed[:-1]) or '(none completed)'
        return (
            f'I paused **{goal}** because the next step needs your approval.\n\n'
            f'{observation}\n\nCompleted so far:\n{done}\n\n'
            'Reply "approve" and I will retry, or change your security policy in Settings.'
        )

    def _context(self, goal: str, conversation_id: int | None) -> str:
        if self.memory is None:
            return ''
        try:
            context = self.memory.context(goal, conversation_id)
        except Exception:
            return ''
        blocks: list[str] = []
        memories = context.get('memories') or []
        if memories:
            blocks.append('Memories:\n' + '\n'.join(f'- [{item["kind"]}] {item["content"][:300]}' for item in memories[:5]))
        prefs = context.get('preferences') or {}
        if prefs:
            blocks.append('Preferences: ' + '; '.join(f'{key}={value}' for key, value in list(prefs.items())[:10]))
        summary = context.get('summary') or ''
        if summary:
            blocks.append('Conversation summary:\n' + summary[:1200])
        return '\n\n'.join(blocks)

    def _synthesize(self, goal: str, agent_name: str, instructions: str, executed: list[dict], planned: int) -> str:
        history = []
        for index, item in enumerate(executed, start=1):
            history.append(
                f"Step {index} [{item['tool']}] args={_snippet(item.get('args', {}), 200)}\n"
                f"Result: {item['observation'][:3000]}"
                + (f"\nError: {item['error']}" if item.get('error') else '')
            )
        transcript = '\n\n'.join(history) or '(nothing ran)'
        prompt = (
            f'User goal: {goal}\nAgent role: {agent_name}\nAgent rules: {instructions or "(none)"}\n'
            f'Steps planned: {planned}; steps run: {len(executed)}.\n\n'
            f'Actual tool results:\n{transcript}\n\n'
            'Write the final answer for the user. Summarise what actually happened, include key '
            'results, and clearly state anything that failed, was blocked or still needs approval. '
            'Never claim an action that is not listed above. Be concise.'
        )
        try:
            return self.ai.ask_text(prompt, system=LISA_PROMPT, task='summary', temperature=0.2)
        except Exception:
            if not executed:
                return 'I could not run that safely. No tool was executed.'
            tail = executed[-1]['observation']
            return f'{tail}\n\n(Summary model unavailable; showing the last verified tool result.)'
