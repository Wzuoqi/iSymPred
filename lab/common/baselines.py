"""Leak-controlled adapters for the three existing methods.

Every extraction runs the *product code exactly as production does*
(``isympred.ml.extract_features.process_single_sample`` -> RecordPredictor
/ RecordPredictorProbabilistic) against the FOLD-FILTERED record_db from
``lab.common.splits``, in a process pool, resumable per sample through
the feature cache under ``data/build/lab/cache/features/``.

Methods (score tables under ``data/build/lab/scores/<method>/<protocol>/``):

===================  =======  =====================================================
record_predictor     CLEAN    ``Adjusted_Score_Max`` from the legacy feature matrix
record_probabilistic CLEAN    same column, probabilistic variant (footnote: known
                              product bug degenerates within-function scores)
pu_pretrained        LEAKED   ``models/combined`` scores the fold's CLEAN test
                              features — leakage lives in the model, not features;
                              reference row only, never "best baseline"
pu_retrained         CLEAN    per-fold PU Bagging trained via the product trainer
                              on the fold's train features + train labels
===================  =======  =====================================================
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from lab import DATA_LAB_ROOT, REPO_ROOT
from lab.common.assets import AssetPaths, build_sample_index, load_labels
from lab.common.contracts import SAMPLE_LEVEL_TAXON
from lab.common.splits import load_fold, load_manifest
from lab.common.universe import genus_from_lineage, parse_label_genus

logger = logging.getLogger(__name__)

ALL_METHODS = ("record_predictor", "record_probabilistic", "pu_pretrained", "pu_retrained")
LEAKAGE_BY_METHOD = {"pu_pretrained": "LEAKED"}
SPLIT_HASH_MARKER = "SPLIT_HASH"

SCORE_COLUMNS = ["Sample_ID", "Taxon", "Function", "score"]


def taxon_to_canonical_genus(taxon: str) -> str:
    """Feature-matrix Taxon values come in two shapes across predictor
    versions: full lineage strings (``...;g__X``) or short names
    (``X alvi``, ``X (sp.)``). A lineage-like string without a genus
    token (``;`` but no ``g__``) yields no genus."""
    text = str(taxon)
    if "g__" in text:
        return genus_from_lineage(text)
    if ";" in text:
        return ""
    return parse_label_genus(text)


def build_host_map(labels_df: pd.DataFrame) -> Dict[str, str]:
    """Deterministic ``SRA_ID -> host`` map (first non-empty per SRA)."""
    hosts = (
        labels_df[labels_df["Host"] != ""]
        .drop_duplicates(subset="SRA_ID", keep="first")
        .set_index("SRA_ID")["Host"]
    )
    return dict(hosts)


def _safe_process_sample(args: tuple):
    """Wrapper around the product ``process_single_sample``.

    The product predictor calls ``sys.exit(1)`` on zero-read input;
    ``SystemExit`` is a ``BaseException`` and would kill a pool worker,
    so it is caught here and reported as a normal error result.
    """
    try:
        from isympred.ml.extract_features import process_single_sample

        return process_single_sample(args)
    except SystemExit as exc:  # product code exits on empty input
        input_path = args[0]
        return {
            "sra_id": Path(input_path).stem,
            "status": "error",
            "error": f"SystemExit: {exc}",
            "host": args[3],
            "feature_count": 0,
            "mode": "probabilistic" if args[4] else "legacy",
        }
    except BaseException as exc:  # noqa: BLE001 — never kill the worker
        input_path = args[0]
        return {
            "sra_id": Path(input_path).stem,
            "status": "error",
            "error": f"{type(exc).__name__}: {exc}",
            "host": args[3],
            "feature_count": 0,
            "mode": "probabilistic" if args[4] else "legacy",
        }


def feature_matrix_to_scores(
    feat_path: Path,
    sample_id: str,
    score_column: str = "Adjusted_Score_Max",
) -> Tuple[pd.DataFrame, Dict[str, int]]:
    """One per-sample feature matrix -> canonical score rows.

    Rows are (Sample_ID, canonical genus, Function) with the score = max
    over species-level rows of the same genus. Genera that cannot be
    canonicalised are counted and skipped.
    """
    df = pd.read_csv(feat_path, sep="\t")
    if score_column not in df.columns or not {"Taxon", "Function"}.issubset(df.columns):
        raise ValueError(f"{feat_path}: not a feature matrix (columns: {list(df.columns)})")
    scores = pd.to_numeric(df[score_column], errors="coerce")
    ok = scores.notna() & np.isfinite(scores.fillna(np.nan))
    dropped = {
        "n_rows": int(len(df)),
        "n_rows_nonfinite_score": int((~ok).sum()),
        "n_rows_no_genus": 0,
    }
    df = df.loc[ok]
    scores = scores.loc[ok]

    genera = df["Taxon"].map(taxon_to_canonical_genus)
    dropped["n_rows_no_genus"] = int((genera == "").sum())
    keep = genera != ""
    out = pd.DataFrame(
        {
            "Sample_ID": sample_id,
            "Taxon": genera[keep],
            "Function": df.loc[keep, "Function"].astype(str).str.strip().str.lower(),
            "score": scores[keep].astype(float),
        }
    )
    out = out.groupby(["Sample_ID", "Taxon", "Function"], as_index=False)["score"].max()
    return out, dropped


@dataclass
class _ExtractionReport:
    n_total: int
    n_done: int
    n_skipped: int
    n_errors: int
    seconds: float
    n_no_features: int = 0  # product status: predictor ran, zero matches (expected)

    def summary(self, label: str) -> str:
        rate = (self.seconds / self.n_done) if self.n_done else 0.0
        eta = f" | 预计全量 {self.seconds / max(self.n_done, 1) * (self.n_total - self.n_done) / 60:.1f} min" if self.n_done < self.n_total else ""
        return (
            f"[{label}] {self.n_done}/{self.n_total} 提取 "
            f"(缓存跳过 {self.n_skipped}, 无匹配 {self.n_no_features}, "
            f"错误 {self.n_errors}) "
            f"耗时 {self.seconds:.1f}s ({rate:.2f}s/样本){eta}"
        )


class BaselineRunner:
    """Runs one or more baseline methods over all folds of a protocol."""

    def __init__(
        self,
        paths: AssetPaths,
        splits_dir: Path,
        protocol: str,
        cache_root: Path = DATA_LAB_ROOT / "cache",
        scores_root: Path = DATA_LAB_ROOT / "scores",
        models_root: Path = DATA_LAB_ROOT / "models",
        threads: int = 8,
        limit: Optional[int] = None,
        n_estimators: int = 100,
    ):
        self.paths = paths
        self.splits_dir = splits_dir
        self.protocol = protocol
        self.cache_root = cache_root
        self.scores_root = scores_root
        self.models_root = models_root
        self.threads = threads
        self.limit = limit
        self.n_estimators = n_estimators

        manifest = load_manifest(splits_dir)
        self.k = manifest["k_folds"]
        self.split_hash = manifest["split_hash"]
        self.folds: Tuple[int, ...] = tuple(range(self.k))
        self._sample_index: Optional[Dict[str, Path]] = None
        self._host_map: Optional[Dict[str, str]] = None

    # ------------------------------------------------------------------ utils
    @property
    def sample_index(self) -> Dict[str, Path]:
        if self._sample_index is None:
            self._sample_index = build_sample_index(self.paths.standardized_dirs)
        return self._sample_index

    @property
    def host_map(self) -> Dict[str, str]:
        if self._host_map is None:
            self._host_map = build_host_map(load_labels(self.paths.labels))
        return self._host_map

    def _features_dir(self, mode: str, fold: int, split: str) -> Path:
        return self.cache_root / "features" / self.protocol / mode / f"fold_{fold}" / split

    def _scores_dir(self, method: str) -> Path:
        return self.scores_root / method / self.protocol

    def _check_split_marker(self, directory: Path) -> None:
        marker = directory / SPLIT_HASH_MARKER
        if marker.exists() and marker.read_text(encoding="utf-8").strip() != self.split_hash:
            raise RuntimeError(
                f"{directory}: stale outputs from a different split "
                f"(marker != {self.split_hash}); delete the directory or regenerate scores"
            )

    def _write_split_marker(self, directory: Path) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        (directory / SPLIT_HASH_MARKER).write_text(self.split_hash + "\n", encoding="utf-8")

    # ------------------------------------------------------------- extraction
    def extract(
        self,
        fold: int,
        split: str,
        mode: str,
    ) -> _ExtractionReport:
        """Run product feature extraction for one fold/split/mode (resumable)."""

        fold_dict = load_fold(self.splits_dir, fold)
        sample_ids = list(fold_dict[f"{split}_sample_ids"])
        if self.limit:
            sample_ids = sample_ids[: self.limit]

        out_base = self._features_dir(mode, fold, split)
        out_base.mkdir(parents=True, exist_ok=True)
        self._check_split_marker(out_base.parent.parent.parent)
        self._write_split_marker(out_base.parent.parent.parent)

        use_probabilistic = mode == "prob"
        db_path = self.splits_dir / fold_dict["filtered_record_db"]

        jobs: List[tuple] = []
        for sid in sample_ids:
            modality = sid.split("::", 1)[1]
            sra = sid.split("::", 1)[0]
            std_path = self.sample_index.get(sid)
            if std_path is None:
                raise FileNotFoundError(f"no standardized table for {sid}")
            out_dir = out_base / modality
            out_dir.mkdir(parents=True, exist_ok=True)
            feat = out_dir / f"{sra}_feature_matrix.tsv"
            if feat.exists():
                continue
            host = self.host_map.get(sra, "")
            jobs.append((str(std_path), str(out_dir), str(db_path), host, use_probabilistic, None))

        report = _ExtractionReport(
            n_total=len(sample_ids), n_done=len(sample_ids) - len(jobs),
            n_skipped=len(sample_ids) - len(jobs), n_errors=0, seconds=0.0,
        )
        if not jobs:
            return report

        started = time.time()
        n_finished = 0
        from multiprocessing import Pool

        with Pool(processes=self.threads) as pool:
            for result in pool.imap_unordered(_safe_process_sample, jobs, chunksize=1):
                n_finished += 1
                status = result.get("status")
                if status == "no_features":
                    # Product ran fine but nothing matched the fold-filtered
                    # db — expected under leak-free scoring, 0 scored rows.
                    report.n_no_features += 1
                elif status != "success":
                    report.n_errors += 1
                    if report.n_errors <= 5:
                        logger.warning("extract error %s: %s", result.get("sra_id"), result.get("error"))
                if n_finished % 100 == 0:
                    elapsed = time.time() - started
                    rate = elapsed / n_finished
                    remaining = (len(jobs) - n_finished) * rate
                    print(
                        f"    {mode}/fold_{fold}/{split}: {n_finished}/{len(jobs)} "
                        f"({elapsed:.0f}s, 剩余 ~{remaining / 60:.1f} min)",
                        flush=True,
                    )
        report.n_done += n_finished
        report.seconds = time.time() - started
        return report

    # ----------------------------------------------------------- score tables
    def _lookup_scores_for_fold(
        self, fold: int, mode: str, score_column: str = "Adjusted_Score_Max"
    ) -> pd.DataFrame:
        """Aggregate the cached feature matrices of one fold into a score table."""
        fold_dict = load_fold(self.splits_dir, fold)
        frames: List[pd.DataFrame] = []
        drop_log: Dict[str, int] = {}
        for sid in fold_dict["test_sample_ids"]:
            modality, sra = sid.split("::", 1)[1], sid.split("::", 1)[0]
            feat = self._features_dir(mode, fold, "test") / modality / f"{sra}_feature_matrix.tsv"
            if not feat.exists():
                continue
            table, dropped = feature_matrix_to_scores(feat, sid, score_column)
            for key, val in dropped.items():
                drop_log[key] = drop_log.get(key, 0) + val
            frames.append(table)
        if not frames:
            raise RuntimeError(
                f"no cached feature matrices for fold {fold} mode {mode}; run extraction first"
            )
        scores = pd.concat(frames, ignore_index=True)
        scores = scores.groupby(["Sample_ID", "Taxon", "Function"], as_index=False)["score"].max()
        logger.info("fold %s score rows %s (drop log %s)", fold, len(scores), drop_log)
        return scores

    def _write_scores(self, method: str, scores: pd.DataFrame, fold: int) -> Path:
        out_dir = self._scores_dir(method)
        self._check_split_marker(out_dir)
        self._write_split_marker(out_dir)
        out = out_dir / f"fold_{fold}.tsv"
        scores.to_csv(out, sep="\t", index=False)
        return out

    # ----------------------------------------------------------------- methods
    def run(self, method: str) -> List[Path]:
        if method == "record_predictor":
            return self._run_lookup("record_predictor", mode="record", use_probabilistic=False)
        if method == "record_probabilistic":
            return self._run_lookup(
                "record_probabilistic", mode="prob", use_probabilistic=True
            )
        if method == "pu_pretrained":
            return self._run_pu_pretrained()
        if method == "pu_retrained":
            return self._run_pu_retrained()
        raise ValueError(f"unknown baseline method: {method}")

    def _run_lookup(self, method: str, mode: str, use_probabilistic: bool) -> List[Path]:
        written: List[Path] = []
        for fold in self.folds:
            report = self.extract(fold, "test", mode)
            print(report.summary(f"{method} fold {fold}"), flush=True)
            if self.limit:
                continue
            scores = self._lookup_scores_for_fold(fold, mode)
            written.append(self._write_scores(method, scores, fold))
        return written

    def _predict_with_model(
        self, model_dir: Path, test_frames: List[Tuple[str, pd.DataFrame]]
    ) -> pd.DataFrame:
        from isympred.ml.predictor import PUPredictor

        predictor = PUPredictor(str(model_dir))
        combined = pd.concat(
            [df.assign(Sample_ID=sid) for sid, df in test_frames], ignore_index=True
        )
        result = predictor.predict_dataframe(combined, calibrate=True)
        # Normalise to the score-table contract BEFORE aggregating:
        # canonical genus + lowercase function.
        genus = result["Taxon"].map(taxon_to_canonical_genus)
        result = result.assign(Taxon=genus, Function=result["Function"].astype(str).str.strip().str.lower())
        result = result[result["Taxon"] != ""]
        scores = result.groupby(["Sample_ID", "Taxon", "Function"], as_index=False)[
            "PU_Probability"
        ].max()
        scores = scores.rename(columns={"PU_Probability": "score"})
        return scores[SCORE_COLUMNS]

    def _load_test_feature_frames(self, fold: int) -> List[Tuple[str, pd.DataFrame]]:
        frames: List[Tuple[str, pd.DataFrame]] = []
        for sid in load_fold(self.splits_dir, fold)["test_sample_ids"]:
            modality, sra = sid.split("::", 1)[1], sid.split("::", 1)[0]
            feat = self._features_dir("record", fold, "test") / modality / f"{sra}_feature_matrix.tsv"
            if feat.exists():
                frames.append((sid, pd.read_csv(feat, sep="\t")))
        if not frames:
            raise RuntimeError(f"no test features cached for fold {fold}; extract record first")
        return frames

    def _run_pu_pretrained(self) -> List[Path]:
        # Leakage lives in the model: features are the fold's CLEAN ones.
        model_dir = REPO_ROOT / "data" / "build" / "ml" / "models" / "combined"
        if not (model_dir / "pu_model.pkl").exists():
            raise FileNotFoundError(f"pretrained PU model not found: {model_dir}")
        for fold in self.folds:
            report = self.extract(fold, "test", "record")
            if report.n_done:
                print(report.summary(f"features for pu_pretrained fold {fold}"), flush=True)
            if self.limit:
                continue
            frames = self._load_test_feature_frames(fold)
            scores = self._predict_with_model(model_dir, frames)
            path = self._write_scores("pu_pretrained", scores, fold)
            print(f"[pu_pretrained] fold {fold}: {len(scores)} scored rows -> {path}", flush=True)
        if self.limit:
            return []
        return [self._scores_dir("pu_pretrained") / f"fold_{f}.tsv" for f in self.folds]

    def _run_pu_retrained(self) -> List[Path]:
        from isympred.ml.merge_and_label import merge_and_label
        from isympred.ml.trainer import train_pu_model

        written: List[Path] = []
        for fold in self.folds:
            t0 = time.time()
            report_train = self.extract(fold, "train", "record")
            report_test = self.extract(fold, "test", "record")
            print(
                report_train.summary(f"pu_retrained fold {fold} train提取")
                + " | "
                + report_test.summary("test复用"),
                flush=True,
            )
            if self.limit:
                continue

            fold_dict = load_fold(self.splits_dir, fold)
            labels_train = self.splits_dir / fold_dict["labels_train"]
            model_dir = self.models_root / "pu_retrained" / self.protocol / f"fold_{fold}"
            model_dir.mkdir(parents=True, exist_ok=True)

            merged_frames = []
            for modality in ("Amplicon", "Metagenome"):
                features_dir = self._features_dir("record", fold, "train") / modality
                if not any(features_dir.glob("*_feature_matrix.tsv")):
                    continue
                merged_path = self._features_dir("record", fold, "train") / f"merged_{modality}.tsv"
                merge_and_label(
                    features_dir=str(features_dir),
                    prior_labels_path=str(labels_train),
                    output_path=str(merged_path),
                )
                merged_frames.append(pd.read_csv(merged_path, sep="\t"))
            if not merged_frames:
                raise RuntimeError(f"fold {fold}: no training features merged")
            merged_all = self._features_dir("record", fold, "train") / "merged_all.tsv"
            pd.concat(merged_frames, ignore_index=True).to_csv(merged_all, sep="\t", index=False)

            print(
                f"  [pu_retrained] fold {fold}: 训练数据 {sum(len(f) for f in merged_frames)} 行 "
                f"-> {merged_all.name}",
                flush=True,
            )
            train_pu_model(
                data_path=str(merged_all),
                output_dir=str(model_dir),
                n_estimators=self.n_estimators,
                val_ratio=0.2,
                random_state=42 + fold,
            )

            frames = self._load_test_feature_frames(fold)
            scores = self._predict_with_model(model_dir, frames)
            written.append(self._write_scores("pu_retrained", scores, fold))
            print(
                f"[pu_retrained] fold {fold}: 完成 ({time.time() - t0:.0f}s) "
                f"| {len(scores)} scored rows",
                flush=True,
            )
        return written
