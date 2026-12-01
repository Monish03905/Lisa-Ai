"""AssistantContext: one object that owns every Lisa subsystem."""

from __future__ import annotations

import threading
from datetime import datetime
from typing import Callable

from backend.agents import Agents, build_agents
from backend.ai import AIRouter, ChatMessage
from backend.automation.files import SafeFiles
from backend.core.orchestrator import Orchestrator
from backend.core.planner import Planner
from backend.core.scheduler import Scheduler
from backend.core.tasks import TaskManager
from backend.core.tools import Tool, ToolRegistry
from backend.devices import DeviceHub
from backend.factory import SelfImprovement, SoftwareFactory
from backend.memory import MemoryEngine, MemoryStore
from backend.plugins import PluginManager
from backend.security import (
    EMERGENCY,
    AuditLog,
    AuthorizationGateway,
    OwnerIdentityService,
    SecurityPolicy,
)
from config import (
    DAILY_BRIEFING_ENABLED,
    DAILY_BRIEFING_TIME,
    DATA_DIR,
    DEVICE_HUB_ENABLED,
    DEVICE_HUB_HOST,
    DEVICE_HUB_PORT,
    DEVICE_STATE_PATH,
    FACTORY_DIR,
    FACTORY_TIMEOUT_SEC,
    LISA_VERSION,
    LOG_DIR,
    MEMORY_DB_PATH,
    OWNER_LOCK_MINUTES,
    OWNER_MAX_FAILURES,
    OWNER_PROFILE_PATH,
    OWNER_REPLAY_WINDOW_SEC,
    OWNER_SESSION_MINUTES,
    OWNER_STATE_PATH,
    OWNER_THRESHOLD,
    PLUGINS_DIR,
    POLICY_PATH,
    SCHEDULER_ENABLED,
    SCHEDULER_INTERVAL_SEC,
    USER_PLUGINS_DIR,
)


