"""Pytest configuration + synthetic fixtures for lab tests.

Makes the repo root importable (so ``import lab`` works regardless of the
invocation cwd) and registers the ``integration`` marker for opt-in
real-data tests. Runs with ``venv/bin/python -m pytest lab/tests``.
"""

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def pytest_configure(config):
    config.addinivalue_line(
        "markers", "integration: requires real data/ assets (run with '-m integration')"
    )


# ---------------------------------------------------------------------------
# Synthetic miniature repo (no real data/ touched)
# ---------------------------------------------------------------------------

RDB_COLUMNS = [
    "taxonomy",
    "host",
    "function",
    "symbiont_phylum",
    "symbiont_order",
    "symbiont_genus",
    "host_order",
    "host_family",
    "description",
    "evidence",
    "genome_id",
    "journal",
    "evidence_level",
]

FUNCTION_TAG_COLUMNS = ["Function Tag", "Parent", "Parent Category"]
LABEL_COLUMNS = ["Data Type", "SRA ID", "Host", "Symbiont", "Functtion Tag", "Record ID", "DOI"]


class TinyRepo:
    """Paths + frames of one synthetic miniature repo."""

    def __init__(self, root: Path):
        self.root = root
        self.symbiont_record = root / "isympred" / "database" / "symbiont_record"
        self.ml = root / "data" / "ml_training"
        self.record_db_path = self.symbiont_record / "record_db.tsv"
        self.function_tag_path = self.symbiont_record / "function_tag.tsv"
        self.labels_path = self.ml / "prior_labels" / "labels.tab"
        self.amplicon_dir = self.ml / "amplicon" / "processed" / "standardized"
        self.metagenomic_dir = self.ml / "metagenomic" / "processed" / "standardized"
        self.universe = ["f1 defense", "f2 nutrition a", "f3 nutrition b"]
        self.category_map = {
            "f1 defense": "Defense",
            "f2 nutrition a": "Nutrition",
            "f3 nutrition b": "Nutrition",
        }


def _rdb_row(doi: str, genus: str, function: str, level: str = "5") -> dict:
    return {
        "taxonomy": f"d__Bacteria;p__Firmicutes;g__{genus}",
        "host": "Hostus maximum",
        "function": function,
        "symbiont_phylum": "Firmicutes",
        "symbiont_order": "Lactobacillales",
        "symbiont_genus": genus,
        "host_order": "Coleoptera",
        "host_family": "Hostidae",
        "description": "does things",
        "evidence": doi,
        "genome_id": "",
        "journal": "Journal of Things",
        "evidence_level": level,
    }


def _write_std_table(path: Path, lines):
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = ["Taxon\tAbundance"] + [f"{taxon}\t{abu}" for taxon, abu in lines]
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")


@pytest.fixture
def tiny_repo(tmp_path: Path) -> TinyRepo:
    """A miniature repo with 3 studies (one Excel drag-fill series) and
    7 evaluable samples across both modalities:

    - study A (doi 10.1000/aaa): S1, S2 (amplicon) + S7 dual-modality
    - study B (doi 10.1000/bbb): S3 (metagenomic) + S7 (amplicon, same SRA)
      -> Rule 1 merges A and B into one cluster (realistic dual-modality)
    - study C (anchor 10.2000/ccc000 in record_db; placeholders ccc001/002
      only in labels): S4, S5 (amplicon)
    - study D (doi 10.1000/ddd, not in record_db): S6 (amplicon)
    """
    import pandas as pd

    repo = TinyRepo(tmp_path)
    repo.symbiont_record.mkdir(parents=True)
    (repo.labels_path.parent).mkdir(parents=True)

    # Function hierarchy: f2/f3 under Nutrition; f1 Defense; f4 unmapped on purpose.
    pd.DataFrame(
        {
            "Function Tag": ["f2 nutrition a", "f3 nutrition b", "f1 defense"],
            "Parent": ["nutrition", "nutrition", "defense"],
            "Parent Category": ["Nutrition", "Nutrition", "Defense"],
        }
    ).to_csv(repo.function_tag_path, sep="\t", index=False)

    rdb_rows = [
        _rdb_row("10.1000/aaa", "GenusA", "f2 nutrition a"),
        _rdb_row("10.1000/aaa", "GenusA", "f3 nutrition b"),
        _rdb_row("10.1000/bbb", "GenusB", "f1 defense", level="3"),
        _rdb_row("10.2000/ccc000", "GenusC", "f1 defense", level="4"),
        _rdb_row("10.1000/ddd-absent", "GenusD", "f2 nutrition a", level="2"),
    ]
    pd.DataFrame(rdb_rows, columns=RDB_COLUMNS).to_csv(
        repo.record_db_path, sep="\t", index=False
    )

    label_rows = [
        ["Amplicon", "S1", "Hostus maximum", "GenusA", "f2 nutrition a,f3 nutrition b", "R1", "10.1000/aaa"],
        ["Amplicon", "S2", "Hostus maximum", "GenusB", "f1 defense", "R2", "10.1000/aaa"],
        ["Metagenome", "S3", "Hostus minor", "GenusB", "f1 defense", "R3", "10.1000/bbb"],
        ["Amplicon", "S4", "Hostus minor", "GenusC", "f1 defense", "R4", "10.2000/ccc001"],
        ["Amplicon", "S5", "Hostus minor", "GenusC", "f2 nutrition a", "R5", "10.2000/ccc002"],
        ["Amplicon", "S6", "Hostus minor", "GenusD", "f2 nutrition a", "R6", "10.1000/ddd"],
        # Dual-modality SRA: amplicon labelled by study A, metagenome by study B.
        ["Amplicon", "S7", "Hostus maximum", "GenusA", "f2 nutrition a", "R7", "10.1000/aaa"],
        ["Metagenome", "S7", "Hostus maximum", "GenusB", "f1 defense", "R7", "10.1000/bbb"],
    ]
    pd.DataFrame(label_rows, columns=LABEL_COLUMNS).to_csv(
        repo.labels_path, sep="\t", index=False
    )

    _write_std_table(
        repo.amplicon_dir / "S1.tsv",
        [("d__Bacteria;p__Firmicutes;g__GenusA", 100), ("d__Bacteria;p__X;g__GenusC", 5)],
    )
    _write_std_table(
        repo.amplicon_dir / "S2.tsv", [("d__Bacteria;p__Firmicutes;g__GenusB", 50)]
    )
    _write_std_table(
        repo.metagenomic_dir / "S3.tsv",
        [("d__Bacteria;p__Firmicutes;g__GenusB", 1000), ("d__Bacteria;p__Y;g__GenusD_A", 3)],
    )
    _write_std_table(
        repo.amplicon_dir / "S4.tsv", [("d__Bacteria;p__X;g__GenusC_D_776786", 10)]
    )
    _write_std_table(
        repo.amplicon_dir / "S5.tsv", [("d__Bacteria;p__X;g__GenusC", 10)]
    )
    _write_std_table(
        repo.amplicon_dir / "S6.tsv", [("d__Bacteria;p__Y;g__GenusD", 10)]
    )
    _write_std_table(
        repo.amplicon_dir / "S7.tsv", [("d__Bacteria;p__Firmicutes;g__GenusA", 20)]
    )
    _write_std_table(
        repo.metagenomic_dir / "S7.tsv", [("d__Bacteria;p__Firmicutes;g__GenusB", 200)]
    )
    # Log files must be ignored by the sample index.
    _write_std_table(repo.amplicon_dir / "_processing_log.tsv", [("noise", 1)])
    return repo
