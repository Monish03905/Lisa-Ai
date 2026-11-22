"""Browser, website, web-search, and YouTube helpers for Lisa."""

from __future__ import annotations

import re
import time
import webbrowser
from pathlib import Path
from urllib.parse import quote_plus

# Playwright is optional. Lisa can still fall back to normal browser
# navigation if Playwright/browser binaries are unavailable.
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None


# ============================================================
# WEBSITE ALIASES
# ============================================================

SITE_ALIASES: dict[str, str] = {
    "google": "https://www.google.com",
    "youtube": "https://www.youtube.com",
    "gmail": "https://mail.google.com",
    "github": "https://github.com",
    "stackoverflow": "https://stackoverflow.com",
    "stack overflow": "https://stackoverflow.com",
    "reddit": "https://www.reddit.com",
    "twitter": "https://twitter.com",
    "x": "https://x.com",
    "facebook": "https://www.facebook.com",
    "instagram": "https://www.instagram.com",
    "linkedin": "https://www.linkedin.com",
    "whatsapp web": "https://web.whatsapp.com",
    "whatsapp": "https://web.whatsapp.com",
    "netflix": "https://www.netflix.com",
    "amazon": "https://www.amazon.com",
    "spotify": "https://open.spotify.com",
    "chatgpt": "https://chatgpt.com",
    "openai": "https://openai.com",
    "wikipedia": "https://www.wikipedia.org",
    "outlook": "https://outlook.live.com",
    "microsoft": "https://www.microsoft.com",
    "notion": "https://www.notion.so",
    "you tube": "https://www.youtube.com",
    "git hub": "https://github.com",
    "stack over flow": "https://stackoverflow.com",
    "google mail": "https://mail.google.com",
}


# ============================================================
# NORMALIZATION
# ============================================================

def _normalize_target(raw: str) -> str:
    return re.sub(
        r"\s+",
        " ",
        str(raw).strip().lower(),
    )


def _match_alias(cleaned: str) -> str | None:
    if cleaned in SITE_ALIASES:
        return SITE_ALIASES[cleaned]

    for alias, url in SITE_ALIASES.items():
        if (
            cleaned == alias
            or cleaned.endswith(f" {alias}")
            or cleaned.startswith(f"{alias} ")
        ):
            return url

    compact = cleaned.replace(" ", "")

    if len(compact) >= 4:
        for alias, url in SITE_ALIASES.items():
            if compact == alias.replace(" ", ""):
                return url

    return None


# ============================================================
# URL RESOLUTION
# ============================================================

def resolve_url(target: str) -> str:
    """Turn a spoken site name or URL into a browser-ready URL."""

    cleaned = _normalize_target(target)

    if not cleaned:
        raise ValueError("No website specified.")

    matched = _match_alias(cleaned)

    if matched:
        return matched

    if cleaned.startswith("http://") or cleaned.startswith("https://"):
        return cleaned

    # domain.tld / www.domain.tld
    if re.match(
        r"^[\w.-]+\.[a-z]{2,}(/.*)?$",
        cleaned,
        re.IGNORECASE,
    ):
        return (
            cleaned
            if cleaned.startswith("http")
            else f"https://{cleaned}"
        )

    # Simple bare name fallback
    slug = re.sub(
        r"[^a-z0-9.-]",
        "",
        cleaned.replace(" ", ""),
    )

    if slug:
        return f"https://www.{slug}.com"

    raise ValueError(
        f"Could not resolve website: {target}"
    )


# ============================================================
# WEBSITE OPENING
# ============================================================

def open_website(target: str) -> str:
    url = resolve_url(target)

    webbrowser.open(
        url,
        new=2,
    )

    display = target.strip() or url

    return f"Opening {display}."


def open_website_result(target: str) -> dict:
    url = resolve_url(target)

    webbrowser.open(
        url,
        new=2,
    )

    display = target.strip() or url

    return {
        "message": f"Opening {display}.",
        "url": url,
    }


# ============================================================
# WEBSITE COMMAND PARSER
# ============================================================

def open_website_from_command(command: str) -> str | None:
    """
    Parse commands such as:

        open youtube
        go to github
        launch google
        visit stack overflow
        navigate to notion
    """

    lowered = command.lower().strip()

    patterns = [
        (
            r"^(?:please\s+)?"
            r"(?:open|launch|start|go to|goto|visit|navigate to|browse|load)"
            r"\s+(?:the\s+)?"
            r"(?:website\s+|site\s+|page\s+)?"
            r"(.+)$"
        ),
        (
            r"^(?:please\s+)?"
            r"(?:take me to|show me|pull up)\s+(.+)$"
        ),
        (
            r"^(?:please\s+)?"
            r"(.+)\s+(?:website|site|page)$"
        ),
    ]

    for pattern in patterns:

        match = re.match(
            pattern,
            lowered,
        )

        if not match:
            continue

        target = match.group(1).strip()

        target = re.sub(
            r"\s+(please|for me)$",
            "",
            target,
        )

        if not target:
            continue

        try:
            result = open_website_result(target)
            return result["message"]

        except Exception:
            # Don't crash Lisa when the target isn't actually a website.
            return None

    return None


