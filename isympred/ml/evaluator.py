"""
PU Learning Evaluation Metrics

Specialized evaluation metrics for Positive-Unlabeled learning.

Note: Traditional metrics (Accuracy, F1) are NOT suitable for PU learning
because we don't have true negatives - only confirmed positives and unlabeled.
"""

import numpy as np
import logging
from typing import Dict, List, Tuple, Optional
from pathlib import Path

logger = logging.getLogger(__name__)


def recall_at_positive(
    y_prob: np.ndarray,
    positive_mask: np.ndarray,
    threshold: float = 0.5
) -> float:
    """
    Compute recall on known positive samples.

    This is the primary metric for PU learning - what fraction of
    confirmed positives are correctly identified.

    Parameters
    ----------
    y_prob : np.ndarray
        Predicted probabilities
    positive_mask : np.ndarray
        Boolean mask indicating known positives
    threshold : float
        Decision threshold

    Returns
    -------
    recall : float
        Recall on positive samples
    """
    positive_probs = y_prob[positive_mask]
    if len(positive_probs) == 0:
        return 0.0
    return float(np.mean(positive_probs >= threshold))


def precision_at_k(
    y_prob: np.ndarray,
    positive_mask: np.ndarray,
    k: int = 100
) -> float:
    """
    Compute precision in top-k predictions.

    Parameters
    ----------
    y_prob : np.ndarray
        Predicted probabilities
    positive_mask : np.ndarray
        Boolean mask indicating known positives
    k : int
        Number of top predictions to consider

    Returns
    -------
    precision : float
        Fraction of top-k that are known positives
    """
    k = min(k, len(y_prob))
    top_k_indices = np.argsort(y_prob)[-k:]
    return float(np.mean(positive_mask[top_k_indices]))


def average_precision_at_positive(
    y_prob: np.ndarray,
    positive_mask: np.ndarray
) -> float:
    """
    Compute average precision focusing on positive samples.

    Parameters
    ----------
    y_prob : np.ndarray
        Predicted probabilities
    positive_mask : np.ndarray
        Boolean mask indicating known positives

    Returns
    -------
    ap : float
        Average precision
    """
    # Sort by probability descending
    sorted_indices = np.argsort(y_prob)[::-1]
    sorted_mask = positive_mask[sorted_indices]

    # Compute precision at each positive
    n_positives = np.sum(positive_mask)
    if n_positives == 0:
        return 0.0

    precisions = []
    tp = 0
    for i, is_positive in enumerate(sorted_mask):
        if is_positive:
            tp += 1
            precisions.append(tp / (i + 1))

    return float(np.mean(precisions)) if precisions else 0.0


def ranking_score(
    y_prob: np.ndarray,
    positive_mask: np.ndarray
) -> float:
    """
    Compute how well positives rank above unlabeled samples.

    Returns the fraction of (positive, unlabeled) pairs where
    the positive has higher probability.

    Parameters
    ----------
    y_prob : np.ndarray
        Predicted probabilities
    positive_mask : np.ndarray
        Boolean mask indicating known positives

    Returns
    -------
    score : float
        Ranking score (0 to 1, higher is better)
    """
    pos_probs = y_prob[positive_mask]
    neg_probs = y_prob[~positive_mask]

    if len(pos_probs) == 0 or len(neg_probs) == 0:
        return 0.5

    # Count pairs where positive > unlabeled
    n_correct = 0
    n_total = len(pos_probs) * len(neg_probs)

    for p in pos_probs:
        n_correct += np.sum(neg_probs < p)
        n_correct += 0.5 * np.sum(neg_probs == p)  # Ties count as 0.5

    return float(n_correct / n_total)


def compute_pu_metrics(
    y_prob: np.ndarray,
    positive_mask: np.ndarray,
    thresholds: List[float] = [0.3, 0.5, 0.7]
) -> Dict[str, float]:
    """
    Compute all PU learning metrics.

    Parameters
    ----------
    y_prob : np.ndarray
        Predicted probabilities
    positive_mask : np.ndarray
        Boolean mask indicating known positives
    thresholds : list of float
        Thresholds for recall computation

    Returns
    -------
    metrics : dict
        Dictionary of all metrics
    """
    metrics = {}

    # Recall at different thresholds
    for t in thresholds:
        metrics[f'recall@{t}'] = recall_at_positive(y_prob, positive_mask, t)

    # Precision at k
    for k in [50, 100, 200]:
        if k <= len(y_prob):
            metrics[f'precision@{k}'] = precision_at_k(y_prob, positive_mask, k)

    # Other metrics
    metrics['average_precision'] = average_precision_at_positive(y_prob, positive_mask)
    metrics['ranking_score'] = ranking_score(y_prob, positive_mask)

    # Summary statistics
    metrics['mean_prob_positive'] = float(np.mean(y_prob[positive_mask]))
    metrics['mean_prob_unlabeled'] = float(np.mean(y_prob[~positive_mask]))
    metrics['n_positive'] = int(np.sum(positive_mask))
    metrics['n_unlabeled'] = int(np.sum(~positive_mask))

    return metrics


def generate_evaluation_report(
    y_prob: np.ndarray,
    positive_mask: np.ndarray,
    output_path: Optional[str] = None
) -> str:
    """
    Generate evaluation report.

    Parameters
    ----------
    y_prob : np.ndarray
        Predicted probabilities
    positive_mask : np.ndarray
        Boolean mask indicating known positives
    output_path : str, optional
        Path to save report

    Returns
    -------
    report : str
        Text report
    """
    metrics = compute_pu_metrics(y_prob, positive_mask)

    lines = [
        "=" * 50,
        "PU LEARNING EVALUATION REPORT",
        "=" * 50,
        "",
        "Data:",
        f"  Positive (P): {metrics['n_positive']}",
        f"  Unlabeled (U): {metrics['n_unlabeled']}",
        "",
        "Recall (on known positives):",
        f"  Recall@0.3: {metrics.get('recall@0.3', 'N/A'):.4f}",
        f"  Recall@0.5: {metrics.get('recall@0.5', 'N/A'):.4f}",
        f"  Recall@0.7: {metrics.get('recall@0.7', 'N/A'):.4f}",
        "",
        "Ranking:",
        f"  Average Precision: {metrics['average_precision']:.4f}",
        f"  Ranking Score: {metrics['ranking_score']:.4f}",
        "",
        "Probability Distribution:",
        f"  Mean P(positive|P): {metrics['mean_prob_positive']:.4f}",
        f"  Mean P(positive|U): {metrics['mean_prob_unlabeled']:.4f}",
        "",
        "=" * 50
    ]

    report = "\n".join(lines)

    if output_path:
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, 'w') as f:
            f.write(report)
        logger.info(f"Evaluation report saved to {output_path}")

    return report
