"""Exact sparse P-vs-U metrics + sample-level metrics + fold aggregation.

Row-level metrics treat every universe cell without a score as tied-last
(-inf). The sparse implementations are mathematically identical to
materialising all cells (proved to <1e-12 against
``isympred.ml.evaluator`` and ``sklearn`` in lab/tests/test_metrics.py)
but cost O(M log M) in the *scored* rows only — the full universe is
~1.6e8 cells, which must never be materialised.

Candidate directions' proposals quote "mAP" as their headline metric;
that corresponds to ``row_average_precision`` (mean over the K folds).
"""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
from scipy.stats import rankdata
from sklearn.metrics import average_precision_score, roc_auc_score

from lab.common.universe import FoldGroundTruth

SAMPLE_METRIC_KEYS = ("sample_auroc", "sample_auprc", "sample_recall_at_5")
ROW_METRIC_KEYS = ("row_auroc", "row_average_precision", "row_positive_scored_rate")
CATEGORY_OF_NONE = "Unmapped"


def sparse_auroc(
    scored_scores: np.ndarray,
    scored_pos: np.ndarray,
    n_total: int,
    n_pos_total: int,
) -> float:
    """Exact AUROC when the (n_total - M) unscored cells are tied at -inf.

    Decomposition over the (P x U) pairs:
      (1) concordance inside the scored block (average ranks, ties 0.5),
      (2) scored positives beat all unscored unlabeled cells,
      (3) unscored positives tie (0.5) with all unscored unlabeled cells.
    """
    n_total = int(n_total)
    n_pos_total = int(n_pos_total)
    n_neg_total = n_total - n_pos_total
    if n_pos_total == 0 or n_neg_total == 0:
        return float("nan")

    scored_scores = np.asarray(scored_scores, dtype=float)
    scored_pos = np.asarray(scored_pos, dtype=bool)
    m = scored_scores.shape[0]
    p_scored = int(scored_pos.sum())
    u_scored = m - p_scored
    p_unscored = n_pos_total - p_scored
    u_unscored = n_neg_total - u_scored

    if p_scored > 0 and u_scored > 0:
        ranks = rankdata(scored_scores, method="average")
        rank_sum_pos = float(ranks[scored_pos].sum())
        concordant_within = rank_sum_pos - p_scored * (p_scored + 1) / 2.0
    else:
        concordant_within = 0.0

    concordant_scored_pos_vs_tail = float(p_scored * u_unscored)
    concordant_tail_ties = 0.5 * float(p_unscored * u_unscored)
    return (concordant_within + concordant_scored_pos_vs_tail + concordant_tail_ties) / float(
        n_pos_total * n_neg_total
    )


def sparse_average_precision(
    scored_scores: np.ndarray,
    scored_pos: np.ndarray,
    n_total: int,
    n_pos_total: int,
) -> float:
    """Exact step-wise Average Precision with unscored positives evaluated
    at the tail threshold (precision = P/N), matching
    ``sklearn.metrics.average_precision_score`` on the materialised grid."""
    n_total = int(n_total)
    n_pos_total = int(n_pos_total)
    if n_pos_total == 0:
        return float("nan")

    scored_scores = np.asarray(scored_scores, dtype=float)
    scored_pos = np.asarray(scored_pos, dtype=bool)
    m = scored_scores.shape[0]
    p_scored = int(scored_pos.sum())
    p_unscored = n_pos_total - p_scored

    ap_sum = 0.0
    if m > 0 and p_scored > 0:
        order = np.argsort(-scored_scores, kind="mergesort")
        s_sorted = scored_scores[order]
        y_sorted = scored_pos[order].astype(np.int64)
        # Collapse tied scores into single thresholds (as sklearn does).
        distinct_idx = np.where(np.diff(s_sorted) != 0)[0]
        threshold_idxs = np.concatenate([distinct_idx, [m - 1]])
        tps = np.cumsum(y_sorted)[threshold_idxs]
        counts = threshold_idxs + 1
        delta_tp = np.diff(np.concatenate([[0], tps]))
        precisions = tps / counts
        ap_sum += float(np.sum(delta_tp * precisions))

    if p_unscored > 0:
        ap_sum += p_unscored * (n_pos_total / float(n_total))
    return ap_sum / float(n_pos_total)


def row_positive_scored_rate(scored_pos: np.ndarray, n_pos_total: int) -> float:
    """Fraction of positives that received any score (the coverage ceiling)."""
    if n_pos_total == 0:
        return float("nan")
    return float(np.asarray(scored_pos, dtype=bool).sum()) / int(n_pos_total)


