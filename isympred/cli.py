#!/usr/bin/env python
# -*- coding: utf-8 -*-

"""
CLI interface for iSymPred using Click framework.
"""

import click
from isympred import __version__


@click.group()
@click.version_option(version=__version__)
def main():
    """
    iSymPred - Insect Symbiont Predictor

    Predict symbiont functions from 16S amplicon or metagenomic data
    with insect host context support.
    """
    pass


@main.command("build-db")
@click.option(
    "--input-dir",
    "-i",
    type=click.Path(exists=True),
    required=True,
    help="Directory containing raw reference data (Excel/Fasta files from assets/)",
)
@click.option(
    "--output-dir",
    "-o",
    type=click.Path(),
    default="data/build/db",
    help="Output directory for built database (default: data/build/db)",
)
@click.option(
    "--db-type",
    "-t",
    type=click.Choice(["taxonomy", "gene", "all"], case_sensitive=False),
    default="all",
    help="Type of database to build: taxonomy (16S), gene (metagenomic), or all",
)
def build_db(input_dir, output_dir, db_type):
    """
    Build internal database from raw reference data.

    Converts Excel/Fasta files from assets/ into optimized internal
    database format for fast querying.
    """
    click.echo(f"Building {db_type} database...")
    click.echo(f"Input directory: {input_dir}")
    click.echo(f"Output directory: {output_dir}")

    # TODO: Implement database building logic
    click.echo("Database building not yet implemented.")


@main.command("predict-16s")
@click.option(
    "--input",
    "-i",
    type=click.Path(exists=True),
    required=True,
    help="Input file: OTU table (BIOM/TSV) or taxonomy assignment file",
)
@click.option(
    "--output",
    "-o",
    type=click.Path(),
    required=True,
    help="Output file for functional predictions",
)
@click.option(
    "--host",
    "-h",
    type=str,
    default=None,
    help="Insect host name for context-aware prediction (optional)",
)
@click.option(
    "--db-path",
    "-d",
    type=click.Path(exists=True),
    default="data/build/db/taxonomy_db",
    help="Path to taxonomy database (default: data/build/db/taxonomy_db)",
)
@click.option(
    "--format",
    "-f",
    type=click.Choice(["biom", "tsv"], case_sensitive=False),
    default="tsv",
    help="Input file format (default: tsv)",
)
def predict_16s(input, output, host, db_path, format):
    """
    Predict symbiont functions from 16S amplicon data.

    Uses taxonomy-to-function mapping with optional insect host context
    to predict functional profiles of microbial communities.
    """
    click.echo("Running 16S-based prediction...")
    click.echo(f"Input file: {input}")
    click.echo(f"Output file: {output}")
    click.echo(f"Host context: {host if host else 'None (general prediction)'}")
    click.echo(f"Database: {db_path}")
    click.echo(f"Format: {format}")

    # TODO: Implement 16S prediction logic
    click.echo("16S prediction not yet implemented.")


@main.command("predict-meta")
@click.option(
    "--input",
    "-i",
    type=click.Path(exists=True),
    required=True,
    help="Input file: gene sequences (FASTA) or gene IDs (TSV)",
)
@click.option(
    "--output",
    "-o",
    type=click.Path(),
    required=True,
    help="Output file for functional predictions",
)
@click.option(
    "--mode",
    "-m",
    type=click.Choice(["sequence", "id"], case_sensitive=False),
    default="sequence",
    help="Input mode: sequence (FASTA for DIAMOND search) or id (direct gene ID mapping)",
)
@click.option(
    "--db-path",
    "-d",
    type=click.Path(exists=True),
    default="data/build/db/gene_db",
    help="Path to gene database (default: data/build/db/gene_db)",
)
@click.option(
    "--threads",
    "-t",
    type=int,
    default=4,
    help="Number of threads for DIAMOND search (default: 4)",
)
@click.option(
    "--evalue",
    "-e",
    type=float,
    default=1e-5,
    help="E-value threshold for DIAMOND search (default: 1e-5)",
)
def predict_meta(input, output, mode, db_path, threads, evalue):
    """
    Predict symbiont functions from metagenomic data.

    Uses gene sequence alignment (DIAMOND) or direct gene ID mapping
    to predict functional profiles from metagenomic datasets.
    """
    click.echo("Running metagenomic prediction...")
    click.echo(f"Input file: {input}")
    click.echo(f"Output file: {output}")
    click.echo(f"Mode: {mode}")
    click.echo(f"Database: {db_path}")

    if mode == "sequence":
        click.echo(f"DIAMOND threads: {threads}")
        click.echo(f"E-value threshold: {evalue}")

    # TODO: Implement metagenomic prediction logic
    click.echo("Metagenomic prediction not yet implemented.")


