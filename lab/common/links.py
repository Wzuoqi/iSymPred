"""DOI normalisation and study-cluster grouping.

The split unit is the *study* (one publication), not the sample: samples
from the same paper must never straddle train/test, and the paper's
record_db rows must be removed from the training database while its
samples are tested.

Two data quirks make naive DOI matching leak:

1. 201 of the 305 label DOIs are Excel drag-fill artefacts (a run of
   consecutive integers sharing prefix/suffix, e.g.
   ``10.3389/fmicb.2023.1173697/8/9``). Each run is anchored by the real
   paper's DOI, which itself appears in the labels.
2. 41 SRAs carry labels from two studies (dual-modality samples), so the
   same SRA can legitimately list two DOIs.

``build_doi_clusters`` unions label DOIs into study clusters via
(1) co-occurrence on the same SRA and (2) trailing-integer adjacency,
with a guard against merging two DOIs that both exist in record_db.
"""

from __future__ import annotations

import logging
import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set

import pandas as pd

logger = logging.getLogger(__name__)

DOI_URL_RE = re.compile(r"^https?://(?:dx\.)?doi\.org/", re.IGNORECASE)
DOI_PFX_RE = re.compile(r"^doi:\s*", re.IGNORECASE)
# Trailing integer run of >= 3 digits, possibly followed by non-digit junk.
TRAILING_INT_RE = re.compile(r"^(.*?)(\d{3,})([^\d]*)$")


def normalize_doi(raw: Optional[str]) -> str:
    """Lowercase, strip URL/``doi:`` prefixes and trailing dots."""
    if raw is None or (isinstance(raw, float) and pd.isna(raw)):
        return ""
    s = str(raw).strip().lower()
    if not s or s in ("nan", "none", "n/a", "-"):
        return ""
    s = DOI_URL_RE.sub("", s)
    s = DOI_PFX_RE.sub("", s)
    return s.strip().rstrip(".")


class _UnionFind:
    """Tiny deterministic union-find: the preferred root is the one with
    the smaller (is-not-in-rdb, doi) key, so cluster IDs are stable."""

    def __init__(self, rdb_dois: Set[str]):
        self.parent: Dict[str, str] = {}
        self.rdb_dois = rdb_dois

    def find(self, x: str) -> str:
        parent = self.parent
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def _key(self, x: str) -> tuple:
        return (0 if x in self.rdb_dois else 1, x)

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return
        if self._key(ra) <= self._key(rb):
            self.parent[rb] = ra
        else:
            self.parent[ra] = rb


@dataclass
class DoiClusters:
    """Result of grouping label DOIs into study clusters.

    ``cluster_to_rdb_dois`` lists cluster DOIs that exist in record_db;
    ``cluster_to_excluded_rdb`` additionally includes *near-miss* rdb
    DOIs (numerically adjacent, deliberately not merged) so a fold never
    leaves an adjacent anchored paper in the training database.
    """

    doi_to_cluster: Dict[str, str]
    cluster_to_dois: Dict[str, List[str]]
    cluster_to_rdb_dois: Dict[str, List[str]]
    excel_artifact_dois: List[str] = field(default_factory=list)
    near_miss_rdb_dois: Dict[str, List[str]] = field(default_factory=dict)
    cluster_to_excluded_rdb: Dict[str, List[str]] = field(default_factory=dict)

    @property
    def clusters(self) -> List[str]:
        return sorted(self.cluster_to_dois)

    def summary(self) -> Dict[str, int]:
        return {
            "n_label_dois": len(self.doi_to_cluster),
            "n_clusters": len(self.cluster_to_dois),
            "n_clusters_with_rdb_doi": sum(1 for v in self.cluster_to_rdb_dois.values() if v),
            "n_clusters_with_rdb_association": sum(
                1 for v in self.cluster_to_excluded_rdb.values() if v
            ),
            "n_excel_artifact_dois_merged": len(self.excel_artifact_dois),
        }