def parse_open_website_command(command: str) -> dict | None:
    """
    Same parser as open_website_from_command(), but returns:

        {
            "message": "...",
            "url": "..."
        }

    for API clients.
    """

    lowered = command.lower().strip()

    patterns = [
        (
            r"^(?:please\s+)?"
            r"(?:open|launch|start|go to|goto|visit|navigate to|browse|load)"
            r"\s+(?:the\s+)?"
            r"(?:website\s+|site\s+|page\s+)?"
            r"(.+)$"
        ),
        (
            r"^(?:please\s+)?"
            r"(?:take me to|show me|pull up)\s+(.+)$"
        ),
        (
            r"^(?:please\s+)?"
            r"(.+)\s+(?:website|site|page)$"
        ),
    ]

    for pattern in patterns:

        match = re.match(
            pattern,
            lowered,
        )

        if not match:
            continue

        target = match.group(1).strip()

        target = re.sub(
            r"\s+(please|for me)$",
            "",
            target,
        )

        if not target:
            continue

        try:
            return open_website_result(target)

        except Exception:
            return None

    return None


# ============================================================
# GOOGLE SEARCH
# ============================================================

def web_search_query(query: str) -> str:
    if not query.strip():
        return "What should I search for?"

    url = (
        "https://www.google.com/search?q="
        + quote_plus(query.strip())
    )

    webbrowser.open(
        url,
        new=2,
    )

    return (
        f"Searching Google for "
        f"{query.strip()}."
    )


def web_search_from_command(command: str) -> str | None:
    lowered = command.lower().strip()

    prefixes = (
        "search for ",
        "search ",
        "google ",
        "look up ",
        "find ",
    )

    for prefix in prefixes:

        if lowered.startswith(prefix):

            query = command[len(prefix):].strip()

            if query:
                return web_search_query(query)

    if "search for" in lowered:

        query = lowered.split(
            "search for",
            1,
        )[1].strip()

        if query:
            return web_search_query(query)

    return None


# ============================================================
# YOUTUBE COMMAND PARSER
# ============================================================

def _extract_youtube_query(command: str) -> str | None:
    """
    Recognize commands such as:

        play believer on youtube
        play believer youtube
        youtube play believer
        youtube search believer
        search youtube believer
    """

    text = command.strip()

    patterns = [
        r"^\s*play\s+(.+?)\s+(?:on|in)\s+youtube\s*$",
        r"^\s*play\s+(.+?)\s+youtube\s*$",
        r"^\s*youtube\s+(?:play|search)\s+(.+?)\s*$",
        r"^\s*search\s+youtube\s+(.+?)\s*$",
        r"^\s*play\s+(.+?)\s*$",
    ]

    for pattern in patterns:

        match = re.match(
            pattern,
            text,
            flags=re.IGNORECASE,
        )

        if not match:
            continue

        query = match.group(1).strip()

        if query:
            # For the generic "play X" pattern, we only want
            # to treat it as YouTube when the command contains
            # enough YouTube context.
            if pattern == patterns[-1]:
                if "youtube" not in text.lower():
                    return None

            return query

    return None


def _youtube_fallback(query: str) -> str:
    """
    Guaranteed fallback if Playwright cannot be used.

    Opens the YouTube search page in the default browser.
    """

    url = (
        "https://www.youtube.com/results?search_query="
        + quote_plus(query)
    )

    webbrowser.open(
        url,
        new=2,
    )

    return (
        f"I opened YouTube search for "
        f"{query}."
    )


def play_youtube_from_command(command: str) -> str | None:
    """
    Search YouTube and attempt to play the first matching video.

    Playwright is used when available. Otherwise Lisa falls back
    to the normal browser.
    """

    query = _extract_youtube_query(command)

    if not query:
        return None

    # --------------------------------------------------------
    # Playwright unavailable
    # --------------------------------------------------------

    if sync_playwright is None:
        return _youtube_fallback(query)

    profile_dir = (
        Path(__file__).resolve().parents[2]
        / "data"
        / "youtube_profile"
    )

    profile_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    youtube_url = (
        "https://www.youtube.com/results?search_query="
        + quote_plus(query)
    )

    try:

        with sync_playwright() as p:

            # Prefer installed Chrome.
            try:
                context = p.chromium.launch_persistent_context(
                    str(profile_dir),
                    channel="chrome",
                    headless=False,
                )

            except Exception:

                # Fall back to bundled Chromium.
                context = p.chromium.launch_persistent_context(
                    str(profile_dir),
                    headless=False,
                )

            page = (
                context.pages[0]
                if context.pages
                else context.new_page()
            )

            page.goto(
                youtube_url,
                wait_until="domcontentloaded",
                timeout=20000,
            )

            time.sleep(2)

            # Try to click the first video result.
            selectors = [
                "ytd-video-renderer a#video-title",
                "a#video-title",
                "ytd-rich-item-renderer a#video-title-link",
                "ytd-video-renderer h3 a",
            ]

            clicked = False

            for selector in selectors:

                try:

                    locator = page.locator(selector)

                    if locator.count() > 0:

                        locator.first.click(
                            timeout=5000
                        )

                        clicked = True

                        break

                except Exception:
                    continue

            if clicked:

                time.sleep(1)

                # Keep the browser open so the video can play.
                return (
                    f"Playing {query} on YouTube."
                )

            # Couldn't find a clickable result.
            # Keep the search results open.
            return (
                f"I opened YouTube search for "
                f"{query}."
            )

    except Exception:
        return _youtube_fallback(query)