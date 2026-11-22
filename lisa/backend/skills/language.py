"""Normalize common English, Roman Telugu and Telugu-script commands."""
from __future__ import annotations
import re

ROMAN_TELUGU_MAP = {
    "open cheyyi": "open", "open chey": "open",
    "open cheyyandi": "open", "teruvu": "open",
    "close cheyyi": "close", "close chey": "close",
    "start cheyyi": "start", "start chey": "start",
    "launch cheyyi": "launch", "launch chey": "launch",
    "play cheyyi": "play", "play chey": "play",
    "search cheyyi": "search", "search chey": "search",
    "choodu": "open", "chudandi": "open",
    "naaku cheppu": "tell me", "entha undi": "what is",
    "entha": "how much", "ekkada": "where",
    "ivala": "today", "repu": "tomorrow",
    "message pampu": "send message", "pampu": "send",
}
TELUGU_COMMAND_MAP = {
    "తెరువు": "open", "తెరవండి": "open",
    "మూసివేయి": "close", "మూసేయి": "close",
    "ప్రారంభించు": "start", "వెతుకు": "search",
    "వెతకండి": "search", "చూపించు": "show",
    "చెప్పు": "tell me",
}

def _clean_spaces(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip())

def normalize_bilingual(text: str) -> str:
    if not text:
        return ""
    result = _clean_spaces(str(text))
    changed = False
    for src, dst in sorted(TELUGU_COMMAND_MAP.items(), key=lambda x: len(x[0]), reverse=True):
        if src in result:
            result = result.replace(src, dst)
            changed = True
    lowered = result.lower()
    for src, dst in sorted(ROMAN_TELUGU_MAP.items(), key=lambda x: len(x[0]), reverse=True):
        replacement = re.sub(rf"\b{re.escape(src)}\b", dst, lowered)
        if replacement != lowered:
            lowered = replacement
            changed = True
    # In natural Roman Telugu, the action commonly trails its object:
    # "YouTube open cheyyi" -> "open youtube".
    trailing_action = re.match(r"^(.+?)\s+(open|close|play|search|start)$", lowered)
    if trailing_action:
        lowered = f"{trailing_action.group(2)} {trailing_action.group(1)}"
        changed = True
    # Keep the speaker's original casing when no translation was needed, so
    # stored memories and task text read naturally.
    return _clean_spaces(lowered if changed else result)