# =============================================================================
# Data Preprocessing Commands
# =============================================================================

@main.command("preprocess-qiime")
@click.option(
    "--input",
    "-i",
    type=click.Path(exists=True),
    required=True,
    help="Input directory containing raw QIIME2 taxonomy files",
)
@click.option(
    "--output",
    "-o",
    type=click.Path(),
    required=True,
    help="Output directory for standardized files",
)
@click.option(
    "--threads",
    "-t",
    type=int,
    default=4,
    help="Number of parallel threads (default: 4)",
)
@click.option(
    "--verbose",
    "-v",
    is_flag=True,
    default=False,
    help="Enable verbose output",
)
def preprocess_qiime(input, output, threads, verbose):
    """
    Preprocess raw QIIME2 taxonomy files for ML training (amplicon data).

    Converts QIIME2 taxonomy format to standardized TSV format.
    Each input file should be named with SRA ID (e.g., SRR123456.qiime.taxonomy.tsv).

    Example:
        isympred preprocess-qiime -i raw_samples/ -o standardized/ -t 8
    """
    from isympred.ml.preprocess_samples import preprocess_samples

    click.echo("=" * 60)
    click.echo("Amplicon (QIIME2) Taxonomy File Preprocessing")
    click.echo("=" * 60)
    click.echo(f"Input directory:  {input}")
    click.echo(f"Output directory: {output}")
    click.echo(f"Threads:          {threads}")
    click.echo("-" * 60)

    try:
        results_df = preprocess_samples(
            input_dir=input,
            output_dir=output,
            n_jobs=threads
        )

        success_count = (results_df['status'] == 'success').sum()
        error_count = (results_df['status'] == 'error').sum()

        click.echo("-" * 60)
        click.echo("Preprocessing completed!")
        click.echo(f"  Success: {success_count}")
        click.echo(f"  Errors:  {error_count}")

        if success_count > 0:
            success_df = results_df[results_df['status'] == 'success']
            click.echo(f"  Total taxa:    {success_df['output_rows'].sum():,}")
            click.echo(f"  Avg taxa/sample: {success_df['output_rows'].mean():.1f}")
            click.echo(f"  Total reads:   {success_df['total_abundance'].sum():,}")

        if error_count > 0:
            click.echo(f"\nErrors encountered:")
            for _, row in results_df[results_df['status'] == 'error'].head(5).iterrows():
                click.echo(f"  {row['sra_id']}: {row['error']}")

        click.echo(f"\nOutput directory: {output}")

    except Exception as e:
        click.echo(f"Error during preprocessing: {e}", err=True)
        raise click.Abort()


