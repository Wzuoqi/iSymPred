"""
PU Learning Model Visualization

Generate plots for model analysis: feature importance, calibration curves,
probability distributions, etc.
"""

import json
import logging
from pathlib import Path
from typing import List, Tuple, Optional, Dict, Any

import numpy as np

logger = logging.getLogger(__name__)

# Check matplotlib availability
try:
    import matplotlib.pyplot as plt
    import matplotlib.patches as mpatches
    HAS_MATPLOTLIB = True
except ImportError:
    HAS_MATPLOTLIB = False
    logger.warning("matplotlib not installed, visualization functions will be limited")


def check_matplotlib():
    """Check if matplotlib is available."""
    if not HAS_MATPLOTLIB:
        raise ImportError(
            "matplotlib is required for visualization. "
            "Install it with: pip install matplotlib"
        )


def plot_feature_importance(
    feature_importance: List[Tuple[str, float, float]],
    output_path: str,
    title: str = "Feature Importance (PU Bagging)",
    figsize: Tuple[int, int] = (10, 6),
    color: str = "#2E86AB"
) -> None:
    """
    Plot feature importance with error bars.

    Parameters
    ----------
    feature_importance : list of (name, importance, std)
        Feature importance ranking from model
    output_path : str
        Path to save the plot
    title : str
        Plot title
    figsize : tuple
        Figure size
    color : str
        Bar color
    """
    check_matplotlib()

    names = [x[0] for x in feature_importance]
    importances = [x[1] for x in feature_importance]
    stds = [x[2] for x in feature_importance]

    # Sort by importance (descending)
    sorted_idx = np.argsort(importances)[::-1]
    names = [names[i] for i in sorted_idx]
    importances = [importances[i] for i in sorted_idx]
    stds = [stds[i] for i in sorted_idx]

    fig, ax = plt.subplots(figsize=figsize)

    y_pos = np.arange(len(names))
    ax.barh(y_pos, importances, xerr=stds, align='center', color=color, alpha=0.8,
            error_kw={'ecolor': '#333333', 'capsize': 3})
    ax.set_yticks(y_pos)
    ax.set_yticklabels(names)
    ax.invert_yaxis()  # Top to bottom
    ax.set_xlabel('Importance')
    ax.set_title(title)

    # Add value labels
    for i, (imp, std) in enumerate(zip(importances, stds)):
        ax.text(imp + std + 0.01, i, f'{imp:.3f}', va='center', fontsize=9)

    plt.tight_layout()
    plt.savefig(output_path, dpi=150, bbox_inches='tight')
    plt.close()

    logger.info(f"Feature importance plot saved to {output_path}")


def plot_calibration_curve(
    y_true: np.ndarray,
    y_prob_uncalibrated: np.ndarray,
    y_prob_calibrated: np.ndarray,
    output_path: str,
    n_bins: int = 10,
    title: str = "Probability Calibration Curve",
    figsize: Tuple[int, int] = (8, 8)
) -> None:
    """
    Plot calibration curve comparing uncalibrated and calibrated probabilities.

    Parameters
    ----------
    y_true : np.ndarray
        True labels (0 or 1)
    y_prob_uncalibrated : np.ndarray
        Uncalibrated predicted probabilities
    y_prob_calibrated : np.ndarray
        Calibrated predicted probabilities
    output_path : str
        Path to save the plot
    n_bins : int
        Number of bins for calibration curve
    title : str
        Plot title
    figsize : tuple
        Figure size
    """
    check_matplotlib()

    def compute_calibration_curve(y_true, y_prob, n_bins):
        """Compute calibration curve data."""
        bin_edges = np.linspace(0, 1, n_bins + 1)
        bin_centers = (bin_edges[:-1] + bin_edges[1:]) / 2

        mean_predicted = []
        fraction_positive = []

        for i in range(n_bins):
            mask = (y_prob >= bin_edges[i]) & (y_prob < bin_edges[i + 1])
            if mask.sum() > 0:
                mean_predicted.append(y_prob[mask].mean())
                fraction_positive.append(y_true[mask].mean())
            else:
                mean_predicted.append(bin_centers[i])
                fraction_positive.append(np.nan)

        return np.array(mean_predicted), np.array(fraction_positive)

    fig, ax = plt.subplots(figsize=figsize)

    # Perfect calibration line
    ax.plot([0, 1], [0, 1], 'k--', label='Perfect calibration', linewidth=2)

    # Uncalibrated curve
    mean_pred_uncal, frac_pos_uncal = compute_calibration_curve(
        y_true, y_prob_uncalibrated, n_bins
    )
    ax.plot(mean_pred_uncal, frac_pos_uncal, 's-', color='#E74C3C',
            label='Uncalibrated', markersize=8, linewidth=2)

    # Calibrated curve
    mean_pred_cal, frac_pos_cal = compute_calibration_curve(
        y_true, y_prob_calibrated, n_bins
    )
    ax.plot(mean_pred_cal, frac_pos_cal, 'o-', color='#27AE60',
            label='Calibrated (Isotonic)', markersize=8, linewidth=2)

    ax.set_xlabel('Mean Predicted Probability', fontsize=12)
    ax.set_ylabel('Fraction of Positives', fontsize=12)
    ax.set_title(title, fontsize=14)
    ax.legend(loc='lower right', fontsize=10)
    ax.set_xlim([0, 1])
    ax.set_ylim([0, 1])
    ax.grid(True, alpha=0.3)

    plt.tight_layout()
    plt.savefig(output_path, dpi=150, bbox_inches='tight')
    plt.close()

    logger.info(f"Calibration curve saved to {output_path}")


