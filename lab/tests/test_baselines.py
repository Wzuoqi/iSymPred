"""Unit tests for baseline helpers (no predictor invocation)."""

import pandas as pd
import pytest

from lab.common.baselines import (
    ALL_METHODS,
    build_host_map,
    feature_matrix_to_scores,
    taxon_to_canonical_genus,
)


def test_taxon_to_canonical_genus_both_shapes():
    # Full lineage (feature matrix v5.x shape)
    assert (
        taxon_to_canonical_genus(
            "d__Bacteria;p__Pseudomonadota;c__Gammaproteobacteria;g__Caballeronia"
        )
        == "caballeronia"
    )
    # Short name (older shape)
    assert taxon_to_canonical_genus("Snodgrassella alvi") == "snodgrassella"
    assert taxon_to_canonical_genus("Gilliamella (sp.)") == "gilliamella"
    assert taxon_to_canonical_genus("Candidatus Serratia symbiotica") == "serratia"


def test_feature_matrix_to_scores_max_per_genus(tmp_path):
    feat = tmp_path / "S1_feature_matrix.tsv"
    feat.write_text(
        "Taxon\tFunction\tAdjusted_Score_Max\n"
        "d__B;g__GenusA\tf2 nutrition a\t713.9\n"
        "d__B;g__GenusA\tf2 nutrition a\t200.0\n"
        "d__B;g__GenusA_A\tf1 defense\t0.13\n"
        "unknown;junk\tf2 nutrition a\t1.0\n",
        encoding="utf-8",
    )
    scores, dropped = feature_matrix_to_scores(feat, "S1::Amplicon")
    # GenusA rows (max 713.9 for f2); GenusA_A also canonicalises to
    # "genusa" (GTDB suffix) giving the f1 row; the lineage-like junk row
    # has no g__ -> no genus -> dropped.
    assert len(scores) == 2
    g_a = scores[(scores["Taxon"] == "genusa") & (scores["Function"] == "f2 nutrition a")]
    assert g_a.iloc[0]["score"] == 713.9  # max over species rows of the same genus
    assert scores[(scores["Taxon"] == "genusa") & (scores["Function"] == "f1 defense")].iloc[0][
        "score"
    ] == 0.13
    assert scores.iloc[0]["Sample_ID"] == "S1::Amplicon"
    assert dropped["n_rows_no_genus"] == 1  # the junk row


def test_feature_matrix_to_scores_rejects_wrong_file(tmp_path):
    feat = tmp_path / "x_feature_matrix.tsv"
    feat.write_text("a\tb\n1\t2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="not a feature matrix"):
        feature_matrix_to_scores(feat, "S1::Amplicon")


def test_build_host_map_deterministic_first_non_empty():
    labels = pd.DataFrame(
        {
            "SRA_ID": ["S1", "S1", "S2", "S3"],
            "Host": ["A", "", "", "B"],
        }
    )
    hosts = build_host_map(labels)
    assert hosts == {"S1": "A", "S3": "B"}


def test_all_methods_registered():
    assert ALL_METHODS == (
        "record_predictor",
        "record_probabilistic",
        "pu_pretrained",
        "pu_retrained",
    )
