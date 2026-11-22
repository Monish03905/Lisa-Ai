"""
Central command router for Lisa.

Priority for application commands:

    Voice command
        ↓
    Windows/Desktop app
        ↓
    If app is not found
        ↓
    Website / Web search
        ↓
    AI fallback

This keeps desktop application commands separate from
web/browser commands.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from config import USER_NAME

from backend.brain import ask_lisa

from backend.skills.apps import (
    open_application,
    close_application,
)

from backend.skills.browser import (
    open_website_from_command,
    play_youtube_from_command,
    parse_open_website_command,
    web_search_from_command,
)

from backend.skills.hardware import (
    cpu_from_command,
    disk_from_command,
    gpu_from_command,
    system_temps_from_command,
)

from backend.skills.search import (
    get_weather_summary,
)

from backend.skills.whatsapp import (
    whatsapp_from_command,
)

from backend.skills.language import (
    normalize_bilingual,
)
from backend.skills.workspace import project_from_command
from backend.skills.artifacts import artifact_from_command

from backend.skills.system import (
    adjust_brightness,
    adjust_volume,
    execute_system_command,
    restart,
    shutdown,
)

if TYPE_CHECKING:
    from backend.core.services import AssistantContext


# ============================================================
# TEXT NORMALIZATION
# ============================================================

def _normalize_input(text: str) -> str:
    """
    Clean speech-recognition output while preserving
    Unicode characters for English/Telugu/Roman Telugu.
    """

    cleaned = re.sub(
        r"[^\w\s.\-/\\,:?'%+@]",
        " ",
        str(text),
        flags=re.UNICODE,
    )

    return re.sub(
        r"\s+",
        " ",
        cleaned,
    ).strip()


def _strip_wake_phrases(text: str) -> str:
    """
    Remove wake-word phrases before processing the command,
    preserving the speaker's original casing for stored content.
    """

    cleaned = _normalize_input(text)

    wake_phrases = (
        "hey lisa",
        "ok lisa",
        "okay lisa",
        "hello lisa",
        "hi lisa",
        "lisa",
        "assistant",
    )

    result = cleaned
    for phrase in wake_phrases:
        result = re.sub(
            rf"(?i)(?<!\w){re.escape(phrase)}(?!\w)",
            " ",
            result,
        )

    return re.sub(r"\s+", " ", result).strip()


# ============================================================
# WINDOWS APP RESULT CHECK
# ============================================================

def _windows_app_opened(result: str) -> bool:
    """
    Determine whether open_application() successfully
    launched a Windows application.

    Our apps.py returns messages such as:

        Opened Notepad.
        Opened Calculator.

    Failure messages contain words such as:

        couldn't find
        could not find
        not installed
        failed
        could not open
    """

    if not result:
        return False

    message = str(result).strip().lower()

    success_prefixes = (
        "opened ",
        "launched ",
        "started ",
    )

    failure_phrases = (
        "couldn't find",
        "could not find",
        "couldn't open",
        "could not open",
        "not found",
        "not installed",
        "failed",
        "error",
    )

    if any(
        message.startswith(prefix)
        for prefix in success_prefixes
    ):
        return True

    if any(
        phrase in message
        for phrase in failure_phrases
    ):
        return False

    return False


# ============================================================
# OPEN COMMAND EXTRACTION
# ============================================================

def _extract_open_target(command: str) -> str | None:
    """
    Extract the application/website name from:

        open Notepad
        launch Calculator
        start VS Code
    """

    match = re.match(
        r"^\s*(?:open|launch|start)\s+(.+?)\s*$",
        command,
        flags=re.IGNORECASE,
    )

    if not match:
        return None

    target = match.group(1).strip()

    # Remove polite endings.
    target = re.sub(
        r"\s+(?:please|for me)$",
        "",
        target,
        flags=re.IGNORECASE,
    ).strip()

    return target or None


# ============================================================
# CLOSE COMMAND
# ============================================================

def _handle_close_command(command: str) -> dict | None:
    """
    Handle desktop application closing before web parsing.

    Examples:

        close Notepad
        close VS Code
        quit Chrome
        exit Spotify
    """

    match = re.match(
        r"^\s*(?:close|quit|exit)\s+(.+?)\s*$",
        command,
        flags=re.IGNORECASE,
    )

    if not match:
        return None

    target = match.group(1).strip()

    result = close_application(target)

    return {
        "response": result,
        "action": "close_app",
    }


# ============================================================
# OPEN WINDOWS APP FIRST
# ============================================================

def _handle_open_command(command: str) -> dict | None:
    """
    IMPORTANT:

    Every normal "open/launch/start" command checks
    Windows applications FIRST.

    Only if the Windows app cannot be found do we
    continue to website handling.
    """

    target = _extract_open_target(command)

    if not target:
        return None

    target_lower = target.lower().strip()

    # --------------------------------------------------------
    # Explicit web request
    # --------------------------------------------------------
    #
    # If the user explicitly says:
    #
    #   open YouTube website
    #   open Google web page
    #
    # there is no need to look for a desktop application.

    explicit_web = bool(
        re.search(
            r"\b(?:website|web\s*page|web|site)\b",
            target_lower,
        )
    )

    if explicit_web:
        return None

    # --------------------------------------------------------
    # WINDOWS APP CHECK
    # --------------------------------------------------------

    app_result = open_application(target)

    if _windows_app_opened(app_result):
        return {
            "response": app_result,
            "action": "open_app",
        }

    # --------------------------------------------------------
    # WINDOWS APP NOT FOUND
    # --------------------------------------------------------
    #
    # IMPORTANT:
    #
    # We DO NOT return here.
    #
    # The command continues to the browser/web handlers.
    #
    # Example:
    #
    # open Notepad
    #       ↓
    # Windows finds Notepad
    #       ↓
    # Open Notepad
    #
    # open YouTube
    #       ↓
    # No YouTube desktop app
    #       ↓
    # Website handler
    #       ↓
    # Open YouTube
    #
    return None


# ============================================================
# NEW ASSISTANT CAPABILITIES (memory, agents, tasks, schedules)
# ============================================================

def _format_memories(items: list[dict], empty: str = "I don't have anything stored about that yet.") -> str:
    if not items:
        return empty
    return "\n".join(f"#{item['id']} [{item['kind']}] {item['content']}" for item in items[:10])


def _permission_gate(context, permission: str, confirmed: bool) -> dict | None:
    policy = getattr(context, "policy", None)
    if policy is None:
        return None
    if policy.denied(permission):
        return {
            "response": f"Blocked by security policy: {permission} is set to deny.",
            "action": "blocked",
        }
    if policy.needs_approval(permission) and not confirmed:
        return {
            "response": f"This needs your confirmation ({permission}). Confirm to continue.",
            "action": "confirmation_required",
        }
    return None


def _handle_context_command(
    command: str,
    context: "AssistantContext",
    *,
    confirm_destructive: bool,
) -> dict | None:
    lowered = command.lower().strip()

    if lowered in {"emergency stop", "stop everything", "emergency", "freeze", "abort everything"}:
        context.stop_everything("requested from chat/voice")
        return {
            "response": "Emergency stop engaged. Tasks are cancelled and desktop control is blocked until you say resume.",
            "action": "emergency_stop",
        }
    if lowered in {"resume", "resume lisa", "resume everything", "emergency off", "stand down"}:
        context.resume()
        return {"response": "Resumed. I am listening again.", "action": "resume"}

    match = re.match(r"^(?:please\s+)?remember(?:\s+that)?\s+(.+)$", command, re.IGNORECASE)
    if match:
        content = match.group(1).strip(' .')
        try:
            record = context.memory.remember(content, kind="fact", importance=0.65)
        except ValueError as exc:
            return {"response": str(exc), "action": "memory"}
        return {"response": record.get("message", "Remembered."), "action": "memory"}

    match = re.match(r"^(?:what do you remember about|recall|memory search)\s+(.+)$", command, re.IGNORECASE)
    if match:
        items = context.memory.search(match.group(1).strip(), limit=5)
        return {"response": _format_memories(items), "action": "memory"}

    if lowered in {"list memories", "show memories", "what do you remember", "memory list"}:
        items = context.memory.list_memories(limit=15)
        return {"response": _format_memories(items, "My memory is empty."), "action": "memory"}

    match = re.match(r"^(?:forget|delete)\s+memory\s+(\d+)$", command, re.IGNORECASE)
    if match:
        memory_id = int(match.group(1))
        if not confirm_destructive and not context.policy.allows("memory.delete"):
            return {
                "response": f"Deleting memory #{memory_id} needs confirmation. Confirm to permanently remove it.",
                "action": "confirmation_required",
            }
        result = context.memory.forget(memory_id)
        return {"response": result.get("message", "Done."), "action": "memory"}

    match = re.match(
        r"^(?:ask|use|run)\s+(?:the\s+)?(system|research|coding|vision|browser|memory)\s+agent\s+(?:to\s+)?(.+)$",
        command,
        re.IGNORECASE,
    )
    if match:
        agent_name, task = match.group(1).lower(), match.group(2).strip()
        return {"response": context.run_agent(agent_name, task), "action": f"agent_{agent_name}"}

    if re.search(r"\b(?:what'?s|what is) on (?:my|the) screen\b|\bread (?:the )?screen\b|\bdescribe (?:my|the) screen\b|\blook at (?:my|the) screen\b", lowered):
        return {"response": context.agents.vision.run(command), "action": "vision"}

    if re.search(r"\b(?:take|capture|grab)\s+(?:a\s+)?screenshot\b", lowered):
        tool = context.tools.get("screenshot")
        return {"response": tool.call({"path": ""}) if tool else "Screenshot tool unavailable.", "action": "screenshot"}

    if re.search(r"\bocr\b.*\bscreen\b|\bextract text from (?:the )?screen\b", lowered):
        tool = context.tools.get("ocr_screen")
        return {"response": tool.call({"language": "eng"}) if tool else "OCR tool unavailable.", "action": "ocr"}

    match = re.match(r"^research\s+(.+)$", command, re.IGNORECASE)
    if match:
        return {"response": context.agents.research.run(match.group(1).strip()), "action": "research"}

    match = re.match(r"^(?:search|find)\s+(?:in\s+)?(?:the\s+)?code(?:base)?\s+(?:for\s+)?(.+)$", command, re.IGNORECASE)
    if match:
        return {"response": context.agents.coding.search(match.group(1).strip()), "action": "code_search"}

    if re.search(r"\b(?:code review|review (?:my|the) (?:project|code))\b", lowered):
        return {"response": context.agents.coding.review(command), "action": "code_review"}

    match = re.match(r"^(?:summari[sz]e|summary of)\s+(?:the\s+)?(?:file|document)\s+(.+)$", command, re.IGNORECASE)
    if match:
        tool = context.tools.get("summarize_file")
        path = match.group(1).strip().strip('"\'')
        return {"response": tool.call({"path": path}) if tool else "Document tool unavailable.", "action": "file_summary"}

    match = re.match(r"^read\s+(?:the\s+)?file\s+(.+)$", command, re.IGNORECASE)
    if match:
        tool = context.tools.get("read_file")
        path = match.group(1).strip().strip('"\'')
        return {"response": tool.call({"path": path}) if tool else "File tool unavailable.", "action": "file_read"}

    match = re.match(r"^(?:find|locate)\s+(?:a\s+)?files?\s+(?:named|called)\s+(.+)$", command, re.IGNORECASE)
    if match:
        tool = context.tools.get("search_files")
        return {"response": tool.call({"query": match.group(1).strip()}) if tool else "File tool unavailable.", "action": "file_search"}

    match = re.match(r"^search\s+(?:my\s+)?files\s+(?:for\s+)?(.+)$", command, re.IGNORECASE)
    if match:
        tool = context.tools.get("search_files")
        return {
            "response": tool.call({"query": match.group(1).strip(), "content": True}) if tool else "File tool unavailable.",
            "action": "file_search",
        }

    if lowered in {"recent files", "show recent files", "what files changed recently"}:
        tool = context.tools.get("recent_files")
        return {"response": tool.call({}) if tool else "File tool unavailable.", "action": "recent_files"}

    if lowered in {"email status", "mail status", "is email configured"}:
        from backend.automation.mail import configured

        state = configured()
        return {
            "response": (
                f"Email reading: {'ready' if state['read'] else 'not configured'}. "
                f"Sending: {'ready' if state['send'] else 'not configured'}"
                + (f" as {state['from']}." if state['from'] else '.')
            ),
            "action": "mail",
        }

    match = re.match(r"^(?:check|read|show)\s+(?:my\s+)?(?:email|inbox|mail)(?:\s+for\s+(.+))?$", command, re.IGNORECASE)
    if match:
        gate = _permission_gate(context, "mail.read", confirm_destructive)
        if gate:
            return gate
        from backend.automation.mail import search_messages

        try:
            items = search_messages(match.group(1) or "", limit=10)
        except Exception as exc:
            return {"response": f"I couldn't read your email: {exc}", "action": "mail_error"}
        if not items:
            return {"response": "No matching email.", "action": "mail"}
        text = "\n".join(
            f"#{item['uid']} {item['date']} — {item['from']}: {item['subject']}" for item in items[:10]
        )
        return {"response": text, "action": "mail"}

    match = re.match(r"^read\s+email\s+(\d+)$", command, re.IGNORECASE)
    if match:
        gate = _permission_gate(context, "mail.read", confirm_destructive)
        if gate:
            return gate
        from backend.automation.mail import read_message

        try:
            message = read_message(match.group(1))
        except Exception as exc:
            return {"response": f"I couldn't read that email: {exc}", "action": "mail_error"}
        return {
            "response": (
                f"From: {message['from']}\nSubject: {message['subject']}\nDate: {message['date']}\n\n"
                f"{message['body'][:4000]}"
            ),
            "action": "mail",
        }

    match = re.match(
        r"^send\s+email\s+to\s+(\S+)\s+subject\s+(.+?)\s+body\s+(.+)$", command, re.IGNORECASE
    )
    if match:
        gate = _permission_gate(context, "mail.send", confirm_destructive)
        if gate:
            return gate
        from backend.automation.mail import send_message

        try:
            sent = send_message(match.group(1).strip(), match.group(2).strip(), match.group(3).strip())
        except Exception as exc:
            return {"response": f"I couldn't send that email: {exc}", "action": "mail_error"}
        return {"response": sent, "action": "mail_sent"}

    match = re.match(r"^add\s+(?:a\s+)?calendar\s+event\s+(.+?)\s+(?:at|on)\s+(.+)$", command, re.IGNORECASE)
    if match:
        gate = _permission_gate(context, "calendar.write", confirm_destructive)
        if gate:
            return gate
        from backend.automation.calendar_store import add_event

        try:
            event = add_event(match.group(1).strip(), match.group(2).strip())
        except ValueError as exc:
            return {"response": str(exc), "action": "clarification_required"}
        return {
            "response": f"Added calendar event: {event['title']} at {event['start'].strftime('%Y-%m-%d %H:%M')}.",
            "action": "calendar",
        }

    if re.match(r"^(?:what(?:'s| is) on my calendar|list calendar|calendar events|upcoming events)", lowered):
        from backend.automation.calendar_store import list_events

        events = list_events(7)
        if not events:
            return {"response": "Nothing on the calendar in the next 7 days.", "action": "calendar"}
        text = "\n".join(
            f"{event['start'].strftime('%Y-%m-%d %H:%M')} — {event['title']}" for event in events[:15]
        )
        return {"response": text, "action": "calendar"}

    match = re.match(
        r"^(?:take|start|record)\s+meeting\s+notes?(?:\s+for\s+(\d+)\s*(seconds?|secs?|minutes?|mins?))?$",
        command,
        re.IGNORECASE,
    )
    if match:
        gate = _permission_gate(context, "audio.record", confirm_destructive)
        if gate:
            return gate
        seconds = 60
        if match.group(1):
            seconds = int(match.group(1)) * (60 if match.group(2).lower().startswith("min") else 1)
        from backend.automation.meetings import take_notes

        try:
            result = take_notes(context, seconds)
        except Exception as exc:
            return {"response": f"I couldn't take meeting notes: {exc}", "action": "meeting_error"}
        return {
            "response": f"Meeting notes saved to {result['notes_path']}.\n\n{result['summary']}",
            "action": "meeting_notes",
        }

    match = re.match(r"^(?:remind me daily at|daily reminder at)\s+(.+?)\s+(?:to\s+)?(.+)$", command, re.IGNORECASE)
    if match:
        try:
            schedule_id = context.scheduler.add(match.group(2).strip(), f"daily {match.group(1).strip()}", kind="daily")
        except ValueError as exc:
            return {"response": str(exc), "action": "clarification_required"}
        return {"response": f"Daily reminder #{schedule_id} set for {match.group(1).strip()}.", "action": "schedule"}

    match = re.match(r"^(?:remind me at|reminder at)\s+(.+?)\s+to\s+(.+)$", command, re.IGNORECASE)
    if match:
        try:
            schedule_id = context.scheduler.add(match.group(2).strip(), match.group(1).strip())
        except ValueError as exc:
            return {"response": str(exc), "action": "clarification_required"}
        return {"response": f"Reminder #{schedule_id} set: {match.group(2).strip()}.", "action": "schedule"}

    match = re.match(r"^remind me\s+(?:to\s+)?(.+?)\s+(?:at|in)\s+(.+)$", command, re.IGNORECASE)
    if match:
        try:
            schedule_id = context.scheduler.add(match.group(1).strip(), match.group(2).strip())
        except ValueError as exc:
            return {"response": str(exc), "action": "clarification_required"}
        return {"response": f"Reminder #{schedule_id} set: {match.group(1).strip()}.", "action": "schedule"}

    match = re.match(r"^schedule\s+(.+?)\s+(?:at|in)\s+(.+)$", command, re.IGNORECASE)
    if match:
        try:
            schedule_id = context.scheduler.add(match.group(1).strip(), match.group(2).strip())
        except ValueError as exc:
            return {"response": str(exc), "action": "clarification_required"}
        return {"response": f"Scheduled #{schedule_id}: {match.group(1).strip()}.", "action": "schedule"}

    if lowered in {"list schedules", "show schedules", "show reminders", "list reminders"}:
        rows = context.schedule_rows()
        if not rows:
            return {"response": "No schedules yet.", "action": "schedules"}
        text = "\n".join(f"#{row['id']} {row['when']} — {row['prompt']} ({row['status']})" for row in rows[:15])
        return {"response": text, "action": "schedules"}

    match = re.match(r"^(?:cancel|delete)\s+(?:schedule|reminder)\s+(\d+)$", command, re.IGNORECASE)
    if match:
        schedule_id = int(match.group(1))
        removed = context.scheduler.cancel(schedule_id)
        return {
            "response": f"Cancelled schedule #{schedule_id}." if removed else f"No pending schedule #{schedule_id}.",
            "action": "schedule",
        }

    match = re.match(r"^(?:start|run)\s+(?:a\s+)?background\s+(?:task\s+)?(?:to\s+)?(.+)$", command, re.IGNORECASE)
    if match:
        task_id = context.submit_task(match.group(1).strip())
        return {
            "response": f"Started background task #{task_id}. It is visible on the Tasks tab.",
            "action": "task_submitted",
        }

    if lowered in {"show tasks", "list tasks", "task history", "show task history"}:
        rows = context.task_rows()
        if not rows:
            return {"response": "No tasks yet.", "action": "tasks"}
        text = "\n".join(f"#{row['id']} [{row['status']}] {row['goal'][:80]}" for row in rows[:15])
        return {"response": text, "action": "tasks"}

    match = re.match(r"^cancel task\s+(\d+)$", command, re.IGNORECASE)
    if match:
        task_id = int(match.group(1))
        cancelled = context.tasks.cancel(task_id)
        return {
            "response": f"Cancelled task #{task_id}." if cancelled else f"Task #{task_id} is not running right now.",
            "action": "task_cancelled",
        }

    if lowered in {"daily briefing", "morning briefing", "brief me", "my briefing", "start my day"}:
        return {"response": context.daily_briefing(), "action": "briefing"}

    if lowered in {"list plugins", "show plugins", "list skills", "show skills"}:
        return {"response": context.plugins.describe(), "action": "plugins"}

    if lowered in {"lisa status", "assistant status", "show dashboard", "status", "dashboard"}:
        status = context.status()
        providers = ", ".join(row["id"] for row in status["providers"] if row["available"]) or "none"
        return {
            "response": (
                f"Providers: {providers}. Memories: {status['memories']}. "
                f"Running tasks: {status['tasks_running']}. Pending schedules: {status['schedules_pending']}. "
                f"Emergency stop: {'active' if status['emergency']['active'] else 'off'}."
            ),
            "action": "status",
        }

    if re.search(r"\bclipboard\b", lowered):
        tool_id = "clipboard_explain" if re.search(r"\b(?:explain|summari[sz]e)\b", lowered) else "clipboard_get"
        tool = context.tools.get(tool_id)
        return {"response": tool.call({}) if tool else "Clipboard tool unavailable.", "action": "clipboard"}

    match = re.match(r"^(?:take care of|handle this|do this for me|plan and|work this out)\b(.*)$", command, re.IGNORECASE)
    if match:
        task = (match.group(1) or command).strip(" :")
        return {"response": context.run_task(task or command), "action": "task"}

    return None


# ============================================================
# MAIN COMMAND PROCESSOR
# ============================================================

def process_command(
    raw: str,
    *,
    use_ai: bool = True,
    confirm_destructive: bool = False,
    services: "AssistantContext | None" = None,
    stream_cb=None,
) -> dict:

    """
    Process a command from voice/UI/API.

    Priority:

    1. Wake-word cleanup
    2. Close Windows app
    3. Open Windows app
    4. WhatsApp
    5. YouTube
    6. Explicit website
    7. Web search
    8. Hardware/system commands
    9. Memory, agents, tasks, schedules (when services are wired)
    10. AI fallback
    """

    # --------------------------------------------------------
    # Normalize input
    # --------------------------------------------------------

    command = _strip_wake_phrases(raw)

    command = normalize_bilingual(command)

    command = _normalize_input(command)

    if not command:
        return {
            "response": f"Yes, {USER_NAME}? How can I help?",
            "action": "prompt",
        }

    lowered = command.lower().strip()

    # Project requests are matched before the generic desktop app handler.
    # Generated files stay inside ~/LisaProjects and are never auto-executed.
    try:
        project_result = project_from_command(command)
    except Exception as exc:
        return {
            "response": f"I couldn't complete that project request: {exc}",
            "action": "project_error",
        }
    if project_result:
        return {"response": project_result, "action": "project"}

    try:
        artifact_result = artifact_from_command(command)
    except Exception as exc:
        return {
            "response": f"I couldn't create that artifact: {exc}",
            "action": "artifact_error",
        }
    if artifact_result:
        return {"response": artifact_result, "action": "artifact"}

    # ========================================================
    # 1. CLOSE WINDOWS APPLICATION
    # ========================================================

    close_result = _handle_close_command(lowered)

    if close_result:
        return close_result

    # ========================================================
    # 2. OPEN WINDOWS APPLICATION FIRST
    # ========================================================

    open_result = _handle_open_command(command)

    if open_result:
        return open_result

    # ========================================================
    # 2b. ASSISTANT CONTEXT
    # ========================================================
    #
    # Runs before the generic website parsers so commands such as
    # "start a background task to ..." are not mistaken for a site.

    if services is not None:
        context_result = _handle_context_command(
            command,
            services,
            confirm_destructive=confirm_destructive,
        )
        if context_result:
            return context_result

    # ========================================================
    # 3. WHATSAPP
    # ========================================================
    #
    # Keep this before general web search so a command such as:
    #
    # "Ravi ki WhatsApp message pettu"
    #
    # isn't interpreted as a web search.

    whatsapp_result = whatsapp_from_command(command)

    if whatsapp_result:
        return whatsapp_result

    # ========================================================
    # 4. YOUTUBE
    # ========================================================

    youtube_result = play_youtube_from_command(lowered)

    if youtube_result:
        return {
            "response": youtube_result,
            "action": "youtube_play",
        }

    # ========================================================
    # 5. EXPLICIT WEBSITE COMMAND
    # ========================================================

    site_payload = parse_open_website_command(lowered)

    if site_payload:
        return {
            "response": site_payload["message"],
            "action": "open_website",
            "url": site_payload["url"],
        }

    # ========================================================
    # 6. KNOWN WEBSITE COMMAND
    # ========================================================

    site_result = open_website_from_command(lowered)

    if site_result:
        return {
            "response": site_result,
            "action": "open_website",
        }

    # ========================================================
    # 7. WEB SEARCH
    # ========================================================

    search_result = web_search_from_command(lowered)

    if search_result:
        return {
            "response": search_result,
            "action": "web_search",
        }

    # ========================================================
    # 8. DISK INFORMATION
    # ========================================================

    disk_result = disk_from_command(lowered)

    if disk_result:
        return {
            "response": disk_result,
            "action": "disk",
        }

    # ========================================================
    # 9. GPU INFORMATION
    # ========================================================

    gpu_result = gpu_from_command(lowered)

    if gpu_result:
        return {
            "response": gpu_result,
            "action": "gpu",
        }

    # ========================================================
    # 10. CPU INFORMATION
    # ========================================================

    cpu_result = cpu_from_command(lowered)

    if cpu_result:
        return {
            "response": cpu_result,
            "action": "cpu",
        }

    # ========================================================
    # 11. SYSTEM TEMPERATURE
    # ========================================================

    temps_result = system_temps_from_command(lowered)

    if temps_result:
        return {
            "response": temps_result,
            "action": "hardware",
        }

    # ========================================================
    # 12. WEATHER
    # ========================================================

    if "weather" in lowered:

        location_match = re.search(r"\bweather\s+(?:in|for|at)\s+(.+)$", lowered)
        if not location_match:
            return {
                "response": "Which city should I check the weather for?",
                "action": "clarification_required",
            }
        location = re.sub(r"\s+(?:today|tomorrow|now|tonight)$", "", location_match.group(1).strip(), flags=re.I).title()

        summary = get_weather_summary(location)

        return {
            "response": summary,
            "action": "weather",
        }

    # ========================================================
    # 13. RESTART
    # ========================================================

    if any(word in lowered for word in ("restart", "reboot", "shutdown", "shut down")):
        if not confirm_destructive:
            return {
                "response": "This system action can close open work. Confirm explicitly before I do it.",
                "action": "confirmation_required",
            }
        if "shutdown" in lowered or "shut down" in lowered:
            return {"response": shutdown(), "action": "shutdown"}
        return {
            "response": restart(),
            "action": "restart",
        }

    # ========================================================
    # 14. VOLUME
    # ========================================================

    if "volume" in lowered:
        return {
            "response": adjust_volume(lowered),
            "action": "volume",
        }

    # ========================================================
    # 15. BRIGHTNESS
    # ========================================================

    if "brightness" in lowered:
        return {
            "response": adjust_brightness(lowered),
            "action": "brightness",
        }

    # ========================================================
    # 16. SYSTEM COMMAND FALLBACK
    # ========================================================

    if not use_ai:

        fallback = execute_system_command(command)

        return {
            "response": fallback,
            "action": "system",
        }

    # ========================================================
    # 17. AI FALLBACK
    # ========================================================

    try:

        if services is not None:
            answer = services.chat(command, stream_cb=stream_cb)
        else:
            answer = ask_lisa(command)

    except Exception as exc:

        answer = (
            "I hit a snag reaching the AI service: "
            f"{exc}. Check your API keys in .env."
        )

    return {
        "response": answer,
        "action": "ai",
    }


# ============================================================
# SHUTDOWN CONFIRMATION
# ============================================================

def confirm_shutdown(
    confirmed: bool,
) -> dict:

    if confirmed:

        return {
            "response": "Shutting down now.",
            "action": "shutdown",
        }

    return {
        "response": "Shutdown cancelled.",
        "action": "cancel_shutdown",
    }
