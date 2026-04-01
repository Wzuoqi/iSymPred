#!/usr/bin/env python
# -*- coding: utf-8 -*-

"""
Step 1: Preprocess raw Kraken2 kreport files for metagenomic data

Convert raw Kraken2 kreport format to standardized format for record_predictor.

Kreport format (Kraken2):
    percentage  reads  reads_nz  rank  taxonomy  name
    99.85      66744  8         R     1         root
    97.84      65397  99        P     175       Pseudomonadota
    81.69      54604  54604     S     133433   SZZW01 sp009829915

Rank codes: U=unclassified, R=root, R1=kingdom, P=phylum, C=class,
            O=order, F=family, G=genus, S=species

Output format (Standardized):
    Taxon                                           Abundance
    d__Bacteria;p__Proteobacteria;...               65242

Usage:
    python preprocess_kreport.py \
        --input-dir data/ml_training/metagenomic/raw_samples/ \
        --output-dir data/ml_training/metagenomic/processed/standardized/

Output structure:
    data/ml_training/metagenomic/
    ├── raw_samples/
    │   └── {SRA_ID}.kreport
    └── processed/
        └── standardized/
            └── {SRA_ID}.tsv
"""

import re
import argparse
import pandas as pd
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, as_completed
from typing import Dict, List, Tuple, Optional


# Rank to prefix mapping for building taxonomy string
RANK_PREFIXES = {
    'R': 'r__',   # root
    'R1': 'd__',  # domain/kingdom (Bacteria, Archaea)
    'K': 'd__',  # kingdom (alternative notation)
    'P': 'p__',  # phylum
    'C': 'c__',  # class
    'O': 'o__',  # order
    'F': 'f__',  # family
    'G': 'g__',  # genus
    'S': 's__',  # species
}

# Ranks to keep for building full taxonomy string (from domain to species)
RANK_ORDER = ['R', 'R1', 'K', 'P', 'C', 'O', 'F', 'G', 'S']


def parse_kreport_line(line: str) -> Optional[Dict[str, str]]:
    """
    Parse a single line from kreport file.

    Args:
        line: A line from kreport file

    Returns:
        Dict with keys: percentage, reads, reads_nz, rank, taxonomy_id, name
        or None if line is invalid/empty
    """
    line = line.strip()
    if not line:
        return None

    # Split by whitespace
    parts = line.split()

    if len(parts) < 6:
        return None

    try:
        return {
            'percentage': float(parts[0]),
            'reads': int(parts[1]),
            'reads_nz': int(parts[2]),
            'rank': parts[3],
            'taxonomy_id': parts[4],
            'name': ' '.join(parts[5:]),  # name may contain spaces
        }
    except (ValueError, IndexError):
        return None


def build_taxonomy_string(
    taxonomy_stack: Dict[str, str],
    current_rank: str,
    current_name: str
) -> str:
    """
    Build a standardized taxonomy string from current lineage.

    Args:
        taxonomy_stack: Dict of rank -> name for ancestors
        current_rank: The rank of current entry
        current_name: The name of current entry

    Returns:
        Standardized taxonomy string like "d__Bacteria;p__Proteobacteria;..."
    """
    # Build the full taxonomy from root to current
    ranks_in_order = ['R1', 'K', 'P', 'C', 'O', 'F', 'G', 'S']

    taxonomy_parts = []

    for rank in ranks_in_order:
        if rank == current_rank:
            # Add current entry
            if current_rank in ('G', 'S'):
                taxonomy_parts.append(current_name)
            else:
                taxonomy_parts.append(current_name)
            break
        elif rank in taxonomy_stack:
            taxonomy_parts.append(taxonomy_stack[rank])

    # Actually, we need to build from domain down to current
    # Let me rebuild this properly
    lineage = {}

    # Add all ancestors
    for rank in ranks_in_order:
        if rank in taxonomy_stack:
            lineage[rank] = taxonomy_stack[rank]

    # Add current
    lineage[current_rank] = current_name

    # Build string in order
    result_parts = []
    for rank in ['R1', 'K', 'P', 'C', 'O', 'F', 'G', 'S']:
        if rank in lineage:
            name = lineage[rank]
            if rank == 'R1':
                prefix = 'd__'
            elif rank == 'K':
                prefix = 'd__'
            elif rank == 'P':
                prefix = 'p__'
            elif rank == 'C':
                prefix = 'c__'
            elif rank == 'O':
                prefix = 'o__'
            elif rank == 'F':
                prefix = 'f__'
            elif rank == 'G':
                prefix = 'g__'
            elif rank == 'S':
                prefix = 's__'

            result_parts.append(f"{prefix}{name}")

    return ';'.join(result_parts)