@main.command("preprocess-kraken")
@click.option(
    "--input",
    "-i",
    type=click.Path(exists=True),
    required=True,
    help="Input directory containing raw Kraken2 kreport files",
)
@click.option(
    "--output",
    "-o",
    type=click.Path(),
    required=True,
    help="Output directory for standardized files",
)
@click.option(
    "--threads",
    "-t",
    type=int,
    default=4,
    help="Number of parallel threads (default: 4)",
)
@click.option(
    "--min-rank",
    "-r",
    type=click.Choice(['R1', 'K', 'P', 'C', 'O', 'F', 'G', 'S'], case_sensitive=False),
    default="S",
    help="Minimum taxonomic rank to include (default: S for species+)",
)
@click.option(
    "--min-reads",
    type=int,
    default=1,
    help="Minimum reads threshold (default: 1)",
)
@click.option(
    "--verbose",
    "-v",
    is_flag=True,
    default=False,
    help="Enable verbose output",
)
def preprocess_kraken(input, output, threads, min_rank, min_reads, verbose):
    """
    Preprocess raw Kraken2 kreport files for ML training (metagenomic data).

    Converts Kraken2 kreport format to standardized TSV format.
    Each input file should be named with SRA ID (e.g., SRR123456.kreport).

    Example:
        isympred preprocess-kraken -i raw_samples/ -o standardized/ -t 8 -r S
    """
    from isympred.ml.preprocess_kreport import preprocess_kreport_samples

    click.echo("=" * 60)
    click.echo("Metagenomic (Kraken2) Kreport Preprocessing")
    click.echo("=" * 60)
    click.echo(f"Input directory:  {input}")
    click.echo(f"Output directory: {output}")
    click.echo(f"Threads:          {threads}")
    click.echo(f"Minimum rank:    {min_rank}")
    click.echo(f"Minimum reads:    {min_reads}")
    click.echo("-" * 60)

    try:
        results_df = preprocess_kreport_samples(
            input_dir=input,
            output_dir=output,
            n_jobs=threads,
            min_rank=min_rank.upper(),
            min_reads=min_reads
        )

        success_count = (results_df['status'] == 'success').sum()
        warning_count = (results_df['status'] == 'warning').sum()
        error_count = (results_df['status'] == 'error').sum()

        click.echo("-" * 60)
        click.echo("Preprocessing completed!")
        click.echo(f"  Success:  {success_count}")
        click.echo(f"  Warnings: {warning_count}")
        click.echo(f"  Errors:   {error_count}")

        if success_count > 0:
            success_df = results_df[results_df['status'] == 'success']
            click.echo(f"  Total taxa:      {success_df['output_rows'].sum():,}")
            click.echo(f"  Avg taxa/sample: {success_df['output_rows'].mean():.1f}")
            click.echo(f"  Total reads:     {success_df['total_reads'].sum():,}")

        if error_count > 0:
            click.echo(f"\nErrors encountered:")
            for _, row in results_df[results_df['status'] == 'error'].head(5).iterrows():
                click.echo(f"  {row['sample_id']}: {row['error']}")

        click.echo(f"\nOutput directory: {output}")

    except Exception as e:
        click.echo(f"Error during preprocessing: {e}", err=True)
        raise click.Abort()


