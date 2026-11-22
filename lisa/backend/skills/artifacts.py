"""Generate local image, presentation, and simple 3D blockout artifacts."""
from __future__ import annotations

import base64
import json
import os
import re
from datetime import datetime
from pathlib import Path

import requests

from config import GEMINI_MODEL, GOOGLE_API_KEY

OUT = Path.home() / "LisaProjects" / "Generated"


def _json_from_gemini(prompt: str) -> dict:
    if not GOOGLE_API_KEY:
        raise RuntimeError("Generation needs GOOGLE_API_KEY in lisa/.env.")
    response = requests.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent",
        headers={"x-goog-api-key": GOOGLE_API_KEY},
        json={
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.3},
        },
        timeout=90,
    )
    response.raise_for_status()
    parts = response.json()["candidates"][0]["content"]["parts"]
    return json.loads("".join(part.get("text", "") for part in parts))


def _name(prefix: str, suffix: str) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    return OUT / f"{prefix}-{stamp}{suffix}"


def generate_image(description: str) -> str:
    if not GOOGLE_API_KEY:
        raise RuntimeError("Image generation needs GOOGLE_API_KEY in lisa/.env.")
    response = requests.post(
        "https://generativelanguage.googleapis.com/v1beta/interactions",
        headers={"x-goog-api-key": GOOGLE_API_KEY, "Content-Type": "application/json"},
        json={
            "model": "gemini-3.1-flash-image",
            "input": description,
            "response_format": {"type": "image", "aspect_ratio": "16:9"},
        },
        timeout=180,
    )
    response.raise_for_status()
    image = response.json().get("output_image")
    if not isinstance(image, dict) or not image.get("data"):
        raise RuntimeError("The image service returned no image. Check API access and model availability.")
    mime = str(image.get("mime_type", "image/png")).lower()
    suffix = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}.get(mime)
    if not suffix:
        raise RuntimeError(f"Unsupported generated image format: {mime}")
    path = _name("image", suffix)
    path.write_bytes(base64.b64decode(image["data"], validate=True))
    try:
        os.startfile(str(path))
    except (AttributeError, OSError):
        pass
    return f"Generated the image and saved it to {path}."


def create_presentation(topic: str) -> str:
    try:
        from pptx import Presentation
        from pptx.dml.color import RGBColor
        from pptx.util import Inches, Pt
    except ImportError as exc:
        raise RuntimeError("Presentation support is missing; run install.cmd again.") from exc
    data = _json_from_gemini(
        "Create a concise, accurate 6-slide presentation outline. Return JSON only: "
        '{"title":"...","slides":[{"title":"...","bullets":["..."]}]}. '
        "Use 3-5 short factual bullets per slide, no fabricated citations. Topic: " + topic
    )
    slides = data.get("slides")
    if not isinstance(slides, list) or not 2 <= len(slides) <= 12:
        raise ValueError("The presentation outline was invalid.")
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    title_slide = prs.slides.add_slide(prs.slide_layouts[0])
    title_slide.shapes.title.text = str(data.get("title") or topic)[:180]
    title_slide.placeholders[1].text = "Created with Lisa"
    for item in slides:
        if not isinstance(item, dict) or not isinstance(item.get("bullets"), list):
            raise ValueError("The presentation contains an invalid slide.")
        slide = prs.slides.add_slide(prs.slide_layouts[1])
        slide.shapes.title.text = str(item.get("title", ""))[:180]
        frame = slide.placeholders[1].text_frame
        frame.clear()
        for index, bullet in enumerate(item["bullets"][:6]):
            paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
            paragraph.text = str(bullet)[:400]
            paragraph.level = 0
            paragraph.font.size = Pt(22)
            paragraph.font.color.rgb = RGBColor(33, 54, 76)
    path = _name("presentation", ".pptx")
    prs.save(path)
    try:
        os.startfile(str(path))
    except (AttributeError, OSError):
        pass
    return f"Created a {len(slides) + 1}-slide presentation at {path}. Review its facts before presenting."


def create_3d_blockout(description: str) -> str:
    try:
        import trimesh
    except ImportError as exc:
        raise RuntimeError("3D export support is missing; run install.cmd again.") from exc
    data = _json_from_gemini(
        "Translate this object into a simple 3D blockout made only from primitives. "
        "Return JSON only: {\"parts\":[{\"shape\":\"box|sphere|cylinder|cone|torus\","
        "\"size\":[x,y,z],\"position\":[x,y,z],\"color\":\"#RRGGBB\"}]}. "
        "Use 2-20 parts, dimensions from 0.05 to 10, positions from -10 to 10. "
        "Topic: " + description
    )
    parts = data.get("parts")
    if not isinstance(parts, list) or not 1 <= len(parts) <= 20:
        raise ValueError("The 3D blockout description was invalid.")
    scene = trimesh.Scene()
    for item in parts:
        if not isinstance(item, dict):
            raise ValueError("Invalid 3D part.")
        shape = item.get("shape")
        size = item.get("size", [1, 1, 1])
        position = item.get("position", [0, 0, 0])
        if shape not in {"box", "sphere", "cylinder", "cone", "torus"}:
            raise ValueError("Unsupported 3D primitive.")
        if len(size) != 3 or len(position) != 3 or any(not isinstance(v, (int, float)) for v in size + position):
            raise ValueError("Invalid primitive dimensions or position.")
        size = [max(0.05, min(10.0, float(v))) for v in size]
        position = [max(-10.0, min(10.0, float(v))) for v in position]
        if shape == "box":
            mesh = trimesh.creation.box(extents=size)
        elif shape == "sphere":
            mesh = trimesh.creation.icosphere(subdivisions=2, radius=max(size) / 2)
        elif shape == "cylinder":
            mesh = trimesh.creation.cylinder(radius=max(size[0], size[1]) / 2, height=size[2])
        elif shape == "cone":
            mesh = trimesh.creation.cone(radius=max(size[0], size[1]) / 2, height=size[2])
        else:
            mesh = trimesh.creation.torus(major_radius=max(size[0], size[1]) / 2, minor_radius=max(0.05, size[2] / 6))
        color = str(item.get("color", "#56bdc8"))
        if re.fullmatch(r"#[0-9a-fA-F]{6}", color):
            rgba = [int(color[i:i + 2], 16) for i in (1, 3, 5)] + [255]
            mesh.visual.face_colors = rgba
        mesh.apply_translation(position)
        scene.add_geometry(mesh)
    path = _name("model", ".glb")
    scene.export(path)
    try:
        os.startfile(str(path))
    except (AttributeError, OSError):
        pass
    return f"Created a primitive 3D blockout at {path}. This is a starting model, not a finished sculpt."


def artifact_from_command(command: str) -> str | None:
    rules = (
        (r"^(?:generate|make|create) (?:an? )?image\s+(?:of\s+)?(.+)$", generate_image),
        (r"^(?:make|create|build) (?:a )?(?:powerpoint|ppt|presentation)(?: about| on| for)?\s+(.+)$", create_presentation),
        (r"^(?:design|create|make|generate) (?:a )?(?:3d|three dimensional) (?:model|design)(?: of)?\s+(.+)$", create_3d_blockout),
    )
    for pattern, function in rules:
        match = re.match(pattern, command.strip(), re.IGNORECASE)
        if match:
            return function(match.group(1).strip())
    return None
