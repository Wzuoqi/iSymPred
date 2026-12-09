"""Tests for the DOI-blocked split generator (synthetic miniature repo)."""

import json

import pytest

from lab.common.assets import (
    build_function_universe,
    load_labels,
    load_record_db,
)
from lab.common.splits import (
    load_fold,
    load_manifest,
    generate_doi_blocked_splits,
    verify_fold_isolation,
)


@pytest.fixture
def tiny_index(tiny_repo):
    return {
        "S1::Amplicon": tiny_repo.amplicon_dir / "S1.tsv",
        "S2::Amplicon": tiny_repo.amplicon_dir / "S2.tsv",
        "S3::Metagenome": tiny_repo.metagenomic_dir / "S3.tsv",
        "S4::Amplicon": tiny_repo.amplicon_dir / "S4.tsv",
        "S5::Amplicon": tiny_repo.amplicon_dir / "S5.tsv",
        "S6::Amplicon": tiny_repo.amplicon_dir / "S6.tsv",
        "S7::Amplicon": tiny_repo.amplicon_dir / "S7.tsv",
        "S7::Metagenome": tiny_repo.metagenomic_dir / "S7.tsv",
    }


def _generate(tiny_repo, tiny_index, out_dir, k=2):
    record_db = load_record_db(tiny_repo.record_db_path)
    labels = load_labels(tiny_repo.labels_path)
    return generate_doi_blocked_splits(
        record_db=record_db,
        labels=labels,
        sample_index=tiny_index,
        out_dir=out_dir,
        k=k,
        function_tag_src=tiny_repo.function_tag_path,
        function_universe=build_function_universe(record_db),
    )


def test_folds_are_consistent_and_leak_free(tiny_repo, tiny_index, tmp_path):
    result = _generate(tiny_repo, tiny_index, tmp_path / "splits", k=2)
    assert result.manifest["k_folds"] == 2
    assert verify_fold_isolation(tmp_path / "splits") == []
    # All evaluable samples appear in exactly one fold's test set.
    all_test = []
    for f in range(2):
        fold = load_fold(tmp_path / "splits", f)
        all_test.extend(fold["test_sample_ids"])
    assert sorted(all_test) == sorted(tiny_index)
    # Dual-modality SRA S7 never straddles folds.
    fold_of = {}
    for f in range(2):
        for sid in load_fold(tmp_path / "splits", f)["test_sample_ids"]:
            fold_of[sid.split("::")[0]] = f
    assert fold_of["S7::Amplicon".split("::")[0]] == fold_of["S7::Metagenome".split("::")[0]]


def test_series_anchor_excluded_from_filtered_db(tiny_repo, tiny_index, tmp_path):
    """When the ccc-series cluster (S4, S5) is a test cluster, the anchor
    DOI 10.2000/ccc000 must be absent from that fold's record_db."""
    _generate(tiny_repo, tiny_index, tmp_path / "splits", k=2)
    anchor_fold = None
    for f in range(2):
        fold = load_fold(tmp_path / "splits", f)
        if "S4::Amplicon" in fold["test_sample_ids"]:
            anchor_fold = f
            assert "10.2000/ccc000" in fold["excluded_rdb_dois"]
    assert anchor_fold is not None
    text = (tmp_path / "splits" / f"record_db_fold_{anchor_fold}.tsv").read_text(encoding="utf-8")
    assert "ccc000" not in text


def test_function_tag_copied_next_to_filtered_db(tiny_repo, tiny_index, tmp_path):
    _generate(tiny_repo, tiny_index, tmp_path / "splits", k=2)
    assert (tmp_path / "splits" / "function_tag.tsv").exists()


def test_manifest_records_hashes_and_deterministic(tiny_repo, tiny_index, tmp_path):
    result = _generate(tiny_repo, tiny_index, tmp_path / "s1", k=2)
    manifest = load_manifest(tmp_path / "s1")
    assert manifest["split_hash"].startswith("sha256:")
    assert isinstance(manifest["input_hashes"], dict)
    assert result.manifest == manifest
    _generate(tiny_repo, tiny_index, tmp_path / "s2", k=2)
    assert load_manifest(tmp_path / "s2")["split_hash"] == manifest["split_hash"]
    for f in range(2):
        a = json.loads((tmp_path / "s1" / f"fold_{f}.json").read_text(encoding="utf-8"))
        b = json.loads((tmp_path / "s2" / f"fold_{f}.json").read_text(encoding="utf-8"))
        assert a["test_sample_ids"] == b["test_sample_ids"]
        assert a["excluded_rdb_dois"] == b["excluded_rdb_dois"]


def test_refuses_nonempty_output_dir(tiny_repo, tiny_index, tmp_path):
    out = tmp_path / "splits"
    _generate(tiny_repo, tiny_index, out, k=2)
    with pytest.raises(FileExistsError):
        _generate(tiny_repo, tiny_index, out, k=2)


def test_labels_fold_files_round_trip(tiny_repo, tiny_index, tmp_path):
    _generate(tiny_repo, tiny_index, tmp_path / "splits", k=2)
    fold = load_fold(tmp_path / "splits", 0)
    text = (tmp_path / "splits" / fold["labels_test"]).read_text(encoding="utf-8")
    assert "f2 nutrition a,f3 nutrition b" in text  # comma-joined, no list repr
