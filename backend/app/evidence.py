"""Evidence artifact storage, Pillow element highlighting, redaction, and SHA-256 integrity."""
from __future__ import annotations

import hashlib
import io
import json
import shutil
import uuid
from pathlib import Path
from typing import Any, Optional

from PIL import Image, ImageDraw, ImageFilter

from .config import settings
from .db import add_artifact, get_artifact_record
from .security import ensure_within_dir, redact_text, validate_safe_id


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def annotate_and_redact_screenshot(
    raw_png: bytes,
    highlight_boxes: Optional[list[dict[str, float]]] = None,
    redact_boxes: Optional[list[dict[str, float]]] = None,
    badge_text: Optional[str] = None,
) -> bytes:
    """Apply optional privacy blur/redaction boxes and crisp evidence highlight callouts."""
    with Image.open(io.BytesIO(raw_png)) as img:
        base = img.convert("RGBA")
        width, height = base.size

        # 1. Privacy redaction: blur any form input regions if provided
        if redact_boxes:
            for box in redact_boxes:
                x1 = max(0, int(box.get("x", 0)))
                y1 = max(0, int(box.get("y", 0)))
                x2 = min(width, int(x1 + max(1, box.get("width", 0))))
                y2 = min(height, int(y1 + max(1, box.get("height", 0))))
                if x2 > x1 and y2 > y1:
                    region = base.crop((x1, y1, x2, y2)).filter(ImageFilter.GaussianBlur(radius=12))
                    base.paste(region, (x1, y1))

        # 2. Evidence element highlighting
        overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        if highlight_boxes:
            for box in highlight_boxes:
                color_hex = str(box.get("color", "teal"))
                if color_hex == "flag":
                    stroke = (220, 38, 38, 255)
                    fill = (220, 38, 38, 28)
                elif color_hex == "review":
                    stroke = (217, 119, 6, 255)
                    fill = (217, 119, 6, 28)
                else:
                    stroke = (13, 148, 136, 255)
                    fill = (13, 148, 136, 24)

                pad = 6
                x1 = max(2, int(box.get("x", 0)) - pad)
                y1 = max(2, int(box.get("y", 0)) - pad)
                x2 = min(width - 2, int(box.get("x", 0) + box.get("width", 0)) + pad)
                y2 = min(height - 2, int(box.get("y", 0) + box.get("height", 0)) + pad)
                if x2 > x1 and y2 > y1:
                    draw.rounded_rectangle((x1, y1, x2, y2), radius=8, fill=fill, outline=stroke, width=4)
                    label = box.get("label")
                    if label:
                        label_str = str(label)[:48]
                        tw = max(70, len(label_str) * 7 + 16)
                        ty1 = max(2, y1 - 26)
                        ty2 = ty1 + 22
                        draw.rounded_rectangle((x1, ty1, min(width - 2, x1 + tw), ty2), radius=5, fill=stroke)
                        draw.text((x1 + 8, ty1 + 5), label_str, fill=(255, 255, 255, 255))

        if badge_text:
            text_clean = str(badge_text)[:70]
            bw = max(140, len(text_clean) * 7 + 24)
            draw.rounded_rectangle((14, 14, min(width - 14, 14 + bw), 42), radius=6, fill=(11, 25, 44, 225))
            draw.text((26, 22), text_clean, fill=(255, 255, 255, 255))

        combined = Image.alpha_composite(base, overlay).convert("RGB")
        buf = io.BytesIO()
        combined.save(buf, format="PNG", optimize=True)
        return buf.getvalue()


def store_screenshot_artifact(
    run_id: str,
    label: str,
    session: str,
    raw_png: bytes,
    highlight_boxes: Optional[list[dict[str, float]]] = None,
    redact_boxes: Optional[list[dict[str, float]]] = None,
    badge_text: Optional[str] = None,
) -> dict[str, Any]:
    safe_run = validate_safe_id(run_id, "run_id")
    artifact_id = f"art_{uuid.uuid4().hex[:16]}"
    processed = annotate_and_redact_screenshot(
        raw_png,
        highlight_boxes=highlight_boxes,
        redact_boxes=redact_boxes,
        badge_text=badge_text,
    )
    rel_path = f"{safe_run}/{artifact_id}.png"
    full_path = ensure_within_dir(settings.artifacts_dir, settings.artifacts_dir / rel_path)
    full_path.parent.mkdir(parents=True, exist_ok=True)
    full_path.write_bytes(processed)

    sha = _sha256_bytes(processed)
    record = {
        "artifact_id": artifact_id,
        "run_id": safe_run,
        "type": "screenshot",
        "label": redact_text(label) or label,
        "session": session,
        "relative_path": rel_path,
        "mime_type": "image/png",
        "sha256": sha,
        "redacted": True,
    }
    add_artifact(record)
    return record


def store_json_artifact(run_id: str, label: str, payload: dict[str, Any]) -> dict[str, Any]:
    safe_run = validate_safe_id(run_id, "run_id")
    artifact_id = f"art_{uuid.uuid4().hex[:16]}"
    raw = json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")
    rel_path = f"{safe_run}/{artifact_id}.json"
    full_path = ensure_within_dir(settings.artifacts_dir, settings.artifacts_dir / rel_path)
    full_path.parent.mkdir(parents=True, exist_ok=True)
    full_path.write_bytes(raw)
    record = {
        "artifact_id": artifact_id,
        "run_id": safe_run,
        "type": "json_bundle",
        "label": label,
        "session": "summary",
        "relative_path": rel_path,
        "mime_type": "application/json",
        "sha256": _sha256_bytes(raw),
        "redacted": True,
    }
    add_artifact(record)
    return record


def resolve_artifact_file(artifact_id: str) -> Optional[tuple[Path, str, str]]:
    """Resolve an opaque artifact ID to a safe file path inside artifacts_dir."""
    safe_id = validate_safe_id(artifact_id, "artifact_id")
    rec = get_artifact_record(safe_id)
    if not rec:
        return None
    full_path = ensure_within_dir(settings.artifacts_dir, settings.artifacts_dir / rec["relative_path"])
    if not full_path.exists():
        return None
    return full_path, rec["mime_type"], rec["label"]


def delete_run_files(run_id: str, relative_paths: list[str]) -> None:
    safe_run = validate_safe_id(run_id, "run_id")
    for rel in relative_paths:
        try:
            full_path = ensure_within_dir(settings.artifacts_dir, settings.artifacts_dir / rel)
            if full_path.exists():
                full_path.unlink()
        except Exception:
            pass
    run_dir = settings.artifacts_dir / safe_run
    try:
        resolved = ensure_within_dir(settings.artifacts_dir, run_dir)
        if resolved.exists() and resolved.is_dir():
            shutil.rmtree(resolved, ignore_errors=True)
    except Exception:
        pass