@main.command("extract-features")
@click.option(
    "--input",
    "-i",
    type=click.Path(exists=True),
    required=True,
    help="Input directory containing standardized sample files",
)
@click.option(
    "--output",
    "-o",
    type=click.Path(),
    required=True,
    help="Output directory for feature matrices",
)
@click.option(
    "--db",
    "-d",
    type=click.Path(exists=True),
    required=True,
    help="Path to symbiont database (record_db.tsv)",
)
@click.option(
    "--labels",
    "-l",
    type=click.Path(exists=True),
    required=True,
    help="Path to prior labels file (key_symbionts.tsv)",
)
@click.option(
    "--threads",
    "-t",
    type=int,
    default=1,
    help="Number of parallel threads (default: 1, recommended due to ete3)",
)
@click.option(
    "--probabilistic",
    "-p",
    is_flag=True,
    default=False,
    help="Use probabilistic framework (Phylogenetic Decay + Noisy-OR) instead of legacy scoring",
)
@click.option(
    "--doi-exclusion-map",
    type=click.Path(exists=True),
    default=None,
    help="Path to pickle file containing DOI exclusion map for leave-one-DOI-out validation",
)
@click.option(
    "--verbose",
    "-v",
    is_flag=True,
    default=False,
    help="Enable verbose output",
)
def extract_features(input, output, db, labels, threads, probabilistic, doi_exclusion_map, verbose):
    """
    Extract features from standardized samples using RecordPredictor.

    Generates feature matrices for ML training, including:
    - CLR_Abundance, Match_Level_Score, Host_Match_Weight_Max
    - Evidence_Level_Max, Adjusted_Score_Max, DB_Literature_Count
    - Shannon_Index, Rank_By_Abundance

    Example:
        isympred extract-features -i standardized/ -o features/ -d record_db.tsv -l labels.tsv

    For probabilistic framework:
        isympred extract-features -i standardized/ -o features/ -d record_db.tsv -l labels.tsv --probabilistic

    For leave-one-DOI-out validation (to avoid label leakage):
        isympred extract-features -i standardized/ -o features/ -d record_db.tsv -l labels.tsv --doi-exclusion-map doi_map.pkl
    """
    import pickle
    from isympred.ml.extract_features import extract_features_batch

    mode_str = "PROBABILISTIC (Phylogenetic Decay + Noisy-OR)" if probabilistic else "LEGACY (Score-based)"

    # Load DOI exclusion map if provided
    doi_map = None
    if doi_exclusion_map:
        with open(doi_exclusion_map, 'rb') as f:
            doi_map = pickle.load(f)
        click.echo(f"[Info] Loaded DOI exclusion map with {len(doi_map)} entries")

    click.echo("=" * 60)
    click.echo("Feature Extraction")
    click.echo("=" * 60)
    click.echo(f"Input directory:  {input}")
    click.echo(f"Output directory: {output}")
    click.echo(f"Database:         {db}")
    click.echo(f"Labels:           {labels}")
    click.echo(f"Threads:          {threads}")
    click.echo(f"Mode:             {mode_str}")
    click.echo(f"DOI Exclusion:    {'Enabled' if doi_map else 'Disabled'}")
    click.echo("-" * 60)

    try:
        results_df = extract_features_batch(
            input_dir=input,
            output_dir=output,
            db_path=db,
            prior_labels_path=labels,
            n_jobs=threads,
            use_probabilistic=probabilistic,
            doi_exclusion_map=doi_map
        )

        success_count = (results_df['status'] == 'success').sum()
        no_features_count = (results_df['status'] == 'no_features').sum()
        error_count = (results_df['status'] == 'error').sum()

        click.echo("-" * 60)
        click.echo("Feature extraction completed!")
        click.echo(f"  Success:     {success_count}")
        click.echo(f"  No features: {no_features_count}")
        click.echo(f"  Errors:      {error_count}")

        if success_count > 0:
            success_df = results_df[results_df['status'] == 'success']
            click.echo(f"  Total taxon-function pairs: {success_df['feature_count'].sum():,}")

        if error_count > 0:
            click.echo(f"\nErrors (first 5):")
            for _, row in results_df[results_df['status'] == 'error'].head(5).iterrows():
                click.echo(f"  {row['sra_id']}: {row['error']}")

        click.echo(f"\nOutput directory: {output}")

    except Exception as e:
        click.echo(f"Error during feature extraction: {e}", err=True)
        raise click.Abort()


