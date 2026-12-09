"""Data contracts for the lab framework.

Step A scope: the per-direction spec (``spec.json``) and the status-card
header. Fold manifests and score-table validators are extended here in
Step B; the score-table column contract is already declared below so
direction authors can rely on it.
"""

from __future__ import annotations

import dataclasses
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from lab import VALID_STATUSES

# Direction directory names look like ``d02_bayes``.
ID_PATTERN = re.compile(r"^d\d{2}_[a-z0-9_]+$")

# Status header line inside a STATUS.md card, e.g. ``- **状态**: proposed``.
STATUS_LINE_RE = re.compile(r"\*\*状态\*\*[:：]\s*([a-z_]+)")

# --- Score-table contract (written by directions, consumed by lab.common.evaluate) ---
SCORE_COLUMNS_REQUIRED = ("Sample_ID", "Taxon", "Function", "score")
SCORE_COLUMNS_OPTIONAL = ("score_lo", "score_hi")
SAMPLE_LEVEL_TAXON = "*"  # Taxon value for sample-level-only methods (e.g. d06/d07)


@dataclasses.dataclass(frozen=True)
class DirectionSpec:
    """Machine-readable metadata for one candidate direction.

    Parsed from ``lab/<dir>/spec.json``; the ``id`` must equal the parent
    directory name so that killing a direction is a pure directory move.
    """

    id: str
    number: int
    title: str
    status: str
    proposal: str
    granularity: str
    deps: List[str]
    needs_gpu: bool
    weeks: str
    protocols: List[str]
    kill_trigger: str
    entrypoint: Optional[str] = None
    deps_note: str = ""

    @classmethod
    def from_dict(cls, raw: Dict[str, Any]) -> "DirectionSpec":
        """Build and validate a spec from a plain dict (decoded JSON)."""
        if not isinstance(raw, dict):
            raise ValueError("spec must be a JSON object")
        required = (
            "id",
            "number",
            "title",
            "status",
            "proposal",
            "granularity",
            "deps",
            "needs_gpu",
            "weeks",
            "protocols",
            "kill_trigger",
        )
        missing = [k for k in required if k not in raw]
        if missing:
            raise ValueError(f"missing required keys: {missing}")

        spec_id = raw["id"]
        if not isinstance(spec_id, str) or not ID_PATTERN.match(spec_id):
            raise ValueError(f"id must match {ID_PATTERN.pattern!r}, got {spec_id!r}")
        number = raw["number"]
        if not isinstance(number, int) or not 1 <= number <= 99:
            raise ValueError(f"number must be an int in [1, 99], got {number!r}")
        status = raw["status"]
        if status not in VALID_STATUSES:
            raise ValueError(f"status must be one of {VALID_STATUSES}, got {status!r}")
        for key in ("title", "proposal", "granularity", "kill_trigger"):
            if not isinstance(raw[key], str) or not raw[key].strip():
                raise ValueError(f"{key} must be a non-empty string")
        if not isinstance(raw["deps"], list) or not all(isinstance(d, str) for d in raw["deps"]):
            raise ValueError("deps must be a list of strings")
        if not isinstance(raw["needs_gpu"], bool):
            raise ValueError("needs_gpu must be a boolean")
        if not isinstance(raw["weeks"], str) or not raw["weeks"].strip():
            raise ValueError("weeks must be a non-empty string")
        protocols = raw["protocols"]
        if not isinstance(protocols, list) or not protocols or not all(
            isinstance(p, str) and p.strip() for p in protocols
        ):
            raise ValueError("protocols must be a non-empty list of non-empty strings")
        entrypoint = raw.get("entrypoint")
        if entrypoint is not None and not isinstance(entrypoint, str):
            raise ValueError("entrypoint must be a string or null")
        deps_note = raw.get("deps_note", "")
        if not isinstance(deps_note, str):
            raise ValueError("deps_note must be a string")

        return cls(
            id=spec_id,
            number=number,
            title=raw["title"],
            status=status,
            proposal=raw["proposal"],
            granularity=raw["granularity"],
            deps=list(raw["deps"]),
            needs_gpu=raw["needs_gpu"],
            weeks=raw["weeks"],
            protocols=[str(p) for p in protocols],
            kill_trigger=raw["kill_trigger"],
            entrypoint=entrypoint,
            deps_note=deps_note,
        )

    def to_dict(self) -> Dict[str, Any]:
        return dataclasses.asdict(self)

    def card_path(self, lab_root: Path) -> Path:
        return lab_root / self.id / "STATUS.md"

    def results_dir(self, lab_root: Path) -> Path:
        return lab_root / self.id / "results"


def load_spec(spec_path: Path) -> DirectionSpec:
    """Load and validate one ``spec.json``.

    Raises:
        ValueError: on invalid JSON, failed schema validation, or a spec
            whose ``id`` does not match its parent directory name.
    """
    try:
        raw = json.loads(spec_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"{spec_path}: invalid JSON ({exc})") from exc
    try:
        spec = DirectionSpec.from_dict(raw)
    except ValueError as exc:
        raise ValueError(f"{spec_path}: {exc}") from exc
    if spec_path.parent.name != spec.id:
        raise ValueError(
            f"{spec_path}: directory name {spec_path.parent.name!r} != spec id {spec.id!r}"
        )
    return spec


def parse_card_status(card_path: Path) -> str:
    """Extract the lifecycle status from a STATUS.md card header.

    Raises:
        ValueError: if the card has no recognizable status line.
    """
    text = card_path.read_text(encoding="utf-8")
    match = STATUS_LINE_RE.search(text)
    if not match:
        raise ValueError(f"{card_path}: no '- **状态**: <status>' header line found")
    status = match.group(1)
    if status not in VALID_STATUSES:
        raise ValueError(f"{card_path}: unknown status {status!r} (valid: {VALID_STATUSES})")
    return status
