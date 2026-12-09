"""Score tables x fold manifests -> metrics.json.

Contract enforcement lives here: a score table that names an unknown
function, scores a sample outside the fold's test set, or carries
duplicate keys fails loudly — silent mis-scoring is the one thing a
shared scoreboard must never do.
"""

from __future__ import annotations

import dataclasses
import datetime
import json
import logging
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from lab import DATA_LAB_ROOT, LAB_ROOT, RESULTS_DIR
from lab.common import metrics as metrics_mod
from lab.common.assets import build_sample_index, load_labels, AssetPaths
from lab.common.contracts import SCORE_COLUMNS_OPTIONAL, SCORE_COLUMNS_REQUIRED, SAMPLE_LEVEL_TAXON
from lab.common.splits import PROTOCOL_DCI, load_fold, load_manifest
from lab.common.universe import (
    FoldGroundTruth,
    build_fold_ground_truth,
    load_or_build_sample_genera,
)
from lab.common.baselines import taxon_to_canonical_genus

logger = logging.getLogger(__name__)


@dataclasses.dataclass
class EvalContext:
    """Everything needed to turn score tables into metrics.json."""

    splits_dir: Path
    protocol: str
    k_folds: int
    split_hash: str
    function_universe: List[str]
    category_map: Dict[str, str]
    sample_genera: Dict[str, List[str]]
    labels_evaluable: pd.DataFrame  # prior labels restricted to evaluable samples
    min_abundance: int = 0

    @classmethod
    def build(cls, splits_dir: Path, asset_paths: AssetPaths, repo_root: Path) -> "EvalContext":
        manifest = json.loads((splits_dir / "manifest.json").read_text(encoding="utf-8"))
        from lab.common.assets import (
            build_category_map,
            build_function_universe,
            load_function_tag,
            load_record_db,
        )

        record_db = load_record_db(asset_paths.record_db)
        function_tag = load_function_tag(asset_paths.function_tag)
        universe = build_function_universe(record_db)
        category_map = build_category_map(function_tag, universe)
        sample_index = build_sample_index(asset_paths.standardized_dirs)
        cache_path = repo_root / "data" / "lab" / "cache" / "sample_genera.json.gz"
        sample_genera = load_or_build_sample_genera(
            sample_index, cache_path, manifest.get("min_abundance", 0)
        )
        labels = load_labels(asset_paths.labels)
        labels_eval = labels[labels["Sample_ID"].isin(sample_index)].reset_index(drop=True)
        return cls(
            splits_dir=splits_dir,
            protocol=manifest["protocol"],
            k_folds=manifest["k_folds"],
            split_hash=manifest["split_hash"],
            function_universe=universe,
            category_map=category_map,
            sample_genera=sample_genera,
            labels_evaluable=labels_eval,
            min_abundance=manifest.get("min_abundance", 0),
        )


def _load_score_table(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, sep="\t")
    missing = [c for c in SCORE_COLUMNS_REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"{path}: score table missing required columns {missing}")
    for col in SCORE_COLUMNS_OPTIONAL:
        if col in df.columns and not np.isfinite(df[col].to_numpy(dtype=float)).all():
            raise ValueError(f"{path}: non-finite values in optional column {col}")
    scores = df["score"].to_numpy(dtype=float)
    if not np.isfinite(scores).all():
        raise ValueError(f"{path}: 'score' must be finite for every row")
    return df


def validate_score_table(
    score_df: pd.DataFrame,
    fold: Dict,
    ctx: EvalContext,
) -> Tuple[pd.DataFrame, Dict[str, object]]:
    """Validate one fold's score table; return (clean_df, drop_report).

    Errors (raise): unknown functions, samples outside the test fold,
    duplicate keys, score_lo/score_hi <= score inversions.
    Drops (counted + returned): genus rows whose taxon is not in the
    sample's detected-genus universe.
    """
    path_hint = fold["fold"]
    unknown_funcs = set(score_df["Function"]) - set(ctx.function_universe)
    if unknown_funcs:
        raise ValueError(f"fold {path_hint}: unknown functions {sorted(unknown_funcs)[:5]}...")
    unknown_samples = set(score_df["Sample_ID"]) - set(fold["test_sample_ids"])
    if unknown_samples:
        raise ValueError(
            f"fold {path_hint}: {len(unknown_samples)} scored samples are not in the test set "
            f"(e.g. {sorted(unknown_samples)[:3]})"
        )
    dup = score_df.duplicated(subset=["Sample_ID", "Taxon", "Function"])
    if dup.any():
        example = score_df.loc[dup, ["Sample_ID", "Taxon", "Function"]].head(3).values.tolist()
        raise ValueError(
            f"fold {path_hint}: duplicate (Sample_ID, Taxon, Function) keys ({int(dup.sum())} rows), "
            f"collapse with max before writing; e.g. {example}"
        )
    if {"score_lo", "score_hi"}.issubset(score_df.columns):
        bad = score_df["score_lo"] > score_df["score_hi"]
        if bad.any():
            raise ValueError(f"fold {path_hint}: score_lo > score_hi in {int(bad.sum())} rows")

    keep_mask = []
    n_dropped_star = n_dropped_genus = 0
    for sample_id, taxon in zip(score_df["Sample_ID"], score_df["Taxon"]):
        if taxon == SAMPLE_LEVEL_TAXON:
            keep_mask.append(True)
            continue
        taxa = ctx.sample_genera.get(sample_id, [])
        if taxon in taxa:
            keep_mask.append(True)
            continue
        # One recovery attempt: a raw lineage string normalised to a genus
        # that IS detected counts (defensive; adapters should emit genera).
        recovered = taxon_to_canonical_genus(taxon)
        if recovered and recovered in taxa:
            keep_mask.append(True)
            continue
        keep_mask.append(False)
        n_dropped_genus += 1
    report = {
        "n_rows": len(score_df),
        "n_rows_dropped_unknown_genus": n_dropped_genus,
        "n_rows_sample_level": int((score_df["Taxon"] == SAMPLE_LEVEL_TAXON).sum()),
    }
    clean = score_df.loc[np.array(keep_mask, dtype=bool)].reset_index(drop=True)
    return clean, report