def process_single_kreport(
    input_path: Path,
    output_dir: Path,
    min_rank: str = 'G',
    min_reads: int = 0
) -> Dict:
    """
    Process a single kreport file.

    Kreport provides hierarchical taxonomy data. Each entry has a rank code
    (R1=domain, P=phylum, C=class, O=order, F=family, G=genus, S=species).
    We track rank changes to build correct lineage for each entry.

    IMPORTANT:缩进 (indentation) is NOT a reliable indicator of rank hierarchy
    in kreport files. Always use the rank code column, not indentation.

    Args:
        input_path: Path to input kreport file
        output_dir: Output directory
        min_rank: Minimum rank to include (default 'G' for genus+)
        min_reads: Minimum reads threshold

    Returns:
        dict: Processing result with status and stats
    """
    input_path = Path(input_path)
    output_dir = Path(output_dir)

    # Extract sample ID from filename
    sample_id = input_path.stem

    result = {
        'sample_id': sample_id,
        'input_file': str(input_path),
        'status': 'success',
        'error': None,
        'input_lines': 0,
        'output_rows': 0,
        'total_reads': 0,
    }

    try:
        entries = []
        # Track current lineage with awareness of rank hierarchy
        current_ranks = {}  # rank_code -> name for current path

        # Rank hierarchy: which ranks are subordinate to each rank
        # When we encounter a rank, we clear all subordinate ranks
        RANK_CLEAR_MAP = {
            'R1': ['P', 'C', 'O', 'F', 'G', 'S'],
            'P': ['C', 'O', 'F', 'G', 'S'],
            'C': ['O', 'F', 'G', 'S'],
            'O': ['F', 'G', 'S'],
            'F': ['G', 'S'],
            'G': ['S'],
            'S': [],
        }

        def clear_ranks(rank_list):
            """Clear specified ranks from current lineage."""
            for r in rank_list:
                current_ranks.pop(r, None)

        with open(input_path, 'r') as f:
            for line in f:
                parsed = parse_kreport_line(line)
                if not parsed:
                    continue

                result['input_lines'] += 1

                rank = parsed['rank']
                name = parsed['name']
                reads_nz = parsed['reads_nz']

                # Skip unclassified and root
                if rank in ('U', 'R'):
                    continue

                if rank not in RANK_ORDER:
                    continue

                # Clear subordinate ranks when moving to this rank
                if rank in RANK_CLEAR_MAP:
                    clear_ranks(RANK_CLEAR_MAP[rank])

                # Set current rank
                current_ranks[rank] = name

                # For genus and species, build taxonomy string
                if rank in ('G', 'S'):
                    taxonomy_str = build_taxonomy_string_from_lineage(
                        current_ranks, rank, name
                    )

                    entries.append({
                        'rank': rank,
                        'Taxon': taxonomy_str,
                        'Abundance': reads_nz,
                    })

        # Filter by minimum rank and reads threshold
        rank_order_idx = RANK_ORDER.index(min_rank) if min_rank in RANK_ORDER else 5
        filtered_entries = [
            e for e in entries
            if RANK_ORDER.index(e['rank']) <= rank_order_idx
            and e['Abundance'] >= min_reads
        ]

        # Create DataFrame
        if not filtered_entries:
            result['status'] = 'warning'
            result['error'] = 'No valid taxonomy entries found'
            df = pd.DataFrame(columns=['Taxon', 'Abundance'])
        else:
            df = pd.DataFrame(filtered_entries)[['Taxon', 'Abundance']]

            # Aggregate by Taxon (sum abundances for same taxon)
            df = df.groupby('Taxon', as_index=False)['Abundance'].sum()

            # Sort by abundance (descending)
            df = df.sort_values('Abundance', ascending=False)

        # Output file
        output_path = output_dir / f"{sample_id}.tsv"
        df.to_csv(output_path, sep='\t', index=False)

        result['output_rows'] = len(df)
        result['total_reads'] = int(df['Abundance'].sum()) if not df.empty else 0
        result['output_file'] = str(output_path)

    except Exception as e:
        result['status'] = 'error'
        result['error'] = str(e)
        import traceback
        traceback.print_exc()

    return result


