"""End-to-end synthetic pipeline: splits -> dummy scores -> eval -> scoreboard.

Uses the miniature repo from conftest; no real data/ is touched.
"""

import json

import numpy as np
import pytest

from lab.common import evaluate, scoreboard
from lab.common.assets import (
    AssetPaths,
    build_function_universe,
    build_sample_index,
    load_labels,
    load_record_db,
)
from lab.common.splits import generate_doi_blocked_splits, load_fold


@pytest.fixture
def tiny_asset_paths(tiny_repo):
    return AssetPaths(
        record_db=tiny_repo.record_db_path,
        function_tag=tiny_repo.function_tag_path,
        labels=tiny_repo.labels_path,
        standardized_dirs=(
            ("Amplicon", tiny_repo.amplicon_dir),
            ("Metagenome", tiny_repo.metagenomic_dir),
        ),
    )


@pytest.fixture
def tiny_splits(tiny_repo, tmp_path):
    record_db = load_record_db(tiny_repo.record_db_path)
    labels = load_labels(tiny_repo.labels_path)
    sample_index = build_sample_index(
        (("Amplicon", tiny_repo.amplicon_dir), ("Metagenome", tiny_repo.metagenomic_dir))
    )
    out = tmp_path / "splits"
    generate_doi_blocked_splits(
        record_db=record_db,
        labels=labels,
        sample_index=sample_index,
        out_dir=out,
        k=2,
        function_tag_src=tiny_repo.function_tag_path,
        function_universe=build_function_universe(record_db),
    )
    return out


def _score_functions(sample_index, sample_genera, seed):
    """Random-but-deterministic scorer over the full universe."""
    rows = []
    rng = np.random.RandomState(seed)
    for sample_id, genera in sample_genera.items():
        for genus in genera:
            for f in ["f1 defense", "f2 nutrition a", "f3 nutrition b"]:
                if rng.rand() < 0.5:
                    rows.append(
                        {
                            "Sample_ID": sample_id,
                            "Taxon": genus,
                            "Function": f,
                            "score": float(rng.rand()),
                        }
                    )
    return rows


def test_end_to_end_synthetic(tiny_repo, tiny_asset_paths, tiny_splits, tmp_path):
    import pandas as pd

    from lab.common.universe import load_or_build_sample_genera

    sample_index = build_sample_index(tiny_asset_paths.standardized_dirs)
    cache = tmp_path / "cache" / "sample_genera.json.gz"
    sample_genera = load_or_build_sample_genera(sample_index, cache)

    scores_root = tmp_path / "data" / "lab" / "scores"
    for method, seed in (("dummy_random", 1), ("dummy_biased", 2)):
        method_dir = scores_root / method / "doi_blocked_v1"
        method_dir.mkdir(parents=True)
        for f in range(2):
            fold = load_fold(tiny_splits, f)
            rows = _score_functions(
                {sid: sample_index[sid] for sid in fold["test_sample_ids"]},
                {sid: sample_genera[sid] for sid in fold["test_sample_ids"]},
                seed + f,
            )
            pd.DataFrame(rows).to_csv(method_dir / f"fold_{f}.tsv", sep="\t", index=False)

    # Point EvalContext at the synthetic repo root (cache lives under tmp).
    ctx = evaluate.EvalContext.build(tiny_splits, tiny_asset_paths, tmp_path)
    assert ctx.k_folds == 2
    out_dir = tmp_path / "results" / "baselines"
    for method in ("dummy_random", "dummy_biased"):
        payload = evaluate.evaluate_method(
            method,
            scores_root / method / "doi_blocked_v1",
            ctx,
            out_dir / f"{method}__doi_blocked_v1.metrics.json",
        )
        assert payload["summary"]["row_auroc"]["mean"] >= 0.0
        assert payload["leakage_status"] == "CLEAN"
        assert payload["universe_stats"][0]["n_test_samples"] > 0

    # Validation errors fail loudly.
    method_dir = scores_root / "bad_method" / "doi_blocked_v1"
    method_dir.mkdir(parents=True)
    fold = load_fold(tiny_splits, 0)
    bad = pd.DataFrame(
        [
            {
                "Sample_ID": fold["train_sample_ids"][0],  # not a test sample!
                "Taxon": "genusa",
                "Function": "f1 defense",
                "score": 1.0,
            }
        ]
    )
    bad.to_csv(method_dir / "fold_0.tsv", sep="\t", index=False)
    with pytest.raises(ValueError, match="not in the test set"):
        evaluate.evaluate_method(
            "bad_method",
            method_dir,
            ctx,
            out_dir / "bad__x.metrics.json",
        )

    # Scoreboard renders both methods (records built directly from out_dir).
    records = []
    for path in sorted(out_dir.glob("*.metrics.json")):
        records.append(
            {"kind": "baseline", "source": path, "payload": json.loads(path.read_text(encoding="utf-8"))}
        )
    text = scoreboard.render_scoreboard(records, "doi_blocked_v1")
    assert "dummy_random" in text and "dummy_biased" in text
    assert "Row AP" in text
