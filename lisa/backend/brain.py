"""
Lisa AI brain.

Supports:
- Gemini
- OpenAI
- Claude

Gemini is the default provider.
"""

from __future__ import annotations

import requests

from config import (
    AI_PROVIDER,
    CLAUDE_API_KEY,
    GEMINI_MODEL,
    GOOGLE_API_KEY,
    LISA_PROMPT,
    OPENAI_API_KEY,
)


MODEL_OPENAI = "gpt-4o-mini"
MODEL_CLAUDE = "claude-sonnet-4-20250514"


def ask_lisa(query: str) -> str:
    """Use the selected provider first, then fail over to configured providers."""
    configured = {
        "gemini": bool(GOOGLE_API_KEY),
        "openai": bool(OPENAI_API_KEY),
        "claude": bool(CLAUDE_API_KEY),
    }
    if not any(configured.values()):
        raise RuntimeError(
            "No AI provider configured. Set GOOGLE_API_KEY, OPENAI_API_KEY, "
            "or CLAUDE_API_KEY in lisa/.env."
        )

    handlers = {
        "gemini": _ask_gemini,
        "openai": _ask_openai,
        "claude": _ask_claude,
    }
    preferred = (AI_PROVIDER or "gemini").strip().lower()
    order = [preferred] if preferred in handlers else []
    order.extend(name for name in ("gemini", "openai", "claude") if name not in order)
    failures = []
    for name in order:
        if not configured[name]:
            continue
        try:
            return handlers[name](query)
        except Exception as exc:
            # Preserve the first provider's failure only as brief diagnostics;
            # never include request headers or credential values.
            failures.append(f"{name}: {type(exc).__name__}: {str(exc)[:240]}")

    raise RuntimeError("All configured AI providers failed. " + " | ".join(failures))


# Backward-compatible alias
ask_jarvis = ask_lisa


# ============================================================
# GEMINI
# ============================================================

def _ask_gemini(query: str) -> str:

    if not GOOGLE_API_KEY:
        raise RuntimeError(
            "GOOGLE_API_KEY is not configured."
        )

    model = (
        GEMINI_MODEL or "gemini-2.5-flash"
    ).strip()

    if model.startswith("models/"):
        model = model[7:]

    url = (
        "https://generativelanguage.googleapis.com/"
        f"v1beta/models/{model}:generateContent"
    )

    headers = {
        "x-goog-api-key": GOOGLE_API_KEY,
        "Content-Type": "application/json",
    }

    payload = {
        "contents": [
            {
                "parts": [
                    {
                        "text": (
                            f"{LISA_PROMPT}\n\n"
                            f"User: {query}"
                        )
                    }
                ]
            }
        ],
        "generationConfig": {
            "temperature": 0.7,
            "maxOutputTokens": 512,
        },
    }

    response = requests.post(
        url,
        headers=headers,
        json=payload,
        timeout=45,
    )

    if not response.ok:

        try:
            data = response.json()

            message = (
                data
                .get("error", {})
                .get("message")
            )

        except Exception:
            message = None

        if not message:
            message = response.text[:500]

        raise RuntimeError(
            f"Gemini API error "
            f"{response.status_code}: "
            f"{message}"
        )

    data = response.json()

    candidates = (
        data.get("candidates")
        or []
    )

    if not candidates:
        return (
            "I could not generate "
            "a response right now."
        )

    parts = (
        candidates[0]
        .get("content", {})
        .get("parts", [])
    )

    text = "".join(
        part.get("text", "")
        for part in parts
        if isinstance(part, dict)
    ).strip()

    return (
        text
        or "Gemini returned an empty response."
    )


# ============================================================
# OPENAI
# ============================================================

def _ask_openai(query: str) -> str:

    from openai import OpenAI

    client = OpenAI(
        api_key=OPENAI_API_KEY
    )

    response = client.chat.completions.create(
        model=MODEL_OPENAI,
        messages=[
            {
                "role": "system",
                "content": LISA_PROMPT,
            },
            {
                "role": "user",
                "content": query,
            },
        ],
        temperature=0.6,
        max_tokens=450,
    )

    return (
        response
        .choices[0]
        .message
        .content
        .strip()
    )


# ============================================================
# CLAUDE
# ============================================================

def _ask_claude(query: str) -> str:

    payload = {
        "model": MODEL_CLAUDE,
        "max_tokens": 450,
        "system": LISA_PROMPT,
        "messages": [
            {
                "role": "user",
                "content": query,
            }
        ],
    }

    headers = {
        "x-api-key": CLAUDE_API_KEY,
        "anthropic-version": "2023-06-01",
        "Content-Type": "application/json",
    }

    response = requests.post(
        "https://api.anthropic.com/v1/messages",
        headers=headers,
        json=payload,
        timeout=45,
    )

    response.raise_for_status()

    data = response.json()

    blocks = (
        data.get("content")
        or []
    )

    return "".join(
        block.get("text", "")
        for block in blocks
        if block.get("type") == "text"
    ).strip()