def build_taxonomy_string_from_lineage(
    lineage: Dict[str, str],
    current_rank: str,
    current_name: str
) -> str:
    """
    Build a standardized taxonomy string from a lineage dict.

    Args:
        lineage: Dict mapping rank codes to names for the full lineage
        current_rank: The rank of the current (most specific) entry
        current_name: The name of the current entry

    Returns:
        Standardized taxonomy string like "d__Bacteria;p__Proteobacteria;c__Gammaproteobacteria;..."
    """
    # Define rank prefixes
    rank_prefix = {
        'R': 'r__',
        'R1': 'd__',
        'K': 'd__',
        'P': 'p__',
        'C': 'c__',
        'O': 'o__',
        'F': 'f__',
        'G': 'g__',
        'S': 's__',
    }

    # Define the order from domain to species
    rank_order = ['R1', 'K', 'P', 'C', 'O', 'F', 'G', 'S']

    # Build the taxonomy string
    parts = []

    for rank in rank_order:
        if rank in lineage:
            prefix = rank_prefix.get(rank, '')
            parts.append(f"{prefix}{lineage[rank]}")

    return ';'.join(parts)


def preprocess_kreport_samples(
    input_dir: Path,
    output_dir: Path,
    n_jobs: int = 4,
    min_rank: str = 'G',
    min_reads: int = 1
) -> pd.DataFrame:
    """
    Preprocess all kreport files in input directory.

    Args:
        input_dir: Directory containing raw kreport files
        output_dir: Output directory for standardized files
        n_jobs: Number of parallel jobs
        min_rank: Minimum rank to include (default 'G' for genus+)
        min_reads: Minimum reads threshold

    Returns:
        pd.DataFrame: Processing summary
    """
    input_dir = Path(input_dir)
    output_dir = Path(output_dir)

    # Create output directory
    output_dir.mkdir(parents=True, exist_ok=True)

    # Find all kreport files
    input_files = list(input_dir.glob("*.kreport"))

    if not input_files:
        print(f"No .kreport files found in {input_dir}")
        return pd.DataFrame()

    print(f"Found {len(input_files)} kreport files")
    print(f"Output directory: {output_dir}")
    print(f"Minimum rank: {min_rank}")
    print(f"Minimum reads: {min_reads}")
    print(f"Using {n_jobs} parallel jobs")
    print("-" * 50)

    results = []

    # Process files in parallel
    with ProcessPoolExecutor(max_workers=n_jobs) as executor:
        futures = {
            executor.submit(
                process_single_kreport, f, output_dir, min_rank, min_reads
            ): f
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
    warning_count = (results_df['status'] == 'warning').sum()
    error_count = (results_df['status'] == 'error').sum()

    print("-" * 50)
    print(f"Processing complete!")
    print(f"  Success: {success_count}")
    print(f"  Warnings: {warning_count}")
    print(f"  Errors: {error_count}")

    if error_count > 0:
        print("\nErrors:")
        for _, row in results_df[results_df['status'] == 'error'].iterrows():
            print(f"  {row['sample_id']}: {row['error']}")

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
        print(f"  Total reads: {success_df['total_reads'].sum():,}")

    return results_df


def main():
    parser = argparse.ArgumentParser(
        description="Preprocess raw Kraken2 kreport files for ML training"
    )
    parser.add_argument(
        '-i', '--input-dir',
        required=True,
        help="Directory containing raw kreport files"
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
    parser.add_argument(
        '--min-rank',
        type=str,
        default='S',
        choices=['R1', 'K', 'P', 'C', 'O', 'F', 'G', 'S'],
        help="Minimum taxonomic rank to include (default: S for species+)"
    )
    parser.add_argument(
        '--min-reads',
        type=int,
        default=1,
        help="Minimum reads threshold (default: 1)"
    )

    args = parser.parse_args()

    preprocess_kreport_samples(
        args.input_dir,
        args.output_dir,
        args.jobs,
        args.min_rank,
        args.min_reads
    )


if __name__ == "__main__":
    main()