@main.command("merge-labels")
@click.option(
    "--features",
    "-f",
    type=click.Path(exists=True),
    required=True,
    help="Input directory containing feature matrix files (*_feature_matrix.tsv)",
)
@click.option(
    "--labels",
    "-l",
    type=click.Path(exists=True),
    required=True,
    help="Path to prior labels file (key_symbionts.tsv)",
)
@click.option(
    "--output",
    "-o",
    type=click.Path(),
    required=True,
    help="Output path for merged training data (merged_training_data.tsv)",
)
@click.option(
    "--build-doi-map",
    is_flag=True,
    default=False,
    help="Build and save DOI exclusion map for leave-one-DOI-out validation",
)
@click.option(
    "--doi-map-output",
    type=click.Path(),
    default=None,
    help="Output path for DOI exclusion map pickle file (used with --build-doi-map)",
)
def merge_labels(features, labels, output, build_doi_map, doi_map_output):
    """
    Merge feature matrices and assign PU labels.

    Combines all sample feature matrices and assigns Positive (P) or
    Unlabeled (U) labels based on prior annotations.

    Example:
        isympred merge-labels -f features/ -l labels.tsv -o merged_data.tsv

    To build DOI exclusion map for leave-one-DOI-out validation:
        isympred merge-labels -f features/ -l labels.tsv -o merged_data.tsv --build-doi-map --doi-map-output doi_exclusion_map.pkl
    """
    from isympred.ml.merge_and_label import merge_and_label, build_doi_exclusion_map

    click.echo("=" * 60)
    click.echo("Merge and Label")
    click.echo("=" * 60)
    click.echo(f"Features directory: {features}")
    click.echo(f"Labels file:         {labels}")
    click.echo(f"Output file:         {output}")
    if build_doi_map:
        click.echo(f"DOI Map:            Will be generated")
    click.echo("-" * 60)

    try:
        merged_df = merge_and_label(
            features_dir=features,
            prior_labels_path=labels,
            output_path=output
        )

        # Build DOI exclusion map if requested
        if build_doi_map:
            doi_output_path = doi_map_output or output.replace('.tsv', '_doi_map.pkl')
            doi_map = build_doi_exclusion_map(prior_labels_path, doi_output_path)
            click.echo(f"DOI exclusion map saved to: {doi_output_path}")

        total_rows = len(merged_df)
        positive_count = (merged_df['Label'] == 1).sum()
        unlabeled_count = (merged_df['Label'] == 0).sum()

        click.echo("-" * 60)
        click.echo("Merge and label completed!")
        click.echo(f"  Total pairs:    {total_rows:,}")
        click.echo(f"  Positive (P):   {positive_count:,} ({100*positive_count/total_rows:.2f}%)")
        click.echo(f"  Unlabeled (U):  {unlabeled_count:,} ({100*unlabeled_count/total_rows:.2f}%)")
        click.echo(f"\nOutput file: {output}")

    except Exception as e:
        click.echo(f"Error during merge: {e}", err=True)
        raise click.Abort()


# =============================================================================
# PU Learning Commands
# =============================================================================

@main.command("train-pu")
@click.option(
    "--input",
    "-i",
    type=click.Path(exists=True),
    required=True,
    help="Path to merged training data (TSV format with features and labels)",
)
@click.option(
    "--output",
    "-o",
    type=click.Path(),
    default="data/build/ml/models",
    help="Output directory for trained model (default: data/build/ml/models)",
)
@click.option(
    "--n-estimators",
    "-n",
    type=int,
    default=100,
    help="Number of bagging iterations (default: 100)",
)
@click.option(
    "--val-ratio",
    type=float,
    default=0.2,
    help="Validation set ratio (default: 0.2)",
)
@click.option(
    "--seed",
    type=int,
    default=42,
    help="Random seed for reproducibility (default: 42)",
)
@click.option(
    "--verbose",
    "-v",
    is_flag=True,
    default=False,
    help="Enable verbose output",
)
def train_pu(input, output, n_estimators, val_ratio, seed, verbose):
    """
    Train a PU Learning model for symbiont function prediction.

    Uses Positive-Unlabeled (PU) Bagging algorithm to train a classifier
    that can identify true symbionts from unlabeled data.

    Example:
        isympred train-pu -i data/build/ml/combined/merged_training_data.tsv -o models/ -n 100
    """
    import logging
    from isympred.ml.trainer import train_pu_model

    if verbose:
        logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
    else:
        logging.basicConfig(level=logging.WARNING)

    click.echo("=" * 60)
    click.echo("PU Learning Model Training")
    click.echo("=" * 60)
    click.echo(f"Input data: {input}")
    click.echo(f"Output directory: {output}")
    click.echo(f"n_estimators: {n_estimators}")
    click.echo(f"Validation ratio: {val_ratio}")
    click.echo(f"Random seed: {seed}")
    click.echo("-" * 60)

    try:
        results = train_pu_model(
            data_path=input,
            output_dir=output,
            n_estimators=n_estimators,
            val_ratio=val_ratio,
            random_state=seed
        )

        click.echo("-" * 60)
        click.echo("Training completed successfully!")
        click.echo(f"  Recall@0.5: {results['recall_at_0.5']:.4f}")
        click.echo(f"  Recall@0.3: {results['recall_at_0.3']:.4f}")
        click.echo(f"  Class prior (π): {results['class_prior']:.4f}")
        click.echo(f"Model saved to: {output}")

    except Exception as e:
        click.echo(f"Error during training: {e}", err=True)
        raise click.Abort()


