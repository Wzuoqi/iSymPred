"""Integration tests against the real repo assets (opt-in).

Run with:  venv/bin/python -m pytest lab/tests -m integration -v
Reads data/ read-only; all outputs go to tmp_path.
"""

import pytest

from lab import REPO_ROOT
from lab.common.assets import (
    build_function_universe,
    default_asset_paths,
    load_labels,
    load_record_db,
)
from lab.common.splits import (
    PROTOCOL_DCI,
    generate_doi_blocked_splits,
    load_fold,
    load_manifest,
    verify_fold_isolation,
)
from lab.common.universe import extract_sample_genera

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def real_assets():
    paths = default_asset_paths(REPO_ROOT)
    record_db = load_record_db(paths.record_db)
    labels = load_labels(paths.labels)
    from lab.common.assets import build_sample_index

    sample_index = build_sample_index(paths.standardized_dirs)
    return paths, record_db, labels, sample_index


def test_real_doi_blocked_splits(real_assets, tmp_path):
    paths, record_db, labels, sample_index = real_assets
    out = tmp_path / "splits"
    result = generate_doi_blocked_splits(
        record_db=record_db,
        labels=labels,
        sample_index=sample_index,
        out_dir=out,
        k=5,
        function_tag_src=paths.function_tag,
        function_universe=build_function_universe(record_db),
    )
    summary = result.manifest["cluster_summary"]
    assert summary["n_samples_evaluable"] == 3517
    assert summary["n_clusters"] == 100
    assert summary["n_excel_artifact_dois_merged"] == 201
    assert result.manifest["mega_cluster_sizes"] == [289, 247, 210, 210, 138]
    assert verify_fold_isolation(out) == []

    manifest = load_manifest(out)
    assert len(manifest["function_universe"]) == 47
    fold_sizes = sorted(
        len(load_fold(out, f)["test_sample_ids"]) for f in range(5)
    )
    assert fold_sizes == [703, 703, 703, 704, 704]
    # Every SRA appears in at most one fold's test set (Rule 1 invariant).
    # A dual-modality SRA legitimately appears twice *within* one fold.
    seen = {}
    for f in range(5):
        for sid in load_fold(out, f)["test_sample_ids"]:
            sra = sid.split("::")[0]
            assert seen.get(sra, f) == f, f"SRA {sra} spans folds {seen[sra]} and {f}"
            seen[sra] = f


def test_real_universe_parsing(real_assets):
    _, _, _, sample_index = real_assets
    # Evenly sample across the corpus (sorted prefix would over-sample the
    # genus-poor ERR cluster, see conftest notes).
    ids = sorted(sample_index)[:: len(sample_index) // 60][:60]
    empty = 0
    for sid in ids:
        genera = extract_sample_genera(sample_index[sid])
        if not genera:
            empty += 1
    # ~6% of amplicon samples have lineage strings that stop before the
    # genus rank (no g__ token); these legitimately yield an empty set.
    assert empty <= 8, f"{empty}/{len(ids)} samples produced no genera"


# ---------------------------------------------------------------------------
# Baseline adapter integration (opt-in; runs the REAL product predictor on
# fold 0 only, with a small sample limit, into tmp dirs)
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def baseline_runner(tmp_path_factory):
    """A BaselineRunner over the official splits, fold 0 only, 4 samples,
    writing into module-scoped tmp dirs (official data/build/lab untouched)."""
    from lab.common.baselines import BaselineRunner
    from lab.common.splits import PROTOCOL_DCI

    splits_dir = REPO_ROOT / "data" / "build" / "lab" / "splits" / PROTOCOL_DCI
    if not splits_dir.is_dir():
        pytest.skip("official splits not generated yet (run: python -m lab splits)")
    tmp = tmp_path_factory.mktemp("baselines")
    runner = BaselineRunner(
        paths=default_asset_paths(REPO_ROOT),
        splits_dir=splits_dir,
        protocol=PROTOCOL_DCI,
        cache_root=tmp / "cache",
        scores_root=tmp / "scores",
        models_root=tmp / "models",
        threads=4,
        limit=4,
    )
    runner.folds = [0]  # timing probe scope
    return runner


def test_record_predictor_extraction_and_scores(baseline_runner):
    import time

    start = time.time()
    baseline_runner.run("record_predictor")
    elapsed = time.time() - start
    # --limit mode: cache written, no score tables.
    assert not (baseline_runner.scores_root / "record_predictor").exists()
    rate_per_sample = elapsed / (4 * len(baseline_runner.folds))
    print(f"\nrecord_predictor: {rate_per_sample:.2f}s/sample effective (4 workers)")
    assert rate_per_sample < 30  # sanity ceiling


def test_probabilistic_extraction(baseline_runner):
    baseline_runner.run("record_probabilistic")
    feat_dir = baseline_runner._features_dir("prob", 0, "test")
    matrices = list(feat_dir.rglob("*_feature_matrix.tsv"))
    assert matrices, "probabilistic extraction produced no feature matrices"


def test_pu_pretrained_needs_full_features(baseline_runner):
    # With --limit the runner refuses to write scores; extraction succeeds.
    baseline_runner.run("pu_pretrained")
    assert not (baseline_runner.scores_root / "pu_pretrained").exists()
