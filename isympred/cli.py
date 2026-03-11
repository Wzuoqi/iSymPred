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
    default="data",
    help="Output directory for built database (default: data/)",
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
    default="data/taxonomy_db",
    help="Path to taxonomy database (default: data/taxonomy_db)",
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
    default="data/gene_db",
    help="Path to gene database (default: data/gene_db)",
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
    default="data/ml_training/models",
    help="Output directory for trained model (default: data/ml_training/models)",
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
        isympred train-pu -i data/ml_training/processed/merged_training_data.tsv -o models/ -n 100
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
    default="data/ml_training/models",
    help="Directory containing trained model (default: data/ml_training/models)",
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
