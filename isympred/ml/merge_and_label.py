#!/usr/bin/env python
# -*- coding: utf-8 -*-

"""
Step 3: Merge feature matrices and assign PU labels

Merge all sample feature matrices and assign Positive/Unlabeled labels
based on prior annotations.

Input:
    - Feature matrices from Step 2 (*_feature_matrix.tsv)
    - Prior labels (key_symbionts.tsv)

Output:
    - Merged training data with PU labels (merged_training_data.tsv)

Usage:
    python merge_and_label.py \
        --features-dir data/ml_training/processed/features/ \
        --prior-labels data/ml_training/prior_labels/key_symbionts.tsv \
        --output data/ml_training/processed/merged_training_data.tsv
"""

import os
import re
import argparse
import pickle
import pandas as pd
from pathlib import Path
from collections import defaultdict


def load_prior_labels(prior_labels_path):
    """
    Load and parse prior labels file.

    Handles:
    - Multiple function tags per row (comma-separated)
    - Multiple symbionts per sample (separate rows)

    Args:
        prior_labels_path: Path to key_symbionts.tsv

    Returns:
        dict: {(sra_id, symbiont_normalized, function_tag): record_info}
        set: Set of all (sra_id, symbiont_normalized, function_tag) tuples
    """
    df = pd.read_csv(prior_labels_path, sep='\t')

    # Identify columns
    col_mapping = {
        'sra_id': None,
        'host': None,
        'symbiont': None,
        'function': None,
        'record_id': None,
        'doi': None
    }

    for col in df.columns:
        col_lower = col.lower().replace(' ', '_')
        if 'sra' in col_lower:
            col_mapping['sra_id'] = col
        elif 'host' in col_lower:
            col_mapping['host'] = col
        elif 'symbiont' in col_lower:
            col_mapping['symbiont'] = col
        elif 'function' in col_lower or 'tag' in col_lower:
            col_mapping['function'] = col
        elif 'record' in col_lower:
            col_mapping['record_id'] = col
        elif 'doi' in col_lower:
            col_mapping['doi'] = col

    print(f"[Info] Column mapping: {col_mapping}")

    # Parse labels
    positive_labels = set()
    label_info = {}

    for _, row in df.iterrows():
        sra_id = str(row[col_mapping['sra_id']]).strip()
        symbiont = str(row[col_mapping['symbiont']]).strip()
        functions_raw = str(row[col_mapping['function']]).strip()
        host = str(row[col_mapping['host']]).strip() if col_mapping['host'] else ''
        record_id = str(row[col_mapping['record_id']]).strip() if col_mapping['record_id'] else ''
        doi = str(row[col_mapping['doi']]).strip() if col_mapping['doi'] else ''

        # Normalize symbiont name (lowercase, remove strain info)
        symbiont_normalized = normalize_symbiont_name(symbiont)

        # Split multiple function tags
        functions = [f.strip() for f in functions_raw.split(',') if f.strip()]

        for func in functions:
            func_normalized = func.strip().lower()
            key = (sra_id, symbiont_normalized, func_normalized)
            positive_labels.add(key)
            label_info[key] = {
                'host': host,
                'record_id': record_id,
                'doi': doi,
                'original_symbiont': symbiont,
                'original_function': func
            }

    print(f"[Info] Loaded {len(positive_labels)} positive labels")
    print(f"[Info] Unique SRA IDs: {len(set(k[0] for k in positive_labels))}")
    print(f"[Info] Unique Symbionts: {len(set(k[1] for k in positive_labels))}")
    print(f"[Info] Unique Functions: {len(set(k[2] for k in positive_labels))}")

    return positive_labels, label_info


