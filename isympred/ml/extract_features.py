#!/usr/bin/env python
# -*- coding: utf-8 -*-

"""
Step 2: Batch feature extraction using record_predictor

Generate feature matrices for all standardized samples.

Input:
    - Standardized sample files (Taxon, Abundance)
    - Symbiont database (record_db.tsv)
    - Prior labels (key_symbionts.tsv) for host information

Output:
    - Feature matrix for each sample (*_feature_matrix.tsv)

Usage:
    python extract_features.py \
        --input-dir data/ml_training/processed/standardized/ \
        --output-dir data/ml_training/processed/features/ \
        --db isympred/database/symbiont_record/record_db.tsv \
        --prior-labels data/ml_training/prior_labels/key_symbionts.tsv
"""

import os
import sys
import argparse
import pickle
import pandas as pd
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, as_completed

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from isympred.predictors.record_predictor import RecordPredictor
from isympred.predictors.record_predictor_probabilistic import RecordPredictorProbabilistic


def load_host_mapping(prior_labels_path):
    """
    Load SRA ID to Host mapping from prior labels.

    Args:
        prior_labels_path: Path to key_symbionts.tsv

    Returns:
        dict: {sra_id: host_species}
    """
    if not prior_labels_path or not Path(prior_labels_path).exists():
        return {}

    df = pd.read_csv(prior_labels_path, sep='\t')

    # Column name might be 'SRA ID' or 'SRA_ID'
    sra_col = None
    for col in ['SRA ID', 'SRA_ID', 'sra_id']:
        if col in df.columns:
            sra_col = col
            break

    host_col = None
    for col in ['Host', 'host', 'Host_Species']:
        if col in df.columns:
            host_col = col
            break

    if not sra_col or not host_col:
        print(f"[Warning] Could not find SRA ID or Host column in {prior_labels_path}")
        return {}

    # Create mapping (use first host if multiple entries for same SRA)
    host_mapping = {}
    for _, row in df.iterrows():
        sra_id = str(row[sra_col]).strip()
        host = str(row[host_col]).strip()
        if sra_id not in host_mapping and host and host.lower() != 'nan':
            host_mapping[sra_id] = host

    print(f"[Info] Loaded host mapping for {len(host_mapping)} samples")
    return host_mapping


def process_single_sample(args):
    """
    Process a single sample file.

    Args:
        args: tuple of (input_path, output_dir, db_path, host, use_probabilistic, doi_exclusion_map)

    Returns:
        dict: Processing result
    """
    input_path, output_dir, db_path, host, use_probabilistic, doi_exclusion_map = args
    input_path = Path(input_path)
    output_dir = Path(output_dir)

    # Extract SRA ID
    sra_id = input_path.stem  # e.g., SRR10725966

    result = {
        'sra_id': sra_id,
        'status': 'success',
        'error': None,
        'host': host,
        'feature_count': 0,
        'mode': 'probabilistic' if use_probabilistic else 'legacy'
    }

    # 获取该样本需要排除的 DOIs
    exclude_dois = None
    if doi_exclusion_map and sra_id in doi_exclusion_map:
        exclude_dois = doi_exclusion_map[sra_id]

    try:
        # Output path (use SRA ID as prefix)
        output_prefix = output_dir / sra_id

        if use_probabilistic:
            # === 使用新的概率推断框架 ===
            predictor = RecordPredictorProbabilistic(
                db_path=db_path,
                user_host=host,
                leaf_only=False
            )

            # Run prediction with feature matrix output (传递 DOI 排除参数)
            pred_result = predictor.predict(
                str(input_path),
                str(output_prefix),
                output_feature_matrix=True,
                exclude_dois=exclude_dois
            )

            # Check if feature matrix was generated
            if pred_result and pred_result.get('feature_matrix') is not None:
                result['feature_count'] = len(pred_result['feature_matrix'])
            else:
                result['status'] = 'no_features'
                result['error'] = 'No feature matrix generated (no matches found)'
        else:
            # === 使用旧的评分框架 ===
            predictor = RecordPredictor(
                db_path=db_path,
                host_db_path=None,
                user_host=host,
                leaf_only=False
            )

            # Run prediction (传递 DOI 排除参数)
            predictor.predict(str(input_path), str(output_prefix), exclude_dois=exclude_dois)

            # Check if feature matrix was generated
            feature_matrix_path = output_dir / f"{sra_id}_feature_matrix.tsv"
            if feature_matrix_path.exists():
                df = pd.read_csv(feature_matrix_path, sep='\t')
                result['feature_count'] = len(df)
            else:
                result['status'] = 'no_features'
                result['error'] = 'No feature matrix generated (no matches found)'

    except Exception as e:
        result['status'] = 'error'
        result['error'] = str(e)

    return result