def plot_probability_distribution(
    y_prob: np.ndarray,
    y_true: Optional[np.ndarray] = None,
    output_path: str = None,
    title: str = "Predicted Probability Distribution",
    figsize: Tuple[int, int] = (10, 6),
    n_bins: int = 50
) -> None:
    """
    Plot distribution of predicted probabilities.

    Parameters
    ----------
    y_prob : np.ndarray
        Predicted probabilities
    y_true : np.ndarray, optional
        True labels for coloring
    output_path : str
        Path to save the plot
    title : str
        Plot title
    figsize : tuple
        Figure size
    n_bins : int
        Number of histogram bins
    """
    check_matplotlib()

    fig, ax = plt.subplots(figsize=figsize)

    if y_true is not None:
        # Separate by true label
        prob_positive = y_prob[y_true == 1]
        prob_unlabeled = y_prob[y_true == 0]

        ax.hist(prob_unlabeled, bins=n_bins, alpha=0.6, color='#3498DB',
                label=f'Unlabeled (n={len(prob_unlabeled)})', density=True)
        ax.hist(prob_positive, bins=n_bins, alpha=0.6, color='#E74C3C',
                label=f'Positive (n={len(prob_positive)})', density=True)
        ax.legend(fontsize=10)
    else:
        ax.hist(y_prob, bins=n_bins, alpha=0.7, color='#2E86AB', density=True)

    ax.set_xlabel('Predicted Probability', fontsize=12)
    ax.set_ylabel('Density', fontsize=12)
    ax.set_title(title, fontsize=14)
    ax.set_xlim([0, 1])
    ax.grid(True, alpha=0.3)

    # Add threshold lines
    ax.axvline(x=0.3, color='orange', linestyle='--', alpha=0.7, label='Threshold 0.3')
    ax.axvline(x=0.5, color='red', linestyle='--', alpha=0.7, label='Threshold 0.5')
    ax.axvline(x=0.7, color='darkred', linestyle='--', alpha=0.7, label='Threshold 0.7')

    plt.tight_layout()
    if output_path:
        plt.savefig(output_path, dpi=150, bbox_inches='tight')
        plt.close()
        logger.info(f"Probability distribution plot saved to {output_path}")
    else:
        plt.show()


