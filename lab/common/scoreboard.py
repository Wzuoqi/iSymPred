"""Cross-method scoreboard: lab/results/scoreboard.md.

Reads every ``*.metrics.json`` under ``lab/results/baselines/`` and
``lab/d*/results/`` for one protocol and renders the comparison table.
Never edited by hand.
"""

from __future__ import annotations

import datetime
import json
from pathlib import Path
from typing import Dict, List

from lab import LAB_ROOT, RESULTS_DIR

# Known-method footnotes: caveat text surfaced in the scoreboard so a
# silently degraded baseline is never mistaken for "the approach failed".
FOOTNOTES: Dict[str, str] = {
    "record_probabilistic": (
        "unmodified product code has a pre-existing defect "
        "(record_predictor_probabilistic.py:601-610): the per-function probability of the "
        "last taxon overwrites all others, so row-level scores are degenerate within a function"
    ),
    "pu_pretrained": (
        "trained on data containing every fold's test samples; shown as LEAKED reference "
        "only, excluded from best-baseline comparison"
    ),
    "record_predictor": (
        "keep-top-5 records per taxon (record_predictor.py:1286) truncates well-studied genera"
    ),
}

PRIMARY_COLUMNS = (
    ("row_average_precision", "Row AP"),
    ("row_auroc", "Row AUROC"),
    ("row_positive_scored_rate", "Row Pos Cov"),
    ("sample_auroc", "Sample AUROC"),
    ("sample_auprc", "Sample AUPRC"),
    ("sample_recall_at_5", "Sample R@5"),
)


def collect_metrics(protocol: str, lab_root: Path = LAB_ROOT) -> List[Dict]:
    """Gather all metrics.json payloads recorded for one protocol."""
    records: List[Dict] = []
    baseline_files = sorted((RESULTS_DIR / "baselines").glob("*__" + protocol + ".metrics.json"))
    for path in baseline_files:
        payload = json.loads(path.read_text(encoding="utf-8"))
        records.append({"kind": "baseline", "source": path, "payload": payload})
    for ddir in sorted(lab_root.glob("d*/results")):
        path = ddir / (protocol + ".metrics.json")
        if path.exists():
            payload = json.loads(path.read_text(encoding="utf-8"))
            records.append({"kind": "direction", "source": path, "payload": payload})
    return records


def _cell(payload: Dict, key: str) -> str:
    cell = payload.get("summary", {}).get(key)
    if not cell:
        return "—"
    return f"{cell['mean']:.3f}±{cell['std']:.3f}"


def render_scoreboard(records: List[Dict], protocol: str) -> str:
    if not records:
        return (
            f"# iSymPred Lab Scoreboard\n\n"
            f"Protocol `{protocol}`: no metrics.json found yet. "
            f"Run `python -m lab baselines` then `python -m lab eval -m all-baselines`.\n"
        )
    split_hashes = {r["payload"].get("split_hash", "?") for r in records}
    lines = [
        "# iSymPred Lab Scoreboard",
        "",
        f"Generated: {datetime.datetime.utcnow().isoformat(timespec='seconds')}Z | "
        f"Protocol: `{protocol}` | split_hash: `{sorted(split_hashes)[0] if len(split_hashes) == 1 else 'MISMATCH!'}`",
        "",
        "Mean ± std over folds. `Row Pos Cov` = share of positives that received any score "
        "(the ceiling for row-level recall). Unserved cells rank tied-last.",
        "",
        "## Primary Table",
        "",
        "| Method | Kind | Leakage | " + " | ".join(h for _, h in PRIMARY_COLUMNS) + " | No-Top5 Sample AUPRC |",
        "|--------|------|---------" + "|" * len(PRIMARY_COLUMNS) + "----------------------|",
    ]
    for record in records:
        payload = record["payload"]
        cells = " | ".join(_cell(payload, key) for key, _ in PRIMARY_COLUMNS)
        sens = payload.get("summary", {}).get("sensitivity_no_top5_mega.sample_auprc")
        sens_cell = f"{sens['mean']:.3f}±{sens['std']:.3f}" if sens else "—"
        lines.append(
            f"| `{payload['method']}` | {record['kind']} | {payload.get('leakage_status', '?')} "
            f"| {cells} | {sens_cell} |"
        )
    lines += ["", "## Per-Category Sample AUPRC (mean)", ""]
    header_cats: List[str] = []
    for record in records:
        for cat in record["payload"].get("summary", {}):
            if cat.startswith("by_category.") and cat.endswith(".sample_auprc"):
                header_cats.append(cat.split(".")[1])
    categories = sorted(set(header_cats))
    if categories:
        lines.append(
            "| Method | " + " | ".join(categories) + " |",
        )
        lines.append("|--------" + "|-------" * len(categories) + "|")
        for record in records:
            payload = record["payload"]
            cells = []
            for cat in categories:
                cell = payload.get("summary", {}).get(f"by_category.{cat}.sample_auprc")
                cells.append(f"{cell['mean']:.3f}" if cell else "—")
            lines.append(f"| `{payload['method']}` | " + " | ".join(cells) + " |")

    lines += ["", "## Footnotes", ""]
    for i, record in enumerate(records, start=1):
        method = record["payload"]["method"]
        note = FOOTNOTES.get(method) or record["payload"].get("leakage_notes")
        if note:
            lines.append(f"{i}. `{method}`: {note}")
    if not any(FOOTNOTES.get(r["payload"]["method"]) for r in records):
        lines.append("_（无）_")
    lines.append("")
    return "\n".join(lines)


def write_scoreboard(protocol: str, out_path: Path, lab_root: Path = LAB_ROOT) -> Path:
    records = collect_metrics(protocol, lab_root)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(render_scoreboard(records, protocol), encoding="utf-8")
    return out_path