def extract_features_batch(input_dir, output_dir, db_path, prior_labels_path=None, n_jobs=1, use_probabilistic=False, doi_exclusion_map=None):
    """
    Extract features for all samples in batch.

    Note: n_jobs=1 recommended due to ete3 NCBITaxa initialization issues.

    Args:
        input_dir: Directory containing standardized sample files
        output_dir: Output directory for feature matrices
        db_path: Path to symbiont database
        prior_labels_path: Path to prior labels (for host mapping)
        n_jobs: Number of parallel jobs (default: 1)
        use_probabilistic: Whether to use the probabilistic framework (default: False)
        doi_exclusion_map: dict mapping sra_id to set of DOIs to exclude for leave-one-DOI-out validation

    Returns:
        pd.DataFrame: Processing summary
    """
    input_dir = Path(input_dir)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    # Load host mapping
    host_mapping = {}
    if prior_labels_path:
        host_mapping = load_host_mapping(prior_labels_path)

    # Find input files (exclude log files, feature matrices, predictions, etc.)
    exclude_suffixes = [
        '_feature_matrix.tsv',
        '_predictions.tsv',
        '_functions.tsv',
        '_match_records.tsv',
        '_log.tsv',
        '_extraction_log.tsv'
    ]
    input_files = []
    for f in input_dir.glob("*.tsv"):
        # Skip files starting with underscore
        if f.name.startswith('_'):
            continue
        # Skip files with output suffixes
        if any(f.name.endswith(suf) for suf in exclude_suffixes):
            continue
        input_files.append(f)

    mode_str = "PROBABILISTIC (Phylogenetic Decay + Noisy-OR)" if use_probabilistic else "LEGACY (Score-based)"
    doi_excl_str = f"DOI exclusion enabled ({sum(len(v) for v in doi_exclusion_map.values()) if doi_exclusion_map else 0} entries)" if doi_exclusion_map else "No DOI exclusion"
    print(f"Found {len(input_files)} input files")
    print(f"Output directory: {output_dir}")
    print(f"Database: {db_path}")
    print(f"Host mapping available for {len(host_mapping)} samples")
    print(f"Mode: {mode_str}")
    print(f"DOI Exclusion: {doi_excl_str}")
    print("-" * 50)

    results = []

    # Process sequentially (ete3 has issues with multiprocessing)
    for i, input_path in enumerate(input_files, 1):
        sra_id = input_path.stem
        host = host_mapping.get(sra_id, None)

        # Suppress record_predictor output for batch processing
        import io
        from contextlib import redirect_stdout

        with redirect_stdout(io.StringIO()):
            result = process_single_sample((input_path, output_dir, db_path, host, use_probabilistic, doi_exclusion_map))

        results.append(result)

        # Progress update
        if i % 10 == 0 or i == len(input_files):
            success = sum(1 for r in results if r['status'] == 'success')
            print(f"Processed {i}/{len(input_files)} files... (Success: {success})")

    # Summary
    results_df = pd.DataFrame(results)

    success_count = (results_df['status'] == 'success').sum()
    no_features_count = (results_df['status'] == 'no_features').sum()
    error_count = (results_df['status'] == 'error').sum()

    print("-" * 50)
    print(f"Processing complete!")
    print(f"  Success: {success_count}")
    print(f"  No features: {no_features_count}")
    print(f"  Errors: {error_count}")

    if error_count > 0:
        print("\nErrors (first 10):")
        for _, row in results_df[results_df['status'] == 'error'].head(10).iterrows():
            print(f"  {row['sra_id']}: {row['error']}")

    # Save processing log
    log_path = output_dir / "_feature_extraction_log.tsv"
    results_df.to_csv(log_path, sep='\t', index=False)
    print(f"\nProcessing log saved to: {log_path}")

    # Summary statistics
    if success_count > 0:
        success_df = results_df[results_df['status'] == 'success']
        print(f"\nSummary statistics:")
        print(f"  Total samples with features: {success_count}")
        print(f"  Total Taxon-Function pairs: {success_df['feature_count'].sum()}")
        print(f"  Avg pairs per sample: {success_df['feature_count'].mean():.1f}")
        print(f"  Samples with host info: {(success_df['host'].notna()).sum()}")

    return results_df


def main():
    parser = argparse.ArgumentParser(
        description="Batch feature extraction using record_predictor"
    )
    parser.add_argument(
        '-i', '--input-dir',
        required=True,
        help="Directory containing standardized sample files"
    )
    parser.add_argument(
        '-o', '--output-dir',
        required=True,
        help="Output directory for feature matrices"
    )
    parser.add_argument(
        '-d', '--db',
        required=True,
        help="Path to symbiont database (record_db.tsv)"
    )
    parser.add_argument(
        '-l', '--labels',
        help="Path to prior labels file (for host mapping)"
    )
    parser.add_argument(
        '-j', '--jobs',
        type=int,
        default=1,
        help="Number of parallel jobs (default: 1, recommended due to ete3)"
    )
    parser.add_argument(
        '--probabilistic',
        action='store_true',
        default=False,
        help="Use probabilistic framework (Phylogenetic Decay + Noisy-OR) instead of legacy scoring"
    )
    parser.add_argument(
        '--doi-exclusion-map',
        type=str,
        default=None,
        help="Path to pickle file containing DOI exclusion map for leave-one-DOI-out validation"
    )

    args = parser.parse_args()

    # Load DOI exclusion map if provided
    doi_exclusion_map = None
    if args.doi_exclusion_map:
        with open(args.doi_exclusion_map, 'rb') as f:
            doi_exclusion_map = pickle.load(f)
        print(f"[Info] Loaded DOI exclusion map with {len(doi_exclusion_map)} entries")

    extract_features_batch(
        args.input_dir,
        args.output_dir,
        args.db,
        args.labels,
        args.jobs,
        args.probabilistic,
        doi_exclusion_map
    )


if __name__ == "__main__":
    main()
