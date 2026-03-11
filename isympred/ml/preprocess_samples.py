#!/usr/bin/env python
# -*- coding: utf-8 -*-

"""
Step 1: Preprocess raw QIIME taxonomy files

Convert raw QIIME format to standardized format for record_predictor.

Input format (QIIME):
    Feature ID                  Taxon                                           Confidence
    SRR10725966_10;size=656     d__Bacteria; p__Proteobacteria; ...             0.949

Output format (Standardized):
    Taxon                                           Abundance
    d__Bacteria;p__Proteobacteria;...               656

Usage:
    python preprocess_samples.py \
        --input-dir data/ml_training/raw_samples/ \
        --output-dir data/ml_training/processed/standardized/
"""

import os
import re
import argparse
import pandas as pd
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, as_completed


def extract_abundance_from_feature_id(feature_id):
    """
    Extract abundance from Feature ID.

    Example:
        'SRR10725966_10;size=656' -> 656
        'SRR10725966_10' -> 1 (default if no size)

    Args:
        feature_id: Feature ID string

    Returns:
        int: Abundance value
    """
    match = re.search(r'size=(\d+)', str(feature_id))
    if match:
        return int(match.group(1))
    return 1  # Default abundance if not specified


def standardize_taxon(taxon_str):
    """
    Standardize taxonomy string format.

    - Remove extra spaces after semicolons
    - Ensure consistent format: d__X;p__Y;c__Z;...

    Example:
        'd__Bacteria; p__Proteobacteria; c__Gamma...'
        -> 'd__Bacteria;p__Proteobacteria;c__Gamma...'

    Args:
        taxon_str: Raw taxonomy string

    Returns:
        str: Standardized taxonomy string
    """
    if pd.isna(taxon_str) or not taxon_str:
        return ""

    # Remove spaces after semicolons
    standardized = re.sub(r';\s+', ';', str(taxon_str).strip())

    return standardized


def process_single_file(input_path, output_dir):
    """
    Process a single QIIME taxonomy file.

    Args:
        input_path: Path to input file
        output_dir: Output directory

    Returns:
        dict: Processing result with status and stats
    """
    input_path = Path(input_path)
    output_dir = Path(output_dir)

    # Extract SRA ID from filename
    # Format: SRR10725966.qiime.taxonomy.tsv -> SRR10725966
    sra_id = input_path.name.split('.')[0]

    result = {
        'sra_id': sra_id,
        'input_file': str(input_path),
        'status': 'success',
        'error': None,
        'input_rows': 0,
        'output_rows': 0,
        'total_abundance': 0
    }

    try:
        # Read input file
        df = pd.read_csv(input_path, sep='\t')
        result['input_rows'] = len(df)

        # Check required columns
        if 'Taxon' not in df.columns:
            raise ValueError(f"Missing 'Taxon' column in {input_path}")

        # Extract abundance from Feature ID
        if 'Feature ID' in df.columns:
            df['Abundance'] = df['Feature ID'].apply(extract_abundance_from_feature_id)
        elif 'Abundance' in df.columns:
            pass  # Already has Abundance column
        else:
            # Default abundance = 1
            df['Abundance'] = 1

        # Standardize taxonomy
        df['Taxon'] = df['Taxon'].apply(standardize_taxon)

        # Remove empty taxa
        df = df[df['Taxon'].str.len() > 0]

        # Aggregate by Taxon (sum abundances for same taxon)
        df_agg = df.groupby('Taxon', as_index=False)['Abundance'].sum()

        # Sort by abundance (descending)
        df_agg = df_agg.sort_values('Abundance', ascending=False)

        # Output file
        output_path = output_dir / f"{sra_id}.tsv"
        df_agg.to_csv(output_path, sep='\t', index=False)

        result['output_rows'] = len(df_agg)
        result['total_abundance'] = df_agg['Abundance'].sum()
        result['output_file'] = str(output_path)

    except Exception as e:
        result['status'] = 'error'
        result['error'] = str(e)

    return result


def preprocess_samples(input_dir, output_dir, n_jobs=4):
    """
    Preprocess all QIIME taxonomy files in input directory.

    Args:
        input_dir: Directory containing raw QIIME files
        output_dir: Output directory for standardized files
        n_jobs: Number of parallel jobs

    Returns:
        pd.DataFrame: Processing summary
    """
    input_dir = Path(input_dir)
    output_dir = Path(output_dir)

    # Create output directory
    output_dir.mkdir(parents=True, exist_ok=True)

    # Find all input files
    input_files = list(input_dir.glob("*.qiime.taxonomy.tsv"))

    if not input_files:
        # Try other patterns
        input_files = list(input_dir.glob("*.tsv"))

    print(f"Found {len(input_files)} input files")
    print(f"Output directory: {output_dir}")
    print(f"Using {n_jobs} parallel jobs")
    print("-" * 50)

    results = []

    # Process files in parallel
    with ProcessPoolExecutor(max_workers=n_jobs) as executor:
        futures = {
            executor.submit(process_single_file, f, output_dir): f
            for f in input_files
        }

        for i, future in enumerate(as_completed(futures), 1):
            result = future.result()
            results.append(result)

            # Progress update
            if i % 50 == 0 or i == len(input_files):
                print(f"Processed {i}/{len(input_files)} files...")

    # Summary
    results_df = pd.DataFrame(results)

    success_count = (results_df['status'] == 'success').sum()
    error_count = (results_df['status'] == 'error').sum()

    print("-" * 50)
    print(f"Processing complete!")
    print(f"  Success: {success_count}")
    print(f"  Errors: {error_count}")

    if error_count > 0:
        print("\nErrors:")
        for _, row in results_df[results_df['status'] == 'error'].iterrows():
            print(f"  {row['sra_id']}: {row['error']}")

    # Save processing log
    log_path = output_dir / "_processing_log.tsv"
    results_df.to_csv(log_path, sep='\t', index=False)
    print(f"\nProcessing log saved to: {log_path}")

    # Summary statistics
    if success_count > 0:
        success_df = results_df[results_df['status'] == 'success']
        print(f"\nSummary statistics:")
        print(f"  Total samples: {success_count}")
        print(f"  Total taxa (sum): {success_df['output_rows'].sum()}")
        print(f"  Avg taxa per sample: {success_df['output_rows'].mean():.1f}")
        print(f"  Total reads: {success_df['total_abundance'].sum():,}")

    return results_df


def main():
    parser = argparse.ArgumentParser(
        description="Preprocess raw QIIME taxonomy files for ML training"
    )
    parser.add_argument(
        '-i', '--input-dir',
        required=True,
        help="Directory containing raw QIIME taxonomy files"
    )
    parser.add_argument(
        '-o', '--output-dir',
        required=True,
        help="Output directory for standardized files"
    )
    parser.add_argument(
        '-j', '--jobs',
        type=int,
        default=4,
        help="Number of parallel jobs (default: 4)"
    )

    args = parser.parse_args()

    preprocess_samples(args.input_dir, args.output_dir, args.jobs)


if __name__ == "__main__":
    main()
