"""Tests for DOI normalisation and study-cluster grouping."""

import pandas as pd
import pytest

from lab.common.links import build_doi_clusters, normalize_doi


def test_normalize_doi():
    assert normalize_doi(" 10.1000/AAA ") == "10.1000/aaa"
    assert normalize_doi("https://doi.org/10.1000/aaa") == "10.1000/aaa"
    assert normalize_doi("https://dx.doi.org/10.1000/aaa") == "10.1000/aaa"
    assert normalize_doi("doi: 10.1000/aaa.") == "10.1000/aaa"
    assert normalize_doi("nan") == ""
    assert normalize_doi(None) == ""
    assert normalize_doi("") == ""


def test_rule2_merges_excel_series_into_anchor(tiny_repo):
    from lab.common.assets import load_labels

    labels = load_labels(tiny_repo.labels_path)
    rdb_dois = {"10.1000/aaa", "10.1000/bbb", "10.2000/ccc000", "10.1000/ddd-absent"}
    clusters = build_doi_clusters(labels, rdb_dois)

    # ccc001/ccc002 (placeholders) merge into one cluster whose *exclusion
    # set* includes the real anchor ccc000 (numerically adjacent, not a
    # member because the anchor DOI itself is absent from the labels).
    cid = clusters.doi_to_cluster["10.2000/ccc001"]
    assert cid == clusters.doi_to_cluster["10.2000/ccc002"]
    assert "10.2000/ccc000" in clusters.cluster_to_excluded_rdb[cid]
    assert set(clusters.excel_artifact_dois) >= {"10.2000/ccc001", "10.2000/ccc002"}


def test_rule1_merges_dois_sharing_sra(tiny_repo):
    from lab.common.assets import load_labels

    labels = load_labels(tiny_repo.labels_path)
    clusters = build_doi_clusters(labels, {"10.1000/aaa", "10.1000/bbb"})
    # S7 carries both aaa and bbb -> one cluster.
    assert (
        clusters.doi_to_cluster["10.1000/aaa"] == clusters.doi_to_cluster["10.1000/bbb"]
    )


def test_guard_never_merges_two_rdb_dois():
    labels = pd.DataFrame(
        {"SRA_ID": ["S1", "S2"], "norm_doi": ["10.3000/xx100", "10.3000/xx101"]}
    )
    clusters = build_doi_clusters(labels, {"10.3000/xx100", "10.3000/xx101"})
    assert clusters.doi_to_cluster["10.3000/xx100"] != clusters.doi_to_cluster["10.3000/xx101"]


def test_cluster_ids_deterministic():
    labels = pd.DataFrame(
        {
            "SRA_ID": ["S1", "S1", "S2", "S3"],
            "norm_doi": ["10.1000/a", "10.2000/b", "10.1000/a", "10.2000/b"],
        }
    )
    c1 = build_doi_clusters(labels, {"10.2000/b"})
    c2 = build_doi_clusters(labels, {"10.2000/b"})
    assert c1.doi_to_cluster == c2.doi_to_cluster
    # rdb-preferring canonical id
    cid = c1.doi_to_cluster["10.1000/a"]
    assert cid == "10.2000/b"


def test_summary_counts(tiny_repo):
    from lab.common.assets import load_labels

    labels = load_labels(tiny_repo.labels_path)
    rdb_dois = {"10.1000/aaa", "10.1000/bbb", "10.2000/ccc000", "10.1000/ddd-absent"}
    clusters = build_doi_clusters(labels, rdb_dois)
    summary = clusters.summary()
    # Label DOIs: aaa, bbb, ccc001, ccc002, ddd = 5 unique.
    assert summary["n_label_dois"] == 5
    # Clusters: (aaa+bbb via S7), (ccc001+ccc002), (ddd) = 3.
    assert summary["n_clusters"] == 3
    # Only the aaa/bbb cluster has member DOIs in record_db...
    assert summary["n_clusters_with_rdb_doi"] == 1
    # ...but the ccc cluster is rdb-associated via the near-miss anchor.
    assert summary["n_clusters_with_rdb_association"] == 2
    assert summary["n_excel_artifact_dois_merged"] == 2