def build_doi_exclusion_map(prior_labels_path, output_path=None):
    """
    Build DOI exclusion map for leave-one-DOI-out validation.

    建立 (sra_id, symbiont_norm, func_norm) → set(DOIs) 的映射
    用于特征提取时排除对应 DOI 的记录，避免标签泄露

    Args:
        prior_labels_path: Path to prior labels file
        output_path: Optional path to save the DOI map as pickle

    Returns:
        dict: {(sra_id, symbiont_norm, func_norm): set([doi1, doi2, ...])}
    """
    df = pd.read_csv(prior_labels_path, sep='\t')

    # Identify columns
    col_mapping = {
        'sra_id': None,
        'symbiont': None,
        'function': None,
        'doi': None
    }

    for col in df.columns:
        col_lower = col.lower().replace(' ', '_')
        if 'sra' in col_lower:
            col_mapping['sra_id'] = col
        elif 'symbiont' in col_lower:
            col_mapping['symbiont'] = col
        elif 'function' in col_lower or 'tag' in col_lower:
            col_mapping['function'] = col
        elif 'doi' in col_lower:
            col_mapping['doi'] = col

    doi_map = defaultdict(set)

    for _, row in df.iterrows():
        sra_id = str(row[col_mapping['sra_id']]).strip()
        symbiont = normalize_symbiont_name(row[col_mapping['symbiont']])
        functions_raw = str(row[col_mapping['function']]).strip()
        doi = str(row[col_mapping['doi']]).strip() if col_mapping['doi'] else ''

        if not doi or doi.lower() in ['nan', 'none', '', '-']:
            continue

        functions = [f.strip() for f in functions_raw.split(',') if f.strip()]
        for func in functions:
            func_norm = func.strip().lower()
            key = (sra_id, symbiont, func_norm)
            doi_map[key].add(doi)

    print(f"[Info] Built DOI exclusion map with {len(doi_map)} entries")
    total_dois = sum(len(v) for v in doi_map.values())
    print(f"[Info] Total DOI references: {total_dois}")
    unique_dois = set()
    for dois in doi_map.values():
        unique_dois.update(dois)
    print(f"[Info] Unique DOIs: {len(unique_dois)}")

    # Save to pickle if output path provided
    if output_path:
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, 'wb') as f:
            pickle.dump(dict(doi_map), f)
        print(f"[Info] DOI exclusion map saved to: {output_path}")

    return dict(doi_map)


def load_doi_exclusion_map(pkl_path):
    """
    Load DOI exclusion map from pickle file.

    Args:
        pkl_path: Path to pickle file

    Returns:
        dict: {(sra_id, symbiont_norm, func_norm): set([doi1, doi2, ...])}
    """
    with open(pkl_path, 'rb') as f:
        doi_map = pickle.load(f)
    print(f"[Info] Loaded DOI exclusion map with {len(doi_map)} entries")
    return doi_map


def normalize_symbiont_name(name):
    """
    Normalize symbiont name for matching.

    Examples:
        'Lactococcus' -> 'lactococcus'
        'Proteus vulgaris Ld01' -> 'proteus vulgaris'
        'Burkholderia' -> 'burkholderia'

    Args:
        name: Raw symbiont name

    Returns:
        str: Normalized name (lowercase, no strain info)
    """
    if not name or pd.isna(name):
        return ''

    # Lowercase
    name = str(name).lower().strip()

    # Remove strain identifiers (e.g., 'Ld01', 'str. xxx')
    name = re.sub(r'\s+(str\.?|strain)\s+\S+', '', name)
    name = re.sub(r'\s+[a-z]{1,2}\d+$', '', name)  # e.g., 'Ld01'

    # Remove extra whitespace
    name = ' '.join(name.split())

    return name