def _safe_auroc(y: np.ndarray, s: np.ndarray) -> float:
    if y.sum() == 0 or y.sum() == len(y):
        return float("nan")
    return float(roc_auc_score(y, s))


def _safe_auprc(y: np.ndarray, s: np.ndarray) -> float:
    if y.sum() == 0:
        return float("nan")
    return float(average_precision_score(y, s))


def build_sample_grid(
    score_df: pd.DataFrame,
    ground_truth: FoldGroundTruth,
    function_universe: List[str],
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Materialise the sample x function grid (|test samples| x 47 cells).

    Each cell's score = max over the sample's scored taxa for that
    function (or <sample-level ``*`` rows>; unscored -> min_finite - 1).
    Returns ``(y, s, sid_index)`` where sid_index maps row -> sample.
    """
    test_ids = ground_truth.test_sample_ids
    funcs = list(function_universe)
    func_index = {f: i for i, f in enumerate(funcs)}

    n_cells = len(test_ids) * len(funcs)
    y = np.zeros(n_cells, dtype=bool)
    s = np.full(n_cells, np.nan, dtype=float)
    sid_of_cell = np.repeat(np.arange(len(test_ids)), len(funcs))

    if not score_df.empty:
        agg = score_df.groupby(["Sample_ID", "Function"])["score"].max()
        sample_pos = {sid: i for i, sid in enumerate(test_ids)}
        for (sid, func), score in agg.items():
            si = sample_pos.get(sid)
            fi = func_index.get(func)
            if si is None or fi is None:
                continue
            idx = si * len(funcs) + fi
            s[idx] = max(s[idx], float(score)) if not np.isnan(s[idx]) else float(score)
        for sid, pos_funcs in ground_truth.sample_positives.items():
            si = sample_pos.get(sid)
            if si is None:
                continue
            for f in pos_funcs:
                fi = func_index.get(f)
                if fi is not None:
                    y[si * len(funcs) + fi] = True

    finite = s[~np.isnan(s)]
    fill = (finite.min() - 1.0) if finite.size else 0.0
    s[np.isnan(s)] = fill
    return y, s, sid_of_cell


def sample_recall_at_k(
    y: np.ndarray, s: np.ndarray, sid_of_cell: np.ndarray, k: int = 5
) -> float:
    """Mean per-sample recall@k with conservative tie handling: a positive
    counts as retrieved only if its *worst-case* rank (# cells with score
    >= its score) is <= k. Samples without positives are skipped."""
    recalls: List[float] = []
    for si in np.unique(sid_of_cell):
        mask = sid_of_cell == si
        y_s, s_s = y[mask], s[mask]
        n_pos = int(y_s.sum())
        if n_pos == 0:
            continue
        worst_rank = np.array([(s_s >= score).sum() for score in s_s])
        retrieved = int(((y_s) & (worst_rank <= k)).sum())
        recalls.append(retrieved / n_pos)
    return float(np.mean(recalls)) if recalls else float("nan")


def _grid_subset_metrics(
    y: np.ndarray, s: np.ndarray, sid_of_cell: np.ndarray, mask: np.ndarray
) -> Dict[str, float]:
    return {
        "sample_auroc": _safe_auroc(y[mask], s[mask]),
        "sample_auprc": _safe_auprc(y[mask], s[mask]),
    }


def compute_fold_metrics(
    score_df: pd.DataFrame,
    ground_truth: FoldGroundTruth,
    ground_truth_no_mega: FoldGroundTruth,
    function_universe: List[str],
    category_map: Dict[str, str],
) -> Dict[str, object]:
    """All metrics for one fold (primary + breakdowns + sensitivity)."""
    scored_scores = score_df["score"].to_numpy(dtype=float)
    keys = list(zip(score_df["Sample_ID"], score_df["Taxon"], score_df["Function"]))
    scored_pos = np.array([key in ground_truth.row_positives for key in keys], dtype=bool)

    row_metrics = {
        "row_auroc": sparse_auroc(
            scored_scores, scored_pos, ground_truth.n_row_total_cells, ground_truth.n_pos_row
        ),
        "row_average_precision": sparse_average_precision(
            scored_scores, scored_pos, ground_truth.n_row_total_cells, ground_truth.n_pos_row
        ),
        "row_positive_scored_rate": row_positive_scored_rate(scored_pos, ground_truth.n_pos_row),
    }

    y, s, sid_idx = build_sample_grid(score_df, ground_truth, function_universe)
    sample_metrics = {
        "sample_auroc": _safe_auroc(y, s),
        "sample_auprc": _safe_auprc(y, s),
        "sample_recall_at_5": sample_recall_at_k(y, s, sid_idx, k=5),
    }

    # Category breakdown (sample level; zero-positive categories -> nan).
    by_category: Dict[str, Dict[str, float]] = {}
    funcs = np.array(function_universe)
    func_index_per_cell = np.tile(funcs, len(ground_truth.test_sample_ids))
    for category in sorted(set(category_map.values())):
        mask = np.array([category_map[f] == category for f in func_index_per_cell])
        metrics = _grid_subset_metrics(y, s, sid_idx, mask)
        metrics["n_pos_mean"] = float(y[mask].sum()) / max(len(ground_truth.test_sample_ids), 1)
        by_category[category] = metrics

    # Modality breakdown.
    by_modality: Dict[str, Dict[str, float]] = {}
    sids = np.repeat(
        np.array(ground_truth.test_sample_ids), len(function_universe)
    )
    for modality in ("Amplicon", "Metagenome"):
        mask = np.array([str(sid).endswith("::" + modality) for sid in sids])
        by_modality[modality] = _grid_subset_metrics(y, s, sid_idx, mask)

    # Sensitivity: drop the top-5 mega studies' samples entirely.
    mega_set = set(ground_truth.test_sample_ids) - set(ground_truth_no_mega.test_sample_ids)
    keep_rows = (
        ~score_df["Sample_ID"].isin(mega_set).to_numpy()
        if mega_set
        else np.ones(len(score_df), dtype=bool)
    )
    scored_pos_no_mega = np.array(
        [key in ground_truth_no_mega.row_positives for key in keys], dtype=bool
    )
    row_metrics_no_mega = {
        "row_auroc": sparse_auroc(
            scored_scores[keep_rows],
            scored_pos_no_mega[keep_rows],
            ground_truth_no_mega.n_row_total_cells,
            ground_truth_no_mega.n_pos_row,
        ),
        "row_average_precision": sparse_average_precision(
            scored_scores[keep_rows],
            scored_pos_no_mega[keep_rows],
            ground_truth_no_mega.n_row_total_cells,
            ground_truth_no_mega.n_pos_row,
        ),
    }
    y2, s2, sid2 = build_sample_grid(
        score_df[score_df["Sample_ID"].isin(ground_truth_no_mega.test_sample_ids)],
        ground_truth_no_mega,
        function_universe,
    )
    sensitivity = {
        **row_metrics_no_mega,
        "sample_auroc": _safe_auroc(y2, s2),
        "sample_auprc": _safe_auprc(y2, s2),
    }

    return {
        **row_metrics,
        **sample_metrics,
        "by_category": by_category,
        "by_modality": by_modality,
        "sensitivity_no_top5_mega": sensitivity,
        "n_test_samples": len(ground_truth.test_sample_ids),
        "n_scored_rows": int(len(score_df)),
        "n_row_universe_cells": ground_truth.n_row_total_cells,
        "n_row_positives": ground_truth.n_pos_row,
    }


def aggregate_folds(fold_metrics: List[Dict[str, object]]) -> Dict[str, Dict[str, float]]:
    """Mean ± std (ddof=1) over folds for every scalar metric leaf."""
    agg: Dict[str, Dict[str, float]] = {}

    def collect(path: str, values: List[float]) -> None:
        arr = np.array(values, dtype=float)
        if arr.size == 0 or np.isnan(arr).all():
            return
        agg[path] = {
            "mean": float(np.nanmean(arr)),
            "std": float(np.nanstd(arr, ddof=1)) if arr.size > 1 else 0.0,
        }

    scalar_paths: Dict[str, List[float]] = {}
    for fm in fold_metrics:
        for key, val in fm.items():
            if isinstance(val, (int, float, np.floating, np.integer)) and not isinstance(val, bool):
                scalar_paths.setdefault(key, []).append(float(val))
            elif isinstance(val, dict) and key == "sensitivity_no_top5_mega":
                # One-level section: flatten to "section.leaf" paths.
                for leaf, v2 in val.items():
                    if isinstance(v2, (int, float, np.floating, np.integer)):
                        scalar_paths.setdefault(f"{key}.{leaf}", []).append(float(v2))
    for key, values in scalar_paths.items():
        collect(key, values)

    for section in ("by_category", "by_modality"):
        first = fold_metrics[0].get(section, {}) if fold_metrics else {}
        for sub_key in first:
            values_per_leaf: Dict[str, List[float]] = {}
            for fm in fold_metrics:
                block = fm.get(section, {}).get(sub_key, {})
                for leaf, val in block.items():
                    values_per_leaf.setdefault(leaf, []).append(float(val))
            for leaf, values in values_per_leaf.items():
                collect(f"{section}.{sub_key}.{leaf}", values)
    return agg
