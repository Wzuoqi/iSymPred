"""Tests for genus normalisation and fold ground truth."""

import pytest

from lab.common.assets import load_labels
from lab.common.universe import (
    build_fold_ground_truth,
    clean_genus_name,
    extract_sample_genera,
    genus_from_lineage,
    parse_label_genus,
)


def test_clean_genus_name_gtdb_and_candidatus():
    assert clean_genus_name("Burkholderia_A") == "burkholderia"
    assert clean_genus_name("Caballeronia_D_776786") == "caballeronia"
    assert clean_genus_name("GenusC_D_776786") == "genusc"
    assert clean_genus_name("Candidatus Buchnera") == "buchnera"
    assert clean_genus_name("  Wolbachia ") == "wolbachia"
    assert clean_genus_name("unclassified") == ""
    assert clean_genus_name("") == ""
    assert clean_genus_name(None) == ""


def test_genus_from_lineage():
    assert (
        genus_from_lineage("d__Bacteria;p__Firmicutes;g__GenusA;s__GenusA sp.") == "genusa"
    )
    assert genus_from_lineage("d__Bacteria;p__X;g__GenusD_A") == "genusd"
    assert genus_from_lineage("no genus token here") == ""


def test_parse_label_genus():
    assert parse_label_genus("GenusA") == "genusa"
    assert parse_label_genus("GenusA subspecies thing") == "genusa"
    assert parse_label_genus("Candidatus Serratia symbiotica") == "serratia"
    assert parse_label_genus("") == ""


def test_extract_sample_genera_abundance_filter(tmp_path):
    path = tmp_path / "s.tsv"
    path.write_text(
        "Taxon\tAbundance\n"
        "d__B;p__X;g__GenusA\t100\n"
        "d__B;p__X;g__GenusB\t0\n"
        "d__B;p__X;g__Burkholderia_A\t1\n"
        "d__B;p__X;f__NoGenus\t50\n",
        encoding="utf-8",
    )
    assert extract_sample_genera(path) == frozenset({"genusa", "burkholderia"})


def test_ground_truth_matched_vs_unmatched(tiny_repo):
    labels = load_labels(tiny_repo.labels_path)
    sample_genera = {
        "S1::Amplicon": ["genusa", "genusc"],
        "S2::Amplicon": ["genusb"],
        "S3::Metagenome": ["genusb", "genusd"],
        "S4::Amplicon": ["genusc"],
        "S5::Amplicon": ["genusc"],
        "S6::Amplicon": [],  # GenusD absent -> its label tuples are unmatched
        "S7::Amplicon": ["genusa"],
        "S7::Metagenome": ["genusb"],
    }
    test_ids = ["S6::Amplicon", "S7::Amplicon"]
    labels_test = labels[labels["Sample_ID"].isin(test_ids)]
    gt = build_fold_ground_truth(
        test_ids, labels_test, sample_genera, tiny_repo.universe
    )
    # S7 amplicon: genus A detected, f2 nutrition a -> matched row positive.
    assert ("S7::Amplicon", "genusa", "f2 nutrition a") in gt.row_positives
    # S6: genus D NOT detected -> row positive missing, but sample positive present.
    assert ("S6::Amplicon", "genusd", "f2 nutrition a") not in gt.row_positives
    assert gt.sample_positives["S6::Amplicon"] == frozenset({"f2 nutrition a"})
    assert gt.accounting["n_tuples_unmatched_taxon"] == 1
    assert gt.accounting["label_universe_coverage"] == 0.5
    # Row universe: S6 has 0 genera, S7 amplicon has 1 -> 1 * 3 functions.
    assert gt.n_row_total_cells == 3


def test_ground_truth_unknown_function_counted(tiny_repo):
    labels = load_labels(tiny_repo.labels_path)
    labels = labels[labels["Sample_ID"] == "S1::Amplicon"].copy()
    labels["Function"] = labels["Function"].map(
        lambda funcs: funcs + ["nonexistent function"]
    )
    gt = build_fold_ground_truth(
        ["S1::Amplicon"], labels, {"S1::Amplicon": ["genusa"]}, tiny_repo.universe
    )
    assert gt.accounting["n_unknown_functions_skipped"] >= 1
