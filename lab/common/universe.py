"""Canonical genus universe + evaluation ground truth.

The exam for every method is: for each test sample, all genera detected
in its standardized table (abundance > ``min_abundance``) crossed with
the 47-function universe. This deliberately does NOT depend on the old
predictor's matches — the merged training matrix only contains pairs the
record predictor hit (median 2 functions per taxon-sample), which would
make cold-start gains invisible by construction.

Genus normalisation is deterministic and handles the observed dirt:
GTDB suffixes (``_A``, ``_D_776786``), ``Candidatus`` prefixes, NBSP
characters, and 'unclassified'-style placeholders.
"""

from __future__ import annotations

import gzip
import json
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple

import pandas as pd

GENUS_TOKEN_RE = re.compile(r"g__([^;]+)")
GTDB_SUFFIX_RE = re.compile(r"(?:_[A-Z]+)+(?:_\d+)*$|_\d+$")
NON_GENUS = {"", "unclassified", "unknown", "none", "na", "other", "incertae sedis"}
CANDIDATUS = "candidatus "


def clean_genus_name(raw) -> str:
    """Canonical lowercase genus key from a raw genus token or name."""
    if raw is None or (isinstance(raw, float) and pd.isna(raw)):
        return ""
    s = str(raw).replace("\xa0", " ").strip()
    s = re.sub(r"\s+", " ", s)
    while True:  # strip stacked GTDB suffixes until stable
        ns = GTDB_SUFFIX_RE.sub("", s)
        if ns == s:
            break
        s = ns
    s = s.strip().lower()
    if s in NON_GENUS:
        return ""
    if s.startswith(CANDIDATUS):
        s = s[len(CANDIDATUS):].strip()
    return s


def genus_from_lineage(taxon: str) -> str:
    """Extract the canonical genus from a ``d__...;g__X;s__Y`` lineage."""
    match = GENUS_TOKEN_RE.search(str(taxon))
    return clean_genus_name(match.group(1)) if match else ""


def parse_label_genus(symbiont: str) -> str:
    """Canonical genus from the labels' Symbiont column (may be a genus,
    genus+species, strain, or 'Candidatus X')."""
    tokens = re.sub(r"\s+", " ", str(symbiont).replace("\xa0", " ").strip()).split()
    if not tokens:
        return ""
    if tokens[0].lower() == "candidatus" and len(tokens) > 1:
        return clean_genus_name(tokens[1])
    return clean_genus_name(tokens[0])


def extract_sample_genera(std_path: Path, min_abundance: int = 0) -> frozenset:
    """All canonical genera with abundance > min_abundance in one sample."""
    df = pd.read_csv(std_path, sep="\t", usecols=["Taxon", "Abundance"])
    genera: Set[str] = set()
    for taxon, abundance in zip(df["Taxon"].astype(str), df["Abundance"]):
        if abundance <= min_abundance:
            continue
        genus = genus_from_lineage(taxon)
        if genus:
            genera.add(genus)
    return frozenset(genera)


def build_sample_genera(
    sample_index: Dict[str, Path], min_abundance: int = 0
) -> Dict[str, List[str]]:
    """Parse every standardized table (sequential; ~1 min for 3,517 files)."""
    out: Dict[str, List[str]] = {}
    for sample_id in sorted(sample_index):
        genera = extract_sample_genera(sample_index[sample_id], min_abundance)
        out[sample_id] = sorted(genera)
    return out


def load_or_build_sample_genera(
    sample_index: Dict[str, Path],
    cache_path: Optional[Path],
    min_abundance: int = 0,
) -> Dict[str, List[str]]:
    """Load the genera cache if it matches the sample index, else rebuild.

    Cache format: gzip-compressed JSON of ``{Sample_ID: [sorted genera]}``.
    """
    if cache_path is not None and cache_path.exists():
        opener = gzip.open if cache_path.suffix == ".gz" else open
        with opener(cache_path, "rt", encoding="utf-8") as fh:  # type: ignore[operator]
            cached = json.load(fh)
        if set(cached) == set(sample_index):
            return cached
    genera = build_sample_genera(sample_index, min_abundance)
    if cache_path is not None:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(cache_path, "wt", encoding="utf-8") as fh:
            json.dump(genera, fh, ensure_ascii=False)
    return genera


