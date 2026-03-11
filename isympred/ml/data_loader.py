"""
Data Loader for PU Learning

Load training data and split into Positive (P) and Unlabeled (U) sets.
"""

import pandas as pd
import numpy as np
import logging
from pathlib import Path
from typing import Tuple, Dict, List, Optional

logger = logging.getLogger(__name__)

# Feature columns used for training
FEATURE_COLUMNS = [
    'CLR_Abundance',
    'Match_Level_Score',
    'Host_Match_Weight_Max',
    'Evidence_Level_Max',
    'Adjusted_Score_Max',
    'DB_Literature_Count',
    'Shannon_Index',
    'Rank_By_Abundance'
]

# Metadata columns
METADATA_COLUMNS = ['SRA_ID', 'Taxon', 'Function', 'Label', 'Label_Type', 'Matched_Symbiont']


def load_training_data(filepath: str) -> pd.DataFrame:
    """
    Load merged training data from TSV file.

    Parameters
    ----------
    filepath : str
        Path to merged_training_data.tsv

    Returns
    -------
    df : pd.DataFrame
        Loaded data with all columns
    """
    filepath = Path(filepath)
    if not filepath.exists():
        raise FileNotFoundError(f"Training data not found: {filepath}")

    df = pd.read_csv(filepath, sep='\t')
    logger.info(f"Loaded {len(df)} samples from {filepath}")

    # Validate required columns
    missing = set(FEATURE_COLUMNS) - set(df.columns)
    if missing:
        raise ValueError(f"Missing feature columns: {missing}")

    return df


def split_positive_unlabeled(
    df: pd.DataFrame
) -> Tuple[np.ndarray, np.ndarray, pd.DataFrame, pd.DataFrame]:
    """
    Split data into Positive (P) and Unlabeled (U) sets.

    Parameters
    ----------
    df : pd.DataFrame
        Training data with 'Label' column (1=P, 0=U)

    Returns
    -------
    X_positive : np.ndarray
        Feature matrix for positive samples
    X_unlabeled : np.ndarray
        Feature matrix for unlabeled samples
    meta_positive : pd.DataFrame
        Metadata for positive samples
    meta_unlabeled : pd.DataFrame
        Metadata for unlabeled samples
    """
    # Split by label
    mask_p = df['Label'] == 1.0
    mask_u = df['Label'] == 0.0

    df_p = df[mask_p].copy()
    df_u = df[mask_u].copy()

    # Extract features
    X_positive = df_p[FEATURE_COLUMNS].values
    X_unlabeled = df_u[FEATURE_COLUMNS].values

    # Extract metadata
    meta_cols = [c for c in METADATA_COLUMNS if c in df.columns]
    meta_positive = df_p[meta_cols].reset_index(drop=True)
    meta_unlabeled = df_u[meta_cols].reset_index(drop=True)

    logger.info(f"Split: P={len(df_p)}, U={len(df_u)}, Ratio U:P={len(df_u)/max(len(df_p),1):.1f}")

    return X_positive, X_unlabeled, meta_positive, meta_unlabeled


def train_val_split_by_sample(
    df: pd.DataFrame,
    val_ratio: float = 0.2,
    random_state: int = 42
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Split data by SRA_ID to avoid data leakage.

    Parameters
    ----------
    df : pd.DataFrame
        Training data
    val_ratio : float
        Fraction of samples for validation
    random_state : int
        Random seed

    Returns
    -------
    df_train : pd.DataFrame
        Training set
    df_val : pd.DataFrame
        Validation set
    """
    rng = np.random.RandomState(random_state)

    # Get unique SRA IDs
    sra_ids = df['SRA_ID'].unique()
    n_val = int(len(sra_ids) * val_ratio)

    # Shuffle and split
    rng.shuffle(sra_ids)
    val_ids = set(sra_ids[:n_val])
    train_ids = set(sra_ids[n_val:])

    df_train = df[df['SRA_ID'].isin(train_ids)].copy()
    df_val = df[df['SRA_ID'].isin(val_ids)].copy()

    logger.info(f"Train/Val split: {len(train_ids)} / {len(val_ids)} samples")

    return df_train, df_val


def prepare_training_data(
    filepath: str,
    val_ratio: float = 0.2,
    random_state: int = 42
) -> Dict:
    """
    Load and prepare all training data.

    Parameters
    ----------
    filepath : str
        Path to merged_training_data.tsv
    val_ratio : float
        Validation set ratio
    random_state : int
        Random seed

    Returns
    -------
    data : dict
        Dictionary containing:
        - X_train_p, X_train_u: Training features
        - X_val_p, X_val_u: Validation features
        - meta_train_p, meta_train_u: Training metadata
        - meta_val_p, meta_val_u: Validation metadata
        - feature_names: List of feature names
    """
    # Load data
    df = load_training_data(filepath)

    # Split train/val by sample
    df_train, df_val = train_val_split_by_sample(df, val_ratio, random_state)

    # Split P/U for training set
    X_train_p, X_train_u, meta_train_p, meta_train_u = split_positive_unlabeled(df_train)

    # Split P/U for validation set
    X_val_p, X_val_u, meta_val_p, meta_val_u = split_positive_unlabeled(df_val)

    return {
        'X_train_p': X_train_p,
        'X_train_u': X_train_u,
        'X_val_p': X_val_p,
        'X_val_u': X_val_u,
        'meta_train_p': meta_train_p,
        'meta_train_u': meta_train_u,
        'meta_val_p': meta_val_p,
        'meta_val_u': meta_val_u,
        'feature_names': FEATURE_COLUMNS.copy()
    }


def get_feature_names() -> List[str]:
    """Return list of feature column names."""
    return FEATURE_COLUMNS.copy()
