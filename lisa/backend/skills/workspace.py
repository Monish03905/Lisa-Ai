"""Safe local project discovery and AI-assisted scaffolding."""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import requests

from config import GEMINI_MODEL, GOOGLE_API_KEY

PROJECTS_HOME = Path.home() / "LisaProjects"
MAX_FILES = 30
MAX_FILE_BYTES = 80_000


def _safe_name(name: str) -> str:
    name = re.sub(r"[^A-Za-z0-9 _.-]", "", name).strip(" .")
    if not name or name in {".", ".."}:
        raise ValueError("Please give the project a simple name.")
    return name[:64]


def _candidate_roots() -> list[Path]:
    home = Path.home()
    return [
        PROJECTS_HOME,
        home / "Documents" / "Projects",
        home / "Documents",
        home / "Desktop",
        home / "OneDrive" / "Desktop",
    ]


def open_project(target: str) -> str:
    raw = os.path.expandvars(os.path.expanduser(target.strip().strip('"')))
    direct = Path(raw)
    candidates = [direct] if direct.is_absolute() else [root / raw for root in _candidate_roots()]
    found = next((p.resolve() for p in candidates if p.exists() and p.is_dir()), None)
    if found is None:
        return f"I couldn't find the project folder '{target}'. Try its folder name or full path."
    try:
        os.startfile(str(found))  # Windows Explorer
    except (AttributeError, OSError) as exc:
        return f"Found {found}, but couldn't open it: {exc}"
    return f"Opened project folder {found.name}."


def _ask_for_files(description: str) -> list[dict[str, str]]:
    if not GOOGLE_API_KEY:
        raise RuntimeError("Project generation needs GOOGLE_API_KEY in lisa/.env.")
    prompt = (
        "Create a small, runnable starter project from this request. Return ONLY valid JSON "
        'with schema {"files":[{"path":"relative/path","content":"text"}]}. '
        "Include a README and minimal useful source files. Do not include binary files, "
        "secrets, absolute paths, scripts that install software, or commands to execute. "
        f"Limit to {MAX_FILES} files and 80 KB each. Request: {description}"
    )
    response = requests.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent",
        headers={"x-goog-api-key": GOOGLE_API_KEY},
        json={
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.25},
        },
        timeout=90,
    )
    response.raise_for_status()
    data = response.json()
    text = data["candidates"][0]["content"]["parts"][0]["text"]
    result = json.loads(text)
    files = result.get("files")
    if not isinstance(files, list) or not files or len(files) > MAX_FILES:
        raise ValueError("The model returned an invalid project file list.")
    return files


def create_project(name: str, description: str) -> str:
    folder = _safe_name(name)
    files = _ask_for_files(description)
    destination = (PROJECTS_HOME / folder).resolve()
    if destination.exists():
        raise FileExistsError(f"{destination} already exists; choose another project name.")
    if not destination.is_relative_to(PROJECTS_HOME.resolve()):
        raise ValueError("Project path escaped the LisaProjects directory.")
    # Validate every generated path before writing any generated content.
    validated: list[tuple[Path, str]] = []
    for item in files:
        if not isinstance(item, dict) or not isinstance(item.get("path"), str) or not isinstance(item.get("content"), str):
            raise ValueError("The model returned an invalid file entry.")
        relative = Path(item["path"])
        if relative.is_absolute() or not relative.parts or ".." in relative.parts or len(item["content"].encode("utf-8")) > MAX_FILE_BYTES:
            raise ValueError("The model returned an unsafe or oversized path/file.")
        path = (destination / relative).resolve()
        if not path.is_relative_to(destination):
            raise ValueError("A generated path escaped the project folder.")
        validated.append((path, item["content"]))
    PROJECTS_HOME.mkdir(parents=True, exist_ok=True)
    destination.mkdir()
    try:
        for path, content in validated:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
    except Exception:
        # Keep partial output for inspection; never auto-run model-generated code.
        raise
    try:
        os.startfile(str(destination))
    except (AttributeError, OSError):
        pass
    return f"Created {len(validated)} starter files in {destination}. I did not run the generated code."


def project_from_command(command: str) -> str | None:
    match = re.match(r"^(?:open|show) project\s+(.+)$", command.strip(), re.I)
    if match:
        return open_project(match.group(1))
    match = re.match(r"^(?:create|build|start) project\s+(.+)$", command.strip(), re.I)
    if not match:
        return None
    specification = match.group(1).strip()
    if " for " in specification.lower():
        index = specification.lower().index(" for ")
        name, description = specification[:index].strip(), specification[index + 5:].strip()
    else:
        name, description = specification, f"A simple starter project named {specification}"
    return create_project(name, description)