@dataclass
class FoldGroundTruth:
    """Compact ground truth for one test fold (nothing is materialised for
    the ~1.6e8 negative cells; only positives and totals are stored)."""

    test_sample_ids: List[str]
    row_positives: Set[Tuple[str, str, str]]  # (Sample_ID, genus, function)
    sample_positives: Dict[str, frozenset]  # Sample_ID -> {function, ...}
    n_row_total_cells: int
    n_pos_row: int
    n_pos_sample_cells: int  # sum over samples of #positive functions
    accounting: Dict[str, object] = field(default_factory=dict)

    def subset_without_samples(self, exclude: Iterable[str]) -> "FoldGroundTruth":
        """Same ground truth restricted to samples not in ``exclude``."""
        excluded = set(exclude)
        keep = [s for s in self.test_sample_ids if s not in excluded]
        row_pos = {t for t in self.row_positives if t[0] not in excluded}
        sample_pos = {s: v for s, v in self.sample_positives.items() if s not in excluded}
        genera_n = self.accounting.get("_genera_per_sample", {})
        n_cells = sum(int(genera_n.get(s, 0)) for s in keep) * int(
            self.accounting.get("_n_functions", 0)
        )
        return FoldGroundTruth(
            test_sample_ids=keep,
            row_positives=row_pos,
            sample_positives=sample_pos,
            n_row_total_cells=n_cells,
            n_pos_row=len(row_pos),
            n_pos_sample_cells=sum(len(v) for v in sample_pos.values()),
            accounting=self.accounting,
        )


def build_fold_ground_truth(
    test_sample_ids: List[str],
    labels_test: pd.DataFrame,
    sample_genera: Dict[str, List[str]],
    function_universe: List[str],
) -> FoldGroundTruth:
    """Build ground truth for one fold.

    Row-level positives require the labelled symbiont's genus to be
    detected in the sample; sample-level positives count every labelled
    (sample, function) pair regardless. Unmatched tuples are counted and
    reported, never silently dropped.
    """
    universe = set(function_universe)
    genera_lookup = {s: frozenset(g) for s, g in sample_genera.items()}

    row_positives: Set[Tuple[str, str, str]] = set()
    sample_positives: Dict[str, Set[str]] = {s: set() for s in test_sample_ids}
    n_rows = n_tuples = n_matched = n_unknown_func = 0
    unmatched_genera: Counter = Counter()
    test_set = set(test_sample_ids)

    for _, row in labels_test.iterrows():
        sample_id = row["Sample_ID"]
        if sample_id not in test_set:
            continue
        n_rows += 1
        genus = parse_label_genus(row["Symbiont"])
        for func in row["Function"]:
            if func not in universe:
                n_unknown_func += 1
                continue
            n_tuples += 1
            sample_positives.setdefault(sample_id, set()).add(func)
            if genus and genus in genera_lookup.get(sample_id, frozenset()):
                row_positives.add((sample_id, genus, func))
                n_matched += 1
            else:
                unmatched_genera[genus or "(空)"] += 1

    genera_per_sample = {s: len(genera_lookup.get(s, ())) for s in test_sample_ids}
    n_cells = sum(genera_per_sample.values()) * len(function_universe)
    accounting = {
        "n_label_rows": n_rows,
        "n_tuples_total": n_tuples,
        "n_tuples_matched_in_universe": n_matched,
        "n_tuples_unmatched_taxon": n_tuples - n_matched,
        "n_unknown_functions_skipped": n_unknown_func,
        "label_universe_coverage": (n_matched / n_tuples) if n_tuples else 0.0,
        "top_unmatched_genera": dict(unmatched_genera.most_common(10)),
        "_genera_per_sample": genera_per_sample,
        "_n_functions": len(function_universe),
    }
    return FoldGroundTruth(
        test_sample_ids=list(test_sample_ids),
        row_positives=row_positives,
        sample_positives={s: frozenset(v) for s, v in sample_positives.items()},
        n_row_total_cells=n_cells,
        n_pos_row=len(row_positives),
        n_pos_sample_cells=sum(len(v) for v in sample_positives.values()),
        accounting=accounting,
    )