@main.command("predict-pu")
@click.option(
    "--input",
    "-i",
    type=click.Path(exists=True),
    required=True,
    help="Input TSV file with feature columns",
)
@click.option(
    "--output",
    "-o",
    type=click.Path(),
    required=True,
    help="Output TSV file for predictions",
)
@click.option(
    "--model-dir",
    "-m",
    type=click.Path(exists=True),
    default="data/build/ml/models",
    help="Directory containing trained model (default: data/build/ml/models)",
)
@click.option(
    "--threshold",
    "-t",
    type=float,
    default=0.5,
    help="Decision threshold for classification (default: 0.5)",
)
@click.option(
    "--no-calibrate",
    is_flag=True,
    default=False,
    help="Disable probability calibration",
)
def predict_pu(input, output, model_dir, threshold, no_calibrate):
    """
    Make predictions using a trained PU Learning model.

    Loads a trained model and makes predictions on new data,
    outputting probabilities and confidence levels.

    Example:
        isympred predict-pu -i new_data.tsv -o predictions.tsv -m models/
    """
    import logging
    from isympred.ml.predictor import PUPredictor

    logging.basicConfig(level=logging.WARNING)

    click.echo("=" * 60)
    click.echo("PU Learning Model Prediction")
    click.echo("=" * 60)
    click.echo(f"Input file: {input}")
    click.echo(f"Output file: {output}")
    click.echo(f"Model directory: {model_dir}")
    click.echo(f"Threshold: {threshold}")
    click.echo(f"Calibration: {'disabled' if no_calibrate else 'enabled'}")
    click.echo("-" * 60)

    try:
        predictor = PUPredictor(model_dir)
        result = predictor.predict_file(
            input_path=input,
            output_path=output,
            calibrate=not no_calibrate,
            threshold=threshold
        )

        # Summary statistics
        n_total = len(result)
        n_positive = (result['PU_Prediction'] == 1).sum()
        n_high_conf = (result['Confidence_Level'] == 'High').sum()

        click.echo("-" * 60)
        click.echo("Prediction completed!")
        click.echo(f"  Total samples: {n_total}")
        click.echo(f"  Predicted positive: {n_positive} ({100*n_positive/n_total:.1f}%)")
        click.echo(f"  High confidence: {n_high_conf} ({100*n_high_conf/n_total:.1f}%)")
        click.echo(f"Results saved to: {output}")

    except FileNotFoundError as e:
        click.echo(f"Error: {e}", err=True)
        click.echo("Please ensure the model has been trained first using 'isympred train-pu'", err=True)
        raise click.Abort()
    except Exception as e:
        click.echo(f"Error during prediction: {e}", err=True)
        raise click.Abort()


if __name__ == "__main__":
    main()