def _ground_truth_for_fold(fold: Dict, ctx: EvalContext) -> Tuple[FoldGroundTruth, FoldGroundTruth]:
    labels_test = pd.read_csv(
        ctx.splits_dir / fold["labels_test"],
        sep="\t",
        dtype=str,
        keep_default_na=False,
    )
    # Function is comma-joined on disk (see splits.generate_doi_blocked_splits).
    labels_test["Function"] = labels_test["Function"].fillna("").map(
        lambda v: [t.strip().lower() for t in str(v).split(",") if t.strip()]
    )
    gt = build_fold_ground_truth(
        fold["test_sample_ids"], labels_test, ctx.sample_genera, ctx.function_universe
    )
    gt_no_mega = gt.subset_without_samples(fold["mega_test_sample_ids"])
    return gt, gt_no_mega


def evaluate_method(
    method: str,
    scores_dir: Path,
    ctx: EvalContext,
    out_path: Path,
    leakage: str = "CLEAN",
    leakage_notes: str = "",
    method_version: str = "",
) -> Dict:
    """Evaluate one method over all folds and write metrics.json."""
    if leakage not in ("CLEAN", "LEAKED"):
        raise ValueError(f"leakage must be CLEAN or LEAKED, got {leakage!r}")

    fold_records: List[Dict] = []
    universe_stats: List[Dict] = []
    # Stale-output guard: score tables written under an older split must
    # never be silently mixed into a new evaluation.
    marker = scores_dir / "SPLIT_HASH"
    if marker.exists():
        recorded = marker.read_text(encoding="utf-8").strip()
        if recorded != ctx.split_hash:
            raise RuntimeError(
                f"{scores_dir}: score tables were produced under a different split "
                f"({recorded[:12]}... != {ctx.split_hash[:12]}...); re-run lab baselines"
            )
    for f in range(ctx.k_folds):
        fold = load_fold(ctx.splits_dir, f)
        table_path = scores_dir / f"fold_{f}.tsv.gz"
        if not table_path.exists():
            table_path = scores_dir / f"fold_{f}.tsv"
        if not table_path.exists():
            raise FileNotFoundError(f"missing score table for method {method}: {table_path}")
        raw = _load_score_table(table_path)
        clean, report = validate_score_table(raw, fold, ctx)
        gt, gt_no_mega = _ground_truth_for_fold(fold, ctx)
        fm = metrics_mod.compute_fold_metrics(
            clean, gt, gt_no_mega, ctx.function_universe, ctx.category_map
        )
        fm["fold"] = f
        fm["score_table_report"] = report
        fm["label_accounting"] = {
            key: val
            for key, val in gt.accounting.items()
            if not key.startswith("_")
        }
        fold_records.append(fm)
        universe_stats.append(
            {
                "fold": f,
                "n_test_samples": len(fold["test_sample_ids"]),
                "n_row_universe_cells": gt.n_row_total_cells,
                "n_row_positives": gt.n_pos_row,
                "n_sample_positives": gt.n_pos_sample_cells,
            }
        )

    summary = metrics_mod.aggregate_folds(fold_records)
    payload = {
        "schema_version": "1.0",
        "method": method,
        "method_version": method_version,
        "protocol": ctx.protocol,
        "split_hash": ctx.split_hash,
        "leakage_status": leakage,
        "leakage_notes": leakage_notes,
        "evaluated_utc": datetime.datetime.utcnow().isoformat(timespec="seconds") + "Z",
        "min_abundance": ctx.min_abundance,
        "universe_stats": universe_stats,
        "summary": summary,
        "folds": fold_records,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


def summary_cell(payload: Dict, key: str) -> str:
    cell = payload.get("summary", {}).get(key)
    if not cell:
        return "—"
    return f"{cell['mean']:.3f} ± {cell['std']:.3f}"


def find_method_score_dirs(protocol: str, data_lab_root: Path = DATA_LAB_ROOT) -> Dict[str, Path]:
    """Scan ``data/lab/scores/<method>/<protocol>/`` for complete methods."""
    found: Dict[str, Path] = {}
    scores_root = data_lab_root / "scores"
    if not scores_root.is_dir():
        return found
    for method_dir in sorted(scores_root.iterdir()):
        proto_dir = method_dir / protocol
        if not proto_dir.is_dir():
            continue
        if (proto_dir / "fold_0.tsv.gz").exists() or (proto_dir / "fold_0.tsv").exists():
            found[method_dir.name] = proto_dir
    return found


def default_output_path(method: str, protocol: str, repo_root: Path) -> Path:
    """Baselines -> lab/results/baselines/; direction ids -> their own results/."""
    if (repo_root / "lab" / method).is_dir() and method.startswith("d"):
        return repo_root / "lab" / method / "results" / f"{protocol}.metrics.json"
    return repo_root / "lab" / "results" / "baselines" / f"{method}__{protocol}.metrics.json"
