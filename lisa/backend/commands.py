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


# ============================================================
# TEXT NORMALIZATION
# ============================================================

def _normalize_input(text: str) -> str:
    """
    Clean speech-recognition output while preserving
    Unicode characters for English/Telugu/Roman Telugu.
    """

    cleaned = re.sub(
        r"[^\w\s.\-/\\,:?'%+]",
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
    Remove wake-word phrases before processing the command.
    """

    lowered = _normalize_input(text).lower()

    wake_phrases = (
        "hey lisa",
        "ok lisa",
        "okay lisa",
        "hello lisa",
        "hi lisa",
        "lisa",
        "assistant",
    )

    for phrase in wake_phrases:
        lowered = lowered.replace(
            phrase,
            " ",
        )

    return re.sub(
        r"\s+",
        " ",
        lowered,
    ).strip()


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
# MAIN COMMAND PROCESSOR
# ============================================================

def process_command(
    raw: str,
    *,
    use_ai: bool = True,
    confirm_destructive: bool = False,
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
    9. AI fallback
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
