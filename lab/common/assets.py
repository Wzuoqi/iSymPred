"""Unified loaders for the shared data assets (record_db, function_tag,
prior labels, standardized sample tables).

Every loader returns plain pandas frames with normalized columns so the
rest of the harness never touches the raw file quirks (the
``Functtion Tag`` typo, comma-joined tag cells, mixed-case DOIs).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple

import pandas as pd

from lab import REPO_ROOT
from lab.common.links import normalize_doi

EXCLUDE_OTHER = "other"
UNMAPPED_CATEGORY = "Unmapped"


@dataclass(frozen=True)
class AssetPaths:
    """Default locations of the shared assets inside the repo."""

    record_db: Path
    function_tag: Path
    labels: Path
    standardized_dirs: Tuple[Tuple[str, Path], ...]


def default_asset_paths(repo_root: Path = REPO_ROOT) -> AssetPaths:
    raw = repo_root / "data" / "raw"
    build = repo_root / "data" / "build"
    return AssetPaths(
        record_db=repo_root / "isympred" / "database" / "symbiont_record" / "record_db.tsv",
        function_tag=repo_root / "isympred" / "database" / "symbiont_record" / "function_tag.tsv",
        labels=raw / "labels" / "labels260331.tab",
        standardized_dirs=(
            ("Amplicon", build / "ml" / "amplicon" / "standardized"),
            ("Metagenome", build / "ml" / "metagenomic" / "standardized"),
        ),
    )


def sha256_of_file(path: Path, chunk_size: int = 1 << 20) -> str:
    """Content hash of a file, for reproducibility records."""
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            chunk = fh.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return "sha256:" + digest.hexdigest()


def load_record_db(path: Path) -> pd.DataFrame:
    """Load record_db.tsv (all columns as str, original order preserved)."""
    df = pd.read_csv(path, sep="\t", dtype=str)
    required = {
        "taxonomy",
        "host",
        "function",
        "symbiont_genus",
        "host_order",
        "evidence",
        "evidence_level",
    }
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"{path}: record_db missing required columns: {sorted(missing)}")
    return df


def load_function_tag(path: Path) -> pd.DataFrame:
    """Load function_tag.tsv (two-level function hierarchy)."""
    df = pd.read_csv(path, sep="\t", dtype=str)
    required = {"Function Tag", "Parent Category"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"{path}: function_tag missing required columns: {sorted(missing)}")
    return df


def build_function_universe(record_db: pd.DataFrame) -> List[str]:
    """The canonical evaluation label space: functions in record_db, minus
    the catch-all ``other``, lowercased and sorted (47 entries today)."""
    funcs = sorted({f.strip().lower() for f in record_db["function"].fillna("") if f.strip()})
    funcs = [f for f in funcs if f != EXCLUDE_OTHER]
    if not funcs:
        raise ValueError("function universe is empty")
    return funcs


def build_category_map(function_tag: pd.DataFrame, universe: List[str]) -> Dict[str, str]:
    """Map each function in the universe to its Parent Category.

    Functions absent from function_tag.tsv (6 of 47 today) map to
    ``Unmapped`` so no label is silently dropped.
    """
    mapping: Dict[str, str] = {}
    for _, row in function_tag.iterrows():
        tag = str(row["Function Tag"]).strip().lower()
        category = str(row["Parent Category"]).strip()
        if tag and category and category.lower() not in ("nan", "none", ""):
            mapping[tag] = category
    return {f: mapping.get(f, UNMAPPED_CATEGORY) for f in universe}


_LABEL_COL_HINTS = {
    "data_type": ("data type", "data_type", "datatype"),
    "sra_id": ("sra",),
    "host": ("host",),
    "symbiont": ("symbiont",),
    "function": ("function", "tag"),
    "record_id": ("record",),
    "doi": ("doi",),
}


def _sniff_label_columns(df: pd.DataFrame) -> Dict[str, str]:
    """Substring-based column detection (tolerates the Functtion typo)."""
    found: Dict[str, str] = {}
    lowered = {col: col.lower().replace("_", " ") for col in df.columns}
    for role, hints in _LABEL_COL_HINTS.items():
        for col in df.columns:
            if role in found:
                break
            if any(hint in lowered[col] for hint in hints):
                found[role] = col
    missing = [r for r in ("data_type", "sra_id", "symbiont", "function") if r not in found]
    if missing:
        raise ValueError(f"labels file missing columns for: {missing}; got {list(df.columns)}")
    return found


def _split_functions(cell: str) -> List[str]:
    """Comma-joined tag cell -> normalized function list."""
    return [t.strip().lower() for t in str(cell).split(",") if t.strip()]


def load_labels(path: Path) -> pd.DataFrame:
    """Load the prior-labels table into a normalized frame.

    Columns: Data_Type, SRA_ID, Host, Symbiont, Record_ID, DOI, norm_doi,
    Function (list of normalized tags), Sample_ID (``SRA::DataType``).
    Row order is preserved (positional indices are stable within a run).
    """
    raw = pd.read_csv(path, sep="\t", dtype=str)
    cols = _sniff_label_columns(raw)

    def s(series: pd.Series) -> pd.Series:
        return series.fillna("").str.strip()

    df = pd.DataFrame(
        {
            "Data_Type": s(raw[cols["data_type"]]),
            "SRA_ID": s(raw[cols["sra_id"]]),
            "Host": s(raw[cols["host"]]) if "host" in cols else "",
            "Symbiont": s(raw[cols["symbiont"]]),
            "Record_ID": s(raw[cols["record_id"]]) if "record_id" in cols else "",
            "DOI": s(raw[cols["doi"]]) if "doi" in cols else "",
        }
    )
    df["Function"] = raw[cols["function"]].fillna("").map(_split_functions)
    df["Sample_ID"] = df["SRA_ID"] + "::" + df["Data_Type"]
    df["norm_doi"] = df["DOI"].map(normalize_doi)
    return df


def build_sample_index(standardized_dirs: Tuple[Tuple[str, Path], ...]) -> Dict[str, Path]:
    """Map ``Sample_ID`` (``SRA::Modality``) -> standardized TSV path.

    Underscore-prefixed log files (``_processing_log.tsv``) are skipped.
    """
    index: Dict[str, Path] = {}
    for modality, directory in standardized_dirs:
        if not directory.is_dir():
            raise FileNotFoundError(f"standardized dir not found: {directory}")
        for f in sorted(directory.glob("*.tsv")):
            if f.name.startswith("_"):
                continue
            sample_id = f"{f.stem}::{modality}"
            if sample_id in index:
                raise ValueError(f"duplicate Sample_ID across modalities: {sample_id}")
            index[sample_id] = f
    return index