class AssistantContext:
    def __init__(self) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        LOG_DIR.mkdir(parents=True, exist_ok=True)

        self.emergency = EMERGENCY
        self.audit = AuditLog(LOG_DIR / 'audit.jsonl')
        self.policy = SecurityPolicy.load(POLICY_PATH)
        self.owner = OwnerIdentityService(
            state_path=OWNER_STATE_PATH,
            profile_path=OWNER_PROFILE_PATH,
            threshold=OWNER_THRESHOLD,
            session_seconds=OWNER_SESSION_MINUTES * 60,
            max_failures=OWNER_MAX_FAILURES,
            lock_seconds=OWNER_LOCK_MINUTES * 60,
            replay_window=OWNER_REPLAY_WINDOW_SEC,
            audit=self.audit,
        )
        self.gateway = AuthorizationGateway(self.policy, self.owner, self.audit)
        self.store = MemoryStore(MEMORY_DB_PATH)
        self.ai = AIRouter(emergency=self.emergency)
        self.memory = MemoryEngine(self.store, self.ai)
        self.ai.usage_recorder = self.memory.record_usage
        self.files = SafeFiles(self.policy)
        self.factory = SoftwareFactory(FACTORY_DIR, self.files, self.audit, timeout_seconds=FACTORY_TIMEOUT_SEC)
        self.improve = SelfImprovement(FACTORY_DIR, self.files, self.audit, timeout_seconds=FACTORY_TIMEOUT_SEC)
        self.tasks = TaskManager(self.store, workers=3)
        self.planner = Planner(self.ai, self.policy.max_steps)

        self.tools = ToolRegistry()
        from backend.skills.registry import register_tools

        register_tools(self, self.tools)
        self.agents: Agents = build_agents(self)
        self.orchestrator = Orchestrator(
            ai=self.ai,
            planner=self.planner,
            tasks=self.tasks,
            policy=self.policy,
            audit=self.audit,
            memory=self.memory,
            emergency=self.emergency,
            authorize=self._authorize_tool,
        )
        self.scheduler = Scheduler(
            self.store,
            self.handle_schedule,
            interval=SCHEDULER_INTERVAL_SEC,
            audit=self.audit,
        )
        self.plugins = PluginManager(
            self.tools,
            self.policy,
            self.audit,
            dirs=[PLUGINS_DIR, USER_PLUGINS_DIR],
        )
        self.plugins.load_all(self, include_user=True)

        self.hub = DeviceHub(
            state_path=DEVICE_STATE_PATH,
            host=DEVICE_HUB_HOST,
            port=DEVICE_HUB_PORT,
            audit=self.audit,
        )
        if DEVICE_HUB_ENABLED:
            ok, detail = self.hub.start()
            if not ok:
                self.audit.log('hub.unavailable', detail=detail)

        self.conversation_id: int | None = None
        self.approval_handler: Callable[[Tool, dict], bool] | None = None
        self.task_event_handler: Callable[[dict], None] | None = None
        self.schedule_handler: Callable[[str], None] | None = None
        self.stop_handler: Callable[[str], None] | None = None

        latest = self.store.latest_conversation()
        self.conversation_id = latest['id'] if latest else self.store.create_conversation('Lisa')
        self._schedule_daily_briefing()
        if SCHEDULER_ENABLED:
            self.scheduler.start()
        self.audit.log('app.start', version=LISA_VERSION, providers=self.ai.configured(), conversation=self.conversation_id)

    # ------------------------------------------------------------------
    # Conversation
    # ------------------------------------------------------------------
    def new_conversation(self, title: str = '') -> int:
        label = str(title or '').strip() or f'Chat {datetime.now().strftime("%d %b %H:%M")}'
        self.conversation_id = self.store.create_conversation(label)
        return self.conversation_id

    def use_conversation(self, conversation_id: int) -> None:
        self.conversation_id = int(conversation_id)

    def conversations(self, limit: int = 30) -> list[dict]:
        return self.store.conversations(limit=limit)

    def history(self, limit: int = 40) -> list[dict]:
        return self.memory.history(self.conversation_id, limit=limit)

    def record_turn(self, user_text: str, assistant_text: str, tokens: int = 0, conversation_id: int | None = None) -> None:
        conv = conversation_id or self.conversation_id
        self.memory.add_turn(conv, str(user_text), str(assistant_text), tokens=int(tokens))
        threading.Thread(target=self._summarize, args=(conv,), name='lisa-summary', daemon=True).start()

    def _summarize(self, conversation_id: int | None) -> None:
        try:
            self.memory.summarize_if_needed(conversation_id)
        except Exception:
            pass

    def answer(
        self,
        query: str,
        conversation_id: int | None = None,
        *,
        stream_cb=None,
        task: str = 'chat',
        log: bool = False,
    ) -> str:
        conv = conversation_id or self.conversation_id
        system = self.memory.system_with_context(str(query), conv)
        history = self.memory.messages_for_ai(conv, str(query))
        messages = [ChatMessage(item['role'], item['content']) for item in history]
        result = self.ai.ask(messages, system=system, task=task, stream_cb=stream_cb)
        if log:
            self.record_turn(query, result.text, tokens=result.usage.total_tokens, conversation_id=conv)
        return result.text

    def chat(self, query: str, conversation_id: int | None = None, stream_cb=None) -> str:
        return self.answer(query, conversation_id, stream_cb=stream_cb, log=True)

    # ------------------------------------------------------------------
    # Authorization
    # ------------------------------------------------------------------
    def _authorize_tool(self, permission: str, tool_id: str = '') -> tuple[bool, str]:
        return self.gateway.authorize(permission, tool=tool_id)

    def owner_status(self) -> dict:
        return self.owner.status()

    def send_to_phone(self, text: str, title: str = 'Lisa report') -> str:
        detail = str(text or '').strip()
        if not detail:
            return 'There is nothing to send yet.'
        if not self.hub.running:
            ok, message = self.hub.start()
            if not ok:
                return message
        status = self.hub.status()
        if not status['devices']:
            url = self.hub.pairing_url()
            return (
                'No phone is paired yet. Open the Lisa Companion app and pair with this link '
                f'(valid for 5 minutes): {url}'
            )
        delivered = self.hub.notify(detail, title=title)
        return f'Sent to {delivered} paired device(s). It will arrive even if the phone reconnects later.'

    def device_status(self) -> dict:
        return self.hub.status()

    def mic_diagnostics(self) -> dict:
        from backend.voice.listener import Listener

        return Listener().diagnose()

    # ------------------------------------------------------------------
    # Agents and tasks
    # ------------------------------------------------------------------
    def emit_task_event(self, event: dict) -> None:
        handler = self.task_event_handler
        if handler is None:
            return
        try:
            handler(event)
        except Exception:
            pass

    def run_agent(self, name: str, task: str, conversation_id: int | None = None) -> str:
        agent = self.agents.get(name)
        if agent is None:
            return self.run_task(task, conversation_id=conversation_id)
        return agent.run(task, conversation_id=conversation_id, require_approval=self.approval_handler)

    def run_task(self, task: str, conversation_id: int | None = None) -> str:
        return self.orchestrator.run(
            str(task),
            self.tools.all(),
            agent_name='lisa',
            conversation_id=conversation_id or self.conversation_id,
            instructions=(
                'You are Lisa, a personal desktop assistant. Choose the smallest safe set of tools. '
                'Ask before risky actions, verify results, and report honestly.'
            ),
            require_approval=self.approval_handler,
            on_event=self.emit_task_event,
        )

    def resume_task(self, task_id: int) -> str:
        import json

        try:
            task_id = int(task_id)
        except (TypeError, ValueError):
            return 'Give me a task number to resume.'
        task = self.store.get_task(task_id)
        if task is None:
            return f'There is no task #{task_id}.'
        status = task.get('status')
        if status not in ('paused', 'failed'):
            return f'Task #{task_id} is {status}; only paused or failed tasks can be resumed.'
        steps = task.get('steps') or []
        prior: list[dict] = []
        start = len(steps)
        for index, row in enumerate(steps):
            if (row.get('status') or 'pending') == 'done':
                try:
                    args = json.loads(row.get('args_json') or '{}')
                except Exception:
                    args = {}
                prior.append({'tool': row.get('tool'), 'args': args, 'observation': row.get('output') or ''})
            else:
                start = min(start, index)
        plan = []
        for row in steps:
            try:
                args = json.loads(row.get('args_json') or '{}')
            except Exception:
                args = {}
            plan.append(
                {
                    'thought': row.get('description') or '',
                    'description': row.get('description') or '',
                    'tool': row.get('tool'),
                    'args': args,
                }
            )
        self.store.update_task(task_id, status='running', error='', current_step=start)
        self.audit.log('task.resume', task_id=task_id, start_index=start, done_steps=len(prior))

        def runner(_record_id: int) -> str:
            return self.orchestrator.run(
                task.get('goal') or '',
                self.tools.all(),
                agent_name='lisa',
                conversation_id=task.get('conversation_id'),
                instructions=(
                    'You are Lisa, a personal desktop assistant. Choose the smallest safe set of tools. '
                    'Ask before risky actions, verify results, and report honestly.'
                ),
                require_approval=self.approval_handler,
                record_id=task_id,
                on_event=self.emit_task_event,
                plan=plan or None,
                start_index=min(start, len(plan)),
                prior=prior,
            )

        self.tasks.run_existing(task_id, runner)
        return f'Resuming task #{task_id} from step {start + 1} of {len(steps)}.'

    def submit_task(self, task: str, agent: str = 'lisa', conversation_id: int | None = None) -> int:
        conv = conversation_id or self.conversation_id
        def runner(task_id: int) -> str:
            agent_obj = self.agents.get(agent)
            if agent_obj is not None:
                return agent_obj.run(
                    task,
                    conversation_id=conv,
                    require_approval=self.approval_handler,
                    record_id=task_id,
                )
            return self.orchestrator.run(
                task,
                self.tools.all(),
                agent_name='lisa',
                conversation_id=conv,
                require_approval=self.approval_handler,
                record_id=task_id,
                on_event=self.emit_task_event,
            )

        task_id = self.tasks.submit(task, runner, conv)
        self.audit.log('task.submit', task_id=task_id, goal=task, agent=agent)
        return task_id

    def stop_everything(self, reason: str = 'Emergency stop') -> None:
        self.emergency.trigger(reason)
        self.tasks.stop_all()
        try:
            self.scheduler.stop()
        except Exception:
            pass
        self.audit.log('emergency.stop', reason=reason)
        if self.stop_handler is not None:
            try:
                self.stop_handler(reason)
            except Exception:
                pass

    def resume(self) -> None:
        self.emergency.reset()
        if SCHEDULER_ENABLED:
            self.scheduler.start()
        self.audit.log('emergency.resume')

    # ------------------------------------------------------------------
    # Schedules and proactive
    # ------------------------------------------------------------------
    def _schedule_daily_briefing(self) -> None:
        if not DAILY_BRIEFING_ENABLED:
            return
        try:
            pending = [
                row for row in self.store.list_schedules(limit=100)
                if row.get('status') == 'pending' and row.get('prompt') == 'Daily briefing'
            ]
            if not pending:
                self.scheduler.add('Daily briefing', f'daily {DAILY_BRIEFING_TIME}')
        except (ValueError, OSError):
            pass

    def handle_schedule(self, prompt: str) -> str:
        text = str(prompt or '').strip()
        lowered = text.lower()
        try:
            if lowered.startswith('daily briefing'):
                result = self.daily_briefing()
            elif lowered.startswith('remind'):
                result = f'Reminder: {text}'
            else:
                result = self.run_task(text)
        except Exception as exc:
            result = f'Scheduled task failed: {type(exc).__name__}: {exc}'
        if self.schedule_handler is not None:
            try:
                self.schedule_handler(result)
            except Exception:
                pass
        return result

    def daily_briefing(self) -> str:
        facts: list[str] = [f'Date: {datetime.now().strftime("%A, %d %B %Y, %H:%M")}']
        try:
            from backend.skills.hardware import describe_disk, describe_gpu
            from backend.skills.system import get_system_stats

            stats = get_system_stats()
            facts.append(
                f"System: CPU {stats['cpu_percent']}%, RAM {stats['memory_percent']}%, "
                f"battery {stats.get('battery_percent', 'unknown')}%, "
                f"{describe_disk()} {describe_gpu()}"
            )
        except Exception:
            facts.append('System telemetry unavailable.')
        try:
            schedules = [item for item in self.scheduler.list() if item['status'] == 'pending']
            if schedules:
                facts.append('Scheduled: ' + '; '.join(f"{item['when']} {item['prompt']}" for item in schedules[:6]))
        except Exception:
            pass
        try:
            tasks = self.store.list_tasks(limit=4)
            if tasks:
                facts.append('Recent tasks: ' + '; '.join(f"#{t['id']} {t['status']} {t['goal'][:60]}" for t in tasks))
        except Exception:
            pass
        try:
            memories = self.store.list_memories(limit=5)
            if memories:
                facts.append('Important memories: ' + '; '.join(item['content'][:100] for item in memories))
        except Exception:
            pass
        city = self.store.get_pref('city', '')
        if city:
            try:
                from backend.skills.search import get_weather_summary

                facts.append('Weather: ' + get_weather_summary(city))
            except Exception:
                pass
        block = '\n'.join(facts)
        try:
            briefing = self.ai.ask_text(
                f'Create a short morning briefing from these verified facts. Use 3-6 bullets, '
                f'mention anything urgent or scheduled, and do not invent data.\n\n{block}',
                system='You are Lisa. Be concise and factual.',
                task='summary',
                temperature=0.3,
                max_tokens=450,
            )
            return f'{briefing}\n\nData:\n{block}'
        except Exception:
            return f'Daily briefing\n\n{block}'

    # ------------------------------------------------------------------
    # Status and settings
    # ------------------------------------------------------------------
    def set_permission(self, permission: str, level: str) -> None:
        self.policy.set_permission(permission, level)
        self.audit.log('policy.change', permission=permission, level=level)

    def set_preference(self, key: str, value: str) -> None:
        self.memory.set_preference(key, value)

    def status(self) -> dict:
        schedules = [item for item in self.scheduler.list() if item['status'] == 'pending']
        return {
            'version': LISA_VERSION,
            'providers': self.ai.status(),
            'conversation_id': self.conversation_id,
            'memories': self.store.count_memories(),
            'tasks_running': len(self.tasks.running()),
            'schedules_pending': len(schedules),
            'plugins': self.plugins.list(),
            'plugin_notes': self.plugins.describe(),
            'emergency': self.emergency.status(),
            'usage': self.memory.usage_summary(),
            'policy': self.policy.to_dict(),
            'owner': self.owner.status(),
            'devices': self.hub.status(),
            'factory': {'workspaces': len(self.factory.list())},
            'self_improve': {'branches': len(self.improve.list())},
        }

    def task_rows(self, limit: int = 20) -> list[dict]:
        return self.tasks.recent(limit=limit)

    def schedule_rows(self) -> list[dict]:
        return self.scheduler.list()

    def audit_rows(self, limit: int = 30) -> list[dict]:
        return self.audit.recent(limit=limit)

    def close(self) -> None:
        try:
            self.scheduler.stop()
        finally:
            try:
                self.hub.stop()
            except Exception:
                pass
            self.tasks.shutdown(wait=False)
            self.store.close()
            self.audit.log('app.stop')