def build_doi_clusters(labels_df: pd.DataFrame, rdb_dois: Set[str]) -> DoiClusters:
    """Union label DOIs into study clusters.

    Args:
        labels_df: frame with ``SRA_ID`` and ``norm_doi`` columns
            (see ``lab.common.assets.load_labels``).
        rdb_dois: normalized DOIs present in record_db.

    Returns:
        DoiClusters with deterministic cluster IDs (the lexicographically
        smallest record_db DOI in the cluster, else smallest DOI).
    """
    all_dois = sorted({d for d in labels_df["norm_doi"] if d})
    uf = _UnionFind(rdb_dois)
    for d in all_dois:
        uf.find(d)

    # Rule 1: DOIs co-occurring on the same SRA belong to one study
    # (dual-modality / multi-paper SRAs).
    for _, grp in labels_df.groupby("SRA_ID", sort=True):
        dois = sorted({d for d in grp["norm_doi"] if d})
        for d in dois[1:]:
            uf.union(dois[0], d)

    # Rule 2: consecutive trailing-integer runs (Excel drag-fill).
    by_template: Dict[tuple, List[tuple]] = defaultdict(list)
    for d in all_dois:
        m = TRAILING_INT_RE.match(d)
        if m:
            by_template[(m.group(1), m.group(3))].append((int(m.group(2)), d))
    for (_, _), items in sorted(by_template.items()):
        items.sort()
        for (n1, d1), (n2, d2) in zip(items, items[1:]):
            if n2 - n1 > 2:
                continue
            if d1 in rdb_dois and d2 in rdb_dois:
                logger.warning(
                    "Skipping Rule-2 merge of two distinct record_db DOIs: %s, %s", d1, d2
                )
                continue
            uf.union(d1, d2)

    # Collect components; canonical root = find() output (already deterministic).
    members: Dict[str, List[str]] = defaultdict(list)
    for d in all_dois:
        members[uf.find(d)].append(d)

    doi_to_cluster: Dict[str, str] = {}
    cluster_to_dois: Dict[str, List[str]] = {}
    cluster_to_rdb_dois: Dict[str, List[str]] = {}
    artifacts: List[str] = []
    for root, dois in members.items():
        dois = sorted(dois)
        rdb_hits = [d for d in dois if d in rdb_dois]
        cid = root  # union-find root is already the rdb-preferring smallest DOI
        doi_to_cluster.update({d: cid for d in dois})
        cluster_to_dois[cid] = dois
        cluster_to_rdb_dois[cid] = rdb_hits

    # Informational near-miss audit: record_db DOIs numerically adjacent
    # (same template, distance <= 2) to a cluster's DOIs but NOT merged.
    # Entries keep the full rdb DOI string so zero-padding is preserved.
    rdb_by_template: Dict[tuple, List[tuple]] = defaultdict(list)
    for d in sorted(rdb_dois):
        m = TRAILING_INT_RE.match(d)
        if m:
            rdb_by_template[(m.group(1), m.group(3))].append((int(m.group(2)), d))
    near_miss: Dict[str, List[str]] = {}
    for cid, dois in cluster_to_dois.items():
        hits: Set[str] = set()
        for d in dois:
            m = TRAILING_INT_RE.match(d)
            if not m:
                continue
            template, n = (m.group(1), m.group(3)), int(m.group(2))
            for r, candidate in rdb_by_template.get(template, []):
                if abs(r - n) <= 2 and candidate not in dois:
                    hits.add(candidate)
        if hits:
            near_miss[cid] = sorted(hits)

    # Exclusion set per cluster: member rdb DOIs + near-miss rdb DOIs
    # (leak-safe over-exclusion of numerically adjacent papers).
    cluster_to_excluded_rdb: Dict[str, List[str]] = {}
    for cid, dois in cluster_to_dois.items():
        excluded = sorted(set(cluster_to_rdb_dois[cid]) | set(near_miss.get(cid, [])))
        cluster_to_excluded_rdb[cid] = excluded
        if excluded:
            artifacts.extend(d for d in dois if d not in rdb_dois)

    return DoiClusters(
        doi_to_cluster=doi_to_cluster,
        cluster_to_dois=cluster_to_dois,
        cluster_to_rdb_dois=cluster_to_rdb_dois,
        excel_artifact_dois=sorted(set(artifacts)),
        near_miss_rdb_dois=near_miss,
        cluster_to_excluded_rdb=cluster_to_excluded_rdb,
    )
