"""Protocol -> fold manifests + fold-filtered record_db materialisation.

Protocol ``doi_blocked_v1`` (primary): the split unit is the study
(DOI cluster). For each test fold we (a) hold out all samples of the
test studies, (b) remove the studies' DOIs from record_db *and* from the
training labels — the "full-asset block split" that keeps a method from
grading itself on its own reading material.

The manifests and filtered databases are written once and read by every
baseline and every candidate direction, so DOI filtering is implemented
exactly once (this module) rather than re-implemented per method — the
place where the old pipeline's leakage bugs crept in.

Future protocols (``host_order_loo_v1``, ``taxon_coldstart_v1``) reuse
the same manifest/fold schema via the reserved ``excluded_host_orders``
and ``excluded_genera`` fields; no contract change.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd

from lab.common.assets import sha256_of_file
from lab.common.links import DoiClusters, build_doi_clusters, normalize_doi

PROTOCOL_DCI = "doi_blocked_v1"
MANIFEST_NAME = "manifest.json"
FUNCTION_TAG_COPY = "function_tag.tsv"


def _canonical_hash(obj) -> str:
    payload = json.dumps(obj, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return "sha256:" + hashlib.sha256(payload).hexdigest()


@dataclass
class SplitResult:
    manifest: Dict
    audit: List[str]

    @property
    def splits_dir(self) -> Path:
        return Path(self.manifest["splits_dir"])


def generate_doi_blocked_splits(
    record_db: pd.DataFrame,
    labels: pd.DataFrame,
    sample_index: Dict[str, Path],
    out_dir: Path,
    k: int = 5,
    function_tag_src: Optional[Path] = None,
    function_universe: Optional[List[str]] = None,
    input_hashes: Optional[Dict[str, str]] = None,
    top_m: int = 5,
    min_abundance: int = 0,
) -> SplitResult:
    """Build the K-fold DOI-blocked split and materialise all fold files.

    Everything is deterministic (no RNG): clusters are packed into folds
    by LPT (largest-cluster-first into the currently smallest fold).
    """
    if out_dir.exists() and any(out_dir.iterdir()):
        raise FileExistsError(f"output dir not empty: {out_dir} (use a fresh dir or --force)")
    out_dir.mkdir(parents=True, exist_ok=True)

    audit: List[str] = []

    # 1. Restrict labels to evaluable samples (those with a standardized table).
    eval_mask = labels["Sample_ID"].isin(sample_index)
    eval_labels = labels[eval_mask].reset_index(drop=True)
    n_missing_table = int((~eval_mask).sum())
    audit.append(f"标注行: {len(labels)} 总 / {len(eval_labels)} 可评估 / {n_missing_table} 无标准化表")

    # 2. Cluster the evaluable labels' DOIs into studies.
    rdb_dois = {d for d in record_db["evidence"].map(normalize_doi) if d}
    clusters: DoiClusters = build_doi_clusters(eval_labels, rdb_dois)
    eval_labels["cluster"] = eval_labels["norm_doi"].map(clusters.doi_to_cluster)

    # Invariant: one SRA never straddles clusters (Rule 1 guarantees it).
    spanning = eval_labels.groupby("SRA_ID")["cluster"].nunique()
    if (spanning > 1).any():
        bad = spanning[spanning > 1]
        raise AssertionError(f"SRA spanning multiple clusters: {bad.to_dict()}")

    # 3. Deterministic LPT bin-packing of clusters into folds.
    sizes = eval_labels.groupby("cluster")["Sample_ID"].nunique()
    ordered = sorted(sizes.items(), key=lambda kv: (-kv[1], kv[0]))
    mega_clusters = [cid for cid, _ in ordered[:top_m]]
    fold_load = [0] * k
    fold_clusters: List[List[str]] = [[] for _ in range(k)]
    for cid, n in ordered:
        f = min(range(k), key=lambda i: (fold_load[i], i))
        fold_clusters[f].append(cid)
        fold_load[f] += n
    audit.append(f"研究簇: {len(sizes)} 个可评估 | 各折测试样本数: {fold_load}")
    audit.append(
        f"Excel 连号占位 DOI 归并: {len(clusters.excel_artifact_dois)} 个 | "
        f"无 record_db DOI 的真实研究: "
        f"{sum(1 for v in clusters.cluster_to_rdb_dois.values() if not v)} 个"
    )
    if clusters.near_miss_rdb_dois:
        audit.append(f"近邻 DOI 未合并(信息): {clusters.near_miss_rdb_dois}")

    # 4. Per-fold materialisation.
    nd_series = record_db["evidence"].map(normalize_doi)
    if function_tag_src is not None:
        shutil.copyfile(function_tag_src, out_dir / FUNCTION_TAG_COPY)

    fold_hashes: List[str] = []
    for f in range(k):
        test_clusters = set(fold_clusters[f])
        # Member rdb DOIs + near-miss adjacent rdb DOIs (see links.DoiClusters).
        excluded_rdb = sorted(
            {d for c in test_clusters for d in clusters.cluster_to_excluded_rdb[c]}
        )
        excluded_label = sorted({d for c in test_clusters for d in clusters.cluster_to_dois[c]})

        keep_mask = ~nd_series.isin(excluded_rdb)
        filtered = record_db[keep_mask]
        rdb_name = f"record_db_fold_{f}.tsv"
        filtered.to_csv(out_dir / rdb_name, sep="\t", index=False)

        test_mask = eval_labels["cluster"].isin(test_clusters)
        test_samples = sorted(eval_labels.loc[test_mask, "Sample_ID"].unique())
        train_samples = sorted(set(sample_index) - set(test_samples))
        assert not (set(test_samples) & set(train_samples))

        train_name, test_name = f"labels_fold_{f}_train.tab", f"labels_fold_{f}_test.tab"
        # Function is stored comma-joined so the TSV round-trips cleanly.
        train_out = eval_labels.loc[~test_mask].copy()
        test_out = eval_labels.loc[test_mask].copy()
        train_out["Function"] = train_out["Function"].map(",".join)
        test_out["Function"] = test_out["Function"].map(",".join)
        train_out.to_csv(out_dir / train_name, sep="\t", index=False)
        test_out.to_csv(out_dir / test_name, sep="\t", index=False)

        mega_samples = sorted(
            eval_labels.loc[
                test_mask & eval_labels["cluster"].isin(mega_clusters), "Sample_ID"
            ].unique()
        )
        fold = {
            "protocol": PROTOCOL_DCI,
            "fold": f,
            "test_clusters": sorted(test_clusters),
            "excluded_rdb_dois": excluded_rdb,
            "excluded_label_dois": excluded_label,
            "excluded_host_orders": [],  # reserved: host_order_loo_v1
            "excluded_genera": [],  # reserved: taxon_coldstart_v1
            "filtered_record_db": rdb_name,
            "n_record_db_kept": int(keep_mask.sum()),
            "n_record_db_removed": int((~keep_mask).sum()),
            "train_sample_ids": train_samples,
            "test_sample_ids": test_samples,
            "mega_test_sample_ids": mega_samples,
            "labels_train": train_name,
            "labels_test": test_name,
            "n_test_label_rows": int(test_mask.sum()),
        }
        fold["manifest_hash"] = _canonical_hash(
            {key: val for key, val in fold.items() if key != "manifest_hash"}
        )
        fold_hashes.append(fold["manifest_hash"])
        (out_dir / f"fold_{f}.json").write_text(
            json.dumps(fold, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        audit.append(
            f"fold {f}: 测试样本 {len(test_samples)} (大研究样本 {len(mega_samples)}) | "
            f"剔除 record_db 记录 {fold['n_record_db_removed']} (DOI {len(excluded_rdb)} 个) | "
            f"剔除标注行 {fold['n_test_label_rows']}"
        )

    manifest = {
        "schema_version": "1.0",
        "protocol": PROTOCOL_DCI,
        "k_folds": k,
        "assignment_algorithm": "lpt_greedy_by_sample_count",
        "min_abundance": min_abundance,
        "input_hashes": dict(input_hashes or {}),
        "function_universe": list(function_universe or []),
        "mega_clusters": mega_clusters,
        "mega_cluster_sizes": [int(sizes[c]) for c in mega_clusters],
        "cluster_summary": {
            **clusters.summary(),
            "n_samples_evaluable": len(sample_index),
            "n_label_rows_evaluable": len(eval_labels),
            "n_label_rows_missing_std_file": n_missing_table,
        },
        "splits_dir": str(out_dir),
        "fold_hashes": fold_hashes,
    }
    manifest["split_hash"] = _canonical_hash(
        {
            key: val
            for key, val in manifest.items()
            if key not in ("split_hash", "splits_dir")  # path-independent
        }
    )
    (out_dir / MANIFEST_NAME).write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    audit.append(f"split_hash: {manifest['split_hash']}")
    return SplitResult(manifest=manifest, audit=audit)


def load_manifest(splits_dir: Path) -> Dict:
    return json.loads((splits_dir / MANIFEST_NAME).read_text(encoding="utf-8"))


def load_fold(splits_dir: Path, fold: int) -> Dict:
    return json.loads((splits_dir / f"fold_{fold}.json").read_text(encoding="utf-8"))


def load_fold_filtered_record_db(splits_dir: Path, fold: int, repo_root=None) -> pd.DataFrame:
    """Load the fold-filtered record_db (exactly what every method should read)."""
    fold_dict = load_fold(splits_dir, fold)
    path = splits_dir / fold_dict["filtered_record_db"]
    return pd.read_csv(path, sep="\t", dtype=str)


def verify_fold_isolation(splits_dir: Path, record_db_evidence_norm: Optional[set] = None) -> List[str]:
    """Integration check: for every fold, no test DOI survives in the
    filtered record_db and train/test samples are disjoint.

    Returns a list of problems (empty = clean).
    """
    problems: List[str] = []
    manifest = load_manifest(splits_dir)
    k = manifest["k_folds"]
    for f in range(k):
        fold = load_fold(splits_dir, f)
        filtered = load_fold_filtered_record_db(splits_dir, f)
        filtered_dois = {d for d in filtered["evidence"].map(normalize_doi) if d}
        leaked = sorted(set(fold["excluded_rdb_dois"]) & filtered_dois)
        if leaked:
            problems.append(f"fold {f}: test DOIs still in filtered record_db: {leaked[:5]}")
        if set(fold["train_sample_ids"]) & set(fold["test_sample_ids"]):
            problems.append(f"fold {f}: train/test sample overlap")
        if fold["manifest_hash"] not in manifest.get("fold_hashes", []):
            problems.append(f"fold {f}: manifest_hash not listed in manifest.json")
    return problems
