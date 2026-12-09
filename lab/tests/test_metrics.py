"""Metric tests: exact sparse vs dense references (evaluator + sklearn),
conservative recall@k, fold aggregation."""

import numpy as np
import pytest

from lab.common import metrics as M
from lab.common.universe import FoldGroundTruth


def _dense_reference(scored_scores, scored_pos, n_total, n_pos_total, tie_value):
    """Materialise all n_total cells with unscored tied at tie_value, then
    evaluate with sklearn (ground truth by construction)."""
    n_unscored = n_total - len(scored_scores)
    scores = np.concatenate([scored_scores, np.full(n_unscored, tie_value)])
    pos = np.concatenate([scored_pos.astype(bool), np.zeros(n_unscored, dtype=bool)])
    return scores, pos


def test_sparse_auroc_matches_dense_reference_no_ties():
    rng = np.random.RandomState(42)
    scored = rng.rand(50)
    pos = rng.rand(50) < 0.3
    n_total, n_pos = 500, int(pos.sum())
    scores_all, pos_all = _dense_reference(scored, pos, n_total, n_pos, tie_value=0.0)
    expected = M.sparse_auroc(scores_all, pos_all, n_total, n_pos)
    got = M.sparse_auroc(scored, pos, n_total, n_pos)
    assert abs(got - expected) < 1e-12


def test_sparse_auroc_matches_evaluator_ranking_score_dense():
    from isympred.ml.evaluator import ranking_score

    rng = np.random.RandomState(7)
    for trial in range(5):
        # Include ties: round to 2 decimals.
        scored = np.round(rng.rand(80), 2)
        pos = rng.rand(80) < 0.25
        got = M.sparse_auroc(scored, pos, len(scored), int(pos.sum()))
        expected = ranking_score(scored, pos)
        assert abs(got - expected) < 1e-12, f"trial {trial}: {got} vs {expected}"


def test_sparse_auroc_all_unscored_is_half():
    assert M.sparse_auroc(np.array([]), np.array([], dtype=bool), 100, 10) == 0.5


def test_sparse_ap_matches_evaluator_and_sklearn():
    from isympred.ml.evaluator import average_precision_at_positive
    from sklearn.metrics import average_precision_score

    rng = np.random.RandomState(3)
    scored = rng.rand(60)  # tie-free
    pos = rng.rand(60) < 0.2
    n_total, n_pos = 300, int(pos.sum())
    scores_all, pos_all = _dense_reference(scored, pos, n_total, n_pos, tie_value=0.0)
    assert abs(
        M.sparse_average_precision(scored, pos, n_total, n_pos)
        - average_precision_at_positive(scores_all, pos_all)
    ) < 1e-12
    assert abs(
        M.sparse_average_precision(scored, pos, n_total, n_pos)
        - average_precision_score(pos_all, scores_all)
    ) < 1e-12


def test_sparse_ap_matches_sklearn_with_ties_and_tail():
    from sklearn.metrics import average_precision_score

    rng = np.random.RandomState(11)
    scored = np.round(rng.rand(70), 1)  # heavy ties
    pos = rng.rand(70) < 0.3
    n_total, n_pos = 700, int(pos.sum())
    scores_all, pos_all = _dense_reference(scored, pos, n_total, n_pos, tie_value=0.0)
    assert abs(
        M.sparse_average_precision(scored, pos, n_total, n_pos)
        - average_precision_score(pos_all, scores_all)
    ) < 1e-12


def _tiny_truth(test_ids, row_positives, sample_positives, genera_per_sample, n_funcs):
    return FoldGroundTruth(
        test_sample_ids=test_ids,
        row_positives=row_positives,
        sample_positives=sample_positives,
        n_row_total_cells=sum(genera_per_sample.values()) * n_funcs,
        n_pos_row=len(row_positives),
        n_pos_sample_cells=sum(len(v) for v in sample_positives.values()),
        accounting={
            "_genera_per_sample": genera_per_sample,
            "_n_functions": n_funcs,
        },
    )


def test_sample_grid_fill_and_max():
    funcs = ["f1", "f2", "f3"]
    truth = _tiny_truth(
        ["S1"],
        {("S1", "g1", "f1")},
        {"S1": frozenset({"f1"})},
        {"S1": 2},
        len(funcs),
    )
    score_df = pd_from_rows(
        [
            {"Sample_ID": "S1", "Taxon": "g1", "Function": "f1", "score": 0.8},
            {"Sample_ID": "S1", "Taxon": "g2", "Function": "f1", "score": 0.5},
            {"Sample_ID": "S1", "Taxon": "g1", "Function": "f2", "score": 0.4},
        ]
    )
    y, s, sid = M.build_sample_grid(score_df, truth, funcs)
    assert list(y) == [True, False, False]
    # f1 = max(0.8, 0.5); f2 scored 0.4; f3 unscored -> min_finite(0.4) - 1.
    assert s[0] == 0.8 and s[1] == 0.4 and s[2] == -0.6
    assert list(sid) == [0, 0, 0]


def pd_from_rows(rows):
    import pandas as pd

    return pd.DataFrame(rows, columns=["Sample_ID", "Taxon", "Function", "score"])


def test_sample_recall_at_k_conservative_ties():
    # 6 cells, one sample: positives at scores 0.9 and 0.5; 0.5 ties with 0.5.
    y = np.array([True, False, True, False, False, False])
    s = np.array([0.9, 0.9, 0.5, 0.5, 0.3, 0.1])
    sid = np.zeros(6, dtype=int)
    # Cell 2 (pos, 0.5): worst rank = #{s >= 0.5} = 4 > k -> not counted at k=3.
    # At k=4 it counts.
    assert M.sample_recall_at_k(y, s, sid, k=3) == 0.5
    assert M.sample_recall_at_k(y, s, sid, k=4) == 1.0


def test_aggregate_folds_mean_std():
    folds = [
        {"row_auroc": 0.8, "sample_auprc": 0.2},
        {"row_auroc": 0.6, "sample_auprc": 0.4},
    ]
    agg = M.aggregate_folds(folds)
    assert agg["row_auroc"]["mean"] == pytest.approx(0.7)
    assert agg["row_auroc"]["std"] == pytest.approx(np.std([0.8, 0.6], ddof=1))
    assert agg["sample_auprc"]["std"] == pytest.approx(np.std([0.2, 0.4], ddof=1))