def extract_genus_species_from_taxon(taxon):
    """
    Extract genus and species from feature matrix Taxon column.

    Examples:
        'Lactobacillus (sp.)' -> ('lactobacillus', None)
        'Snodgrassella alvi' -> ('snodgrassella', 'snodgrassella alvi')
        'Wolbachia pipientis' -> ('wolbachia', 'wolbachia pipientis')

    Args:
        taxon: Taxon string from feature matrix

    Returns:
        tuple: (genus_normalized, species_normalized)
    """
    if not taxon or pd.isna(taxon):
        return '', ''

    taxon = str(taxon).strip()

    # Remove '(sp.)' suffix
    taxon_clean = re.sub(r'\s*\(sp\.\)\s*$', '', taxon)

    parts = taxon_clean.split()

    if len(parts) == 0:
        return '', ''
    elif len(parts) == 1:
        # Genus only
        return parts[0].lower(), ''
    else:
        # Genus + species
        genus = parts[0].lower()
        species = ' '.join(parts[:2]).lower()  # First two words
        return genus, species


def normalize_function_tag(func):
    """
    Normalize function tag for matching.

    Args:
        func: Function tag string

    Returns:
        str: Normalized function tag (lowercase)
    """
    if not func or pd.isna(func):
        return ''
    return str(func).lower().strip()


def match_taxon_to_symbiont(taxon, symbiont_set):
    """
    Try to match a taxon from feature matrix to a symbiont in prior labels.

    Matching strategy:
    1. Exact species match
    2. Genus match

    Args:
        taxon: Taxon string from feature matrix
        symbiont_set: Set of normalized symbiont names from prior labels

    Returns:
        str or None: Matched symbiont name, or None if no match
    """
    genus, species = extract_genus_species_from_taxon(taxon)

    # Try species match first
    if species and species in symbiont_set:
        return species

    # Try genus match
    if genus and genus in symbiont_set:
        return genus

    # Try partial match (symbiont contains genus)
    for symbiont in symbiont_set:
        if genus and genus in symbiont:
            return symbiont
        if symbiont in genus:
            return symbiont

    return None