def plot_training_summary(
    metadata_path: str,
    output_dir: str,
    figsize: Tuple[int, int] = (14, 10)
) -> None:
    """
    Generate a comprehensive training summary figure.

    Parameters
    ----------
    metadata_path : str
        Path to model_metadata.json
    output_dir : str
        Directory to save plots
    figsize : tuple
        Figure size
    """
    check_matplotlib()

    with open(metadata_path) as f:
        metadata = json.load(f)

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    # Create summary figure
    fig = plt.figure(figsize=figsize)

    # 1. Feature Importance (left side)
    ax1 = fig.add_subplot(2, 2, 1)
    feature_imp = metadata['feature_importance']
    names = [x[0] for x in feature_imp]
    importances = [x[1] for x in feature_imp]
    stds = [x[2] for x in feature_imp]

    y_pos = np.arange(len(names))
    ax1.barh(y_pos, importances, xerr=stds, align='center', color='#2E86AB', alpha=0.8,
             error_kw={'ecolor': '#333333', 'capsize': 3})
    ax1.set_yticks(y_pos)
    ax1.set_yticklabels(names, fontsize=9)
    ax1.invert_yaxis()
    ax1.set_xlabel('Importance')
    ax1.set_title('Feature Importance', fontsize=12, fontweight='bold')

    # 2. Model Performance Metrics (right top)
    ax2 = fig.add_subplot(2, 2, 2)
    metrics = {
        'Recall@0.5': metadata.get('recall_at_0.5', 0),
        'Recall@0.3': metadata.get('recall_at_0.3', 0),
        'Class Prior (π)': metadata.get('class_prior', 0)
    }

    bars = ax2.bar(metrics.keys(), metrics.values(), color=['#27AE60', '#2ECC71', '#F39C12'])
    ax2.set_ylim([0, 1.1])
    ax2.set_ylabel('Value')
    ax2.set_title('Model Performance', fontsize=12, fontweight='bold')

    # Add value labels on bars
    for bar, val in zip(bars, metrics.values()):
        ax2.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.02,
                f'{val:.4f}', ha='center', va='bottom', fontsize=10)

    # 3. Data Summary (left bottom)
    ax3 = fig.add_subplot(2, 2, 3)
    ax3.axis('off')

    data_info = [
        f"Training Data: {metadata.get('data_path', 'N/A')}",
        f"",
        f"Training Set:",
        f"  - Positive (P): {metadata.get('n_train_p', 'N/A')}",
        f"  - Unlabeled (U): {metadata.get('n_train_u', 'N/A')}",
        f"",
        f"Validation Set:",
        f"  - Positive (P): {metadata.get('n_val_p', 'N/A')}",
        f"  - Unlabeled (U): {metadata.get('n_val_u', 'N/A')}",
        f"",
        f"Model Configuration:",
        f"  - n_estimators: {metadata.get('n_estimators', 'N/A')}",
        f"  - sampling_ratio: {metadata.get('sampling_ratio', 'N/A')}",
        f"",
        f"Timestamp: {metadata.get('timestamp', 'N/A')}"
    ]

    ax3.text(0.1, 0.95, '\n'.join(data_info), transform=ax3.transAxes,
             fontsize=10, verticalalignment='top', fontfamily='monospace',
             bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.5))
    ax3.set_title('Data Summary', fontsize=12, fontweight='bold')

    # 4. Feature Names (right bottom)
    ax4 = fig.add_subplot(2, 2, 4)
    ax4.axis('off')

    feature_names = metadata.get('feature_names', [])
    feature_text = "Features Used:\n\n" + "\n".join([f"  {i+1}. {name}" for i, name in enumerate(feature_names)])

    ax4.text(0.1, 0.95, feature_text, transform=ax4.transAxes,
             fontsize=10, verticalalignment='top', fontfamily='monospace',
             bbox=dict(boxstyle='round', facecolor='lightblue', alpha=0.5))
    ax4.set_title('Feature List', fontsize=12, fontweight='bold')

    plt.suptitle('PU Learning Model Training Summary', fontsize=14, fontweight='bold', y=1.02)
    plt.tight_layout()

    output_path = output_dir / "training_summary.png"
    plt.savefig(output_path, dpi=150, bbox_inches='tight')
    plt.close()

    logger.info(f"Training summary plot saved to {output_path}")


def generate_all_plots(
    model_dir: str,
    output_dir: Optional[str] = None
) -> Dict[str, str]:
    """
    Generate all visualization plots for a trained model.

    Parameters
    ----------
    model_dir : str
        Directory containing trained model and metadata
    output_dir : str, optional
        Directory to save plots (default: model_dir/plots)

    Returns
    -------
    plot_paths : dict
        Dictionary mapping plot names to file paths
    """
    check_matplotlib()

    model_dir = Path(model_dir)
    output_dir = Path(output_dir) if output_dir else model_dir / "plots"
    output_dir.mkdir(parents=True, exist_ok=True)

    plot_paths = {}

    # Load metadata
    metadata_path = model_dir / "model_metadata.json"
    if not metadata_path.exists():
        raise FileNotFoundError(f"Metadata not found: {metadata_path}")

    with open(metadata_path) as f:
        metadata = json.load(f)

    # 1. Feature importance plot
    feature_imp_path = output_dir / "feature_importance.png"
    plot_feature_importance(
        metadata['feature_importance'],
        str(feature_imp_path)
    )
    plot_paths['feature_importance'] = str(feature_imp_path)

    # 2. Training summary
    summary_path = output_dir / "training_summary.png"
    plot_training_summary(str(metadata_path), str(output_dir))
    plot_paths['training_summary'] = str(summary_path)

    logger.info(f"All plots generated in {output_dir}")
    return plot_paths


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Generate PU model visualizations")
    parser.add_argument("-m", "--model-dir", required=True, help="Model directory")
    parser.add_argument("-o", "--output-dir", help="Output directory for plots")

    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO)
    generate_all_plots(args.model_dir, args.output_dir)
