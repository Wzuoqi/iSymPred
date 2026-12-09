"""Scaffolding for new candidate directions (``python -m lab new``).

Copies ``lab/_template/`` into ``lab/<id>/`` and fills the placeholders.
Kept separate from the CLI so tests can call it against a tmp root.
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import List, Optional

from lab import TEMPLATE_DIR, VALID_STATUSES
from lab.common.contracts import ID_PATTERN

_STATUS_PLACEHOLDERS = ("__ID__", "__NUMBER__", "__TITLE__", "__PROPOSAL__", "__DATE__")


def create_direction(
    lab_root: Path,
    dir_id: str,
    title: str,
    proposal: str = "",
    deps: Optional[List[str]] = None,
    needs_gpu: bool = False,
    weeks: str = "TBD",
    granularity: str = "taxon_function",
    protocols: Optional[List[str]] = None,
    template_dir: Path = TEMPLATE_DIR,
) -> Path:
    """Create ``lab_root/<dir_id>/`` from the template and return its path.

    Raises:
        ValueError: if ``dir_id`` is malformed, the target exists, or the
            template directory is missing.
    """
    if not ID_PATTERN.match(dir_id):
        raise ValueError(f"direction id must match {ID_PATTERN.pattern!r}, got {dir_id!r}")
    dest = lab_root / dir_id
    if dest.exists():
        raise ValueError(f"target already exists: {dest}")
    if not template_dir.is_dir():
        raise ValueError(f"template directory not found: {template_dir}")

    number = int(dir_id[1:3])
    replacements = {
        "__ID__": dir_id,
        "__NUMBER__": str(number),
        "__TITLE__": title,
        "__PROPOSAL__": proposal or "（提案文档路径，可留空）",
        "__DATE__": _today(),
        "__DEPS_JSON__": json.dumps(deps or [], ensure_ascii=False),
        "__GPU__": "true" if needs_gpu else "false",
        "__WEEKS__": weeks,
        "__GRANULARITY__": granularity,
        "__PROTOCOLS_JSON__": json.dumps(protocols or ["doi_blocked_v1"], ensure_ascii=False),
    }

    shutil.copytree(template_dir, dest)
    for rel in ("STATUS.md", "README.md"):
        p = dest / rel
        text = p.read_text(encoding="utf-8")
        for key, val in replacements.items():
            text = text.replace(key, val)
        p.write_text(text, encoding="utf-8")

    spec_path = dest / "spec.json"
    spec_text = spec_path.read_text(encoding="utf-8")
    for key, val in replacements.items():
        spec_text = spec_text.replace(key, val)
    raw = json.loads(spec_text)  # validate the substitution produced valid JSON
    raw["number"] = number
    raw["needs_gpu"] = needs_gpu
    spec_path.write_text(
        json.dumps(raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return dest


def _today() -> str:
    import datetime

    return datetime.date.today().isoformat()


__all__ = ["create_direction", "_STATUS_PLACEHOLDERS", "VALID_STATUSES"]