def merge_and_label(features_dir, prior_labels_path, output_path):
    """
    Merge all feature matrices and assign PU labels.

    Args:
        features_dir: Directory containing feature matrices
        prior_labels_path: Path to prior labels file
        output_path: Output path for merged data

    Returns:
        pd.DataFrame: Merged training data
    """
    features_dir = Path(features_dir)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Load prior labels
    positive_labels, label_info = load_prior_labels(prior_labels_path)

    # Get unique symbionts for matching
    symbiont_set = set(k[1] for k in positive_labels)
    print(f"\n[Info] Symbiont set for matching: {symbiont_set}")

    # Find feature matrix files
    feature_files = list(features_dir.glob("*_feature_matrix.tsv"))
    print(f"\n[Info] Found {len(feature_files)} feature matrix files")

    # Merge all feature matrices
    all_data = []
    match_stats = defaultdict(int)

    for feature_file in feature_files:
        # Extract SRA ID from filename
        sra_id = feature_file.stem.replace('_feature_matrix', '')

        try:
            df = pd.read_csv(feature_file, sep='\t')
        except Exception as e:
            print(f"[Warning] Failed to read {feature_file}: {e}")
            continue

        if df.empty:
            continue

        # Add SRA_ID column
        df['SRA_ID'] = sra_id

        # Process each row
        for idx, row in df.iterrows():
            taxon = row['Taxon']
            function = row['Function']

            # Normalize function
            func_normalized = normalize_function_tag(function)

            # Try to match taxon to symbiont
            matched_symbiont = match_taxon_to_symbiont(taxon, symbiont_set)

            # Check if this is a positive label
            is_positive = False
            matched_key = None

            if matched_symbiont:
                key = (sra_id, matched_symbiont, func_normalized)
                if key in positive_labels:
                    is_positive = True
                    matched_key = key
                    match_stats['positive_matched'] += 1

            # Assign label
            # P = 1 (Positive, experimentally confirmed)
            # U = 0 (Unlabeled, unknown)
            df.at[idx, 'Label'] = 1 if is_positive else 0
            df.at[idx, 'Matched_Symbiont'] = matched_symbiont if matched_symbiont else ''
            df.at[idx, 'Label_Type'] = 'P' if is_positive else 'U'

        all_data.append(df)

    # Concatenate all data
    merged_df = pd.concat(all_data, ignore_index=True)

    # Reorder columns
    cols = ['SRA_ID', 'Taxon', 'Function', 'Label', 'Label_Type', 'Matched_Symbiont'] + \
           [c for c in merged_df.columns if c not in ['SRA_ID', 'Taxon', 'Function', 'Label', 'Label_Type', 'Matched_Symbiont']]
    merged_df = merged_df[cols]

    # Statistics
    total_rows = len(merged_df)
    positive_count = (merged_df['Label'] == 1).sum()
    unlabeled_count = (merged_df['Label'] == 0).sum()

    print(f"\n" + "=" * 50)
    print(f"Merge and Label Complete!")
    print(f"=" * 50)
    print(f"Total Taxon-Function pairs: {total_rows}")
    print(f"Positive (P): {positive_count} ({positive_count/total_rows*100:.2f}%)")
    print(f"Unlabeled (U): {unlabeled_count} ({unlabeled_count/total_rows*100:.2f}%)")
    print(f"\nClass ratio (U:P): {unlabeled_count/positive_count:.1f}:1" if positive_count > 0 else "")

    # Check coverage of prior labels
    matched_prior = set()
    for _, row in merged_df[merged_df['Label'] == 1].iterrows():
        sra_id = row['SRA_ID']
        symbiont = row['Matched_Symbiont']
        func = normalize_function_tag(row['Function'])
        matched_prior.add((sra_id, symbiont, func))

    coverage = len(matched_prior) / len(positive_labels) * 100 if positive_labels else 0
    print(f"\nPrior label coverage: {len(matched_prior)}/{len(positive_labels)} ({coverage:.1f}%)")

    # Show unmatched prior labels
    unmatched = positive_labels - matched_prior
    if unmatched:
        print(f"\nUnmatched prior labels (first 10):")
        for i, (sra, sym, func) in enumerate(list(unmatched)[:10]):
            print(f"  {sra} | {sym} | {func}")
        if len(unmatched) > 10:
            print(f"  ... and {len(unmatched) - 10} more")

    # Save merged data
    merged_df.to_csv(output_path, sep='\t', index=False)
    print(f"\nMerged data saved to: {output_path}")

    # Also save a summary
    summary_path = output_path.parent / "merge_summary.txt"
    with open(summary_path, 'w') as f:
        f.write(f"Merge and Label Summary\n")
        f.write(f"=" * 50 + "\n")
        f.write(f"Total Taxon-Function pairs: {total_rows}\n")
        f.write(f"Positive (P): {positive_count} ({positive_count/total_rows*100:.2f}%)\n")
        f.write(f"Unlabeled (U): {unlabeled_count} ({unlabeled_count/total_rows*100:.2f}%)\n")
        f.write(f"Class ratio (U:P): {unlabeled_count/positive_count:.1f}:1\n" if positive_count > 0 else "")
        f.write(f"\nPrior label coverage: {len(matched_prior)}/{len(positive_labels)} ({coverage:.1f}%)\n")
        f.write(f"\nUnmatched prior labels: {len(unmatched)}\n")

    print(f"Summary saved to: {summary_path}")

    return merged_df


def main():
    parser = argparse.ArgumentParser(
        description="Merge feature matrices and assign PU labels"
    )
    parser.add_argument(
        '-f', '--features-dir',
        required=True,
        help="Directory containing feature matrices"
    )
    parser.add_argument(
        '-p', '--prior-labels',
        required=True,
        help="Path to prior labels file (key_symbionts.tsv)"
    )
    parser.add_argument(
        '-o', '--output',
        required=True,
        help="Output path for merged training data"
    )

    args = parser.parse_args()

    merge_and_label(args.features_dir, args.prior_labels, args.output)


if __name__ == "__main__":
    main()
