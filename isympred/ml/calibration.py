"""
Probability Calibration for PU Learning

Calibrate predicted probabilities to ensure reliability and interpretability.

Why Calibration Matters for PU Learning:
    - PU Bagging's raw probabilities may be biased (U contains hidden positives)
    - Calibration ensures that predicted probabilities reflect true confidence
    - Essential for reliable decision-making and threshold selection

Methods:
    - Isotonic Regression (recommended): Non-parametric, flexible
    - Platt Scaling (sigmoid): Parametric, assumes sigmoid relationship

References:
    - Niculescu-Mizil, A., & Caruana, R. (2005). Predicting good probabilities
      with supervised learning. ICML.
    - Platt, J. (1999). Probabilistic outputs for support vector machines.
"""

import numpy as np
import logging
from typing import Optional, Tuple, Dict, Any
from pathlib import Path

from sklearn.calibration import CalibratedClassifierCV, calibration_curve
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.base import BaseEstimator

logger = logging.getLogger(__name__)


class ProbabilityCalibrator:
    """
    Probability calibrator for PU Learning models.

    This class wraps sklearn's calibration methods and provides additional
    functionality specific to PU Learning scenarios.

    Parameters
    ----------
    method : str, default='isotonic'
        Calibration method. Options:
        - 'isotonic': Isotonic regression (non-parametric, recommended)
        - 'sigmoid': Platt scaling (parametric)

    cv : int, default=5
        Number of cross-validation folds for calibration.
        Only used when calibrating with CalibratedClassifierCV.

    Attributes
    ----------
    calibrator_ : IsotonicRegression or LogisticRegression
        Fitted calibration model.

    method : str
        Calibration method used.

    is_fitted_ : bool
        Whether the calibrator has been fitted.
    """

    def __init__(self, method: str = 'isotonic', cv: int = 5):
        if method not in ['isotonic', 'sigmoid']:
            raise ValueError(f"method must be 'isotonic' or 'sigmoid', got {method}")

        self.method = method
        self.cv = cv
        self.is_fitted_ = False

    def fit(
        self,
        y_true: np.ndarray,
        y_prob: np.ndarray
    ) -> 'ProbabilityCalibrator':
        """
        Fit the calibrator on validation data.

        Parameters
        ----------
        y_true : array-like of shape (n_samples,)
            True binary labels (0 or 1).

        y_prob : array-like of shape (n_samples,)
            Uncalibrated predicted probabilities.

        Returns
        -------
        self : ProbabilityCalibrator
            Fitted calibrator.
        """
        y_true = np.asarray(y_true)
        y_prob = np.asarray(y_prob)

        if len(y_true) != len(y_prob):
            raise ValueError("y_true and y_prob must have the same length")

        if self.method == 'isotonic':
            self.calibrator_ = IsotonicRegression(
                y_min=0.0,
                y_max=1.0,
                out_of_bounds='clip'
            )
            self.calibrator_.fit(y_prob, y_true)

        elif self.method == 'sigmoid':
            # Platt scaling: fit logistic regression on log-odds
            self.calibrator_ = LogisticRegression(solver='lbfgs')
            # Reshape for sklearn
            X_calib = y_prob.reshape(-1, 1)
            self.calibrator_.fit(X_calib, y_true)

        self.is_fitted_ = True
        logger.info(f"Calibrator fitted using {self.method} method")

        return self

    def calibrate(self, y_prob: np.ndarray) -> np.ndarray:
        """
        Calibrate predicted probabilities.

        Parameters
        ----------
        y_prob : array-like of shape (n_samples,)
            Uncalibrated predicted probabilities.

        Returns
        -------
        y_calibrated : ndarray of shape (n_samples,)
            Calibrated probabilities.
        """
        if not self.is_fitted_:
            raise RuntimeError("Calibrator must be fitted before calibrating")

        y_prob = np.asarray(y_prob)

        if self.method == 'isotonic':
            y_calibrated = self.calibrator_.predict(y_prob)

        elif self.method == 'sigmoid':
            X_calib = y_prob.reshape(-1, 1)
            y_calibrated = self.calibrator_.predict_proba(X_calib)[:, 1]

        # Ensure valid probability range
        y_calibrated = np.clip(y_calibrated, 0.0, 1.0)

        return y_calibrated

    def fit_calibrate(
        self,
        y_true: np.ndarray,
        y_prob: np.ndarray
    ) -> np.ndarray:
        """
        Fit calibrator and return calibrated probabilities.

        Parameters
        ----------
        y_true : array-like of shape (n_samples,)
            True binary labels.

        y_prob : array-like of shape (n_samples,)
            Uncalibrated predicted probabilities.

        Returns
        -------
        y_calibrated : ndarray of shape (n_samples,)
            Calibrated probabilities.
        """
        self.fit(y_true, y_prob)
        return self.calibrate(y_prob)


def calibrate_pu_model(
    model: BaseEstimator,
    X_val: np.ndarray,
    y_val: np.ndarray,
    method: str = 'isotonic'
) -> Tuple[BaseEstimator, ProbabilityCalibrator]:
    """
    Calibrate a PU Learning model's probabilities.

    Parameters
    ----------
    model : BaseEstimator
        Trained model with predict_proba method.

    X_val : array-like of shape (n_samples, n_features)
        Validation feature matrix.

    y_val : array-like of shape (n_samples,)
        Validation labels (for PU: 1=positive, 0=unlabeled).

    method : str, default='isotonic'
        Calibration method ('isotonic' or 'sigmoid').

    Returns
    -------
    model : BaseEstimator
        Original model (unchanged).

    calibrator : ProbabilityCalibrator
        Fitted calibrator to apply to model predictions.
    """
    # Get uncalibrated predictions
    y_prob = model.predict_proba(X_val)[:, 1]

    # Fit calibrator
    calibrator = ProbabilityCalibrator(method=method)
    calibrator.fit(y_val, y_prob)

    return model, calibrator


def compute_calibration_metrics(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    n_bins: int = 10
) -> Dict[str, float]:
    """
    Compute calibration metrics.

    Parameters
    ----------
    y_true : array-like of shape (n_samples,)
        True binary labels.

    y_prob : array-like of shape (n_samples,)
        Predicted probabilities.

    n_bins : int, default=10
        Number of bins for calibration curve.

    Returns
    -------
    metrics : dict
        Dictionary containing:
        - 'brier_score': Brier score (lower is better)
        - 'ece': Expected Calibration Error
        - 'mce': Maximum Calibration Error
        - 'reliability_diagram_data': Data for plotting
    """
    y_true = np.asarray(y_true)
    y_prob = np.asarray(y_prob)

    # Brier Score
    brier_score = np.mean((y_prob - y_true) ** 2)

    # Calibration curve
    prob_true, prob_pred = calibration_curve(
        y_true, y_prob, n_bins=n_bins, strategy='uniform'
    )

    # Expected Calibration Error (ECE)
    # Weighted average of |accuracy - confidence| per bin
    bin_edges = np.linspace(0, 1, n_bins + 1)
    ece = 0.0
    mce = 0.0
    bin_counts = []

    for i in range(n_bins):
        bin_mask = (y_prob >= bin_edges[i]) & (y_prob < bin_edges[i + 1])
        bin_count = np.sum(bin_mask)
        bin_counts.append(bin_count)

        if bin_count > 0:
            bin_accuracy = np.mean(y_true[bin_mask])
            bin_confidence = np.mean(y_prob[bin_mask])
            bin_error = np.abs(bin_accuracy - bin_confidence)

            ece += (bin_count / len(y_true)) * bin_error
            mce = max(mce, bin_error)

    return {
        'brier_score': float(brier_score),
        'ece': float(ece),
        'mce': float(mce),
        'prob_true': prob_true,
        'prob_pred': prob_pred,
        'bin_counts': bin_counts
    }


def plot_calibration_curve(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    y_prob_calibrated: Optional[np.ndarray] = None,
    n_bins: int = 10,
    output_path: Optional[str] = None,
    title: str = "Calibration Curve"
) -> Optional[Any]:
    """
    Plot calibration curve (reliability diagram).

    Parameters
    ----------
    y_true : array-like of shape (n_samples,)
        True binary labels.

    y_prob : array-like of shape (n_samples,)
        Uncalibrated predicted probabilities.

    y_prob_calibrated : array-like of shape (n_samples,), optional
        Calibrated predicted probabilities.

    n_bins : int, default=10
        Number of bins for calibration curve.

    output_path : str, optional
        Path to save the plot. If None, returns the figure.

    title : str, default="Calibration Curve"
        Plot title.

    Returns
    -------
    fig : matplotlib.figure.Figure or None
        Figure object if output_path is None, otherwise None.
    """
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        logger.warning("matplotlib not installed, skipping plot")
        return None

    fig, axes = plt.subplots(1, 2, figsize=(12, 5))

    # Left plot: Calibration curve
    ax1 = axes[0]

    # Perfect calibration line
    ax1.plot([0, 1], [0, 1], 'k--', label='Perfectly calibrated')

    # Uncalibrated
    prob_true, prob_pred = calibration_curve(y_true, y_prob, n_bins=n_bins)
    ax1.plot(prob_pred, prob_true, 's-', label='Uncalibrated', color='tab:blue')

    # Calibrated (if provided)
    if y_prob_calibrated is not None:
        prob_true_cal, prob_pred_cal = calibration_curve(
            y_true, y_prob_calibrated, n_bins=n_bins
        )
        ax1.plot(
            prob_pred_cal, prob_true_cal, 'o-',
            label='Calibrated', color='tab:orange'
        )

    ax1.set_xlabel('Mean Predicted Probability')
    ax1.set_ylabel('Fraction of Positives')
    ax1.set_title(title)
    ax1.legend(loc='lower right')
    ax1.grid(True, alpha=0.3)

    # Right plot: Histogram of predictions
    ax2 = axes[1]

    ax2.hist(
        y_prob, bins=n_bins, range=(0, 1),
        alpha=0.7, label='Uncalibrated', color='tab:blue'
    )

    if y_prob_calibrated is not None:
        ax2.hist(
            y_prob_calibrated, bins=n_bins, range=(0, 1),
            alpha=0.7, label='Calibrated', color='tab:orange'
        )

    ax2.set_xlabel('Predicted Probability')
    ax2.set_ylabel('Count')
    ax2.set_title('Prediction Distribution')
    ax2.legend()
    ax2.grid(True, alpha=0.3)

    plt.tight_layout()

    if output_path:
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        plt.savefig(output_path, dpi=150, bbox_inches='tight')
        plt.close()
        logger.info(f"Calibration curve saved to {output_path}")
        return None
    else:
        return fig


def generate_calibration_report(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    y_prob_calibrated: Optional[np.ndarray] = None,
    output_dir: Optional[str] = None
) -> str:
    """
    Generate a calibration report.

    Parameters
    ----------
    y_true : array-like of shape (n_samples,)
        True binary labels.

    y_prob : array-like of shape (n_samples,)
        Uncalibrated predicted probabilities.

    y_prob_calibrated : array-like of shape (n_samples,), optional
        Calibrated predicted probabilities.

    output_dir : str, optional
        Directory to save report and plots.

    Returns
    -------
    report : str
        Text report of calibration metrics.
    """
    # Compute metrics for uncalibrated
    metrics_uncal = compute_calibration_metrics(y_true, y_prob)

    report_lines = [
        "=" * 60,
        "PROBABILITY CALIBRATION REPORT",
        "=" * 60,
        "",
        "Uncalibrated Model:",
        f"  - Brier Score: {metrics_uncal['brier_score']:.4f}",
        f"  - Expected Calibration Error (ECE): {metrics_uncal['ece']:.4f}",
        f"  - Maximum Calibration Error (MCE): {metrics_uncal['mce']:.4f}",
    ]

    if y_prob_calibrated is not None:
        metrics_cal = compute_calibration_metrics(y_true, y_prob_calibrated)

        report_lines.extend([
            "",
            "Calibrated Model:",
            f"  - Brier Score: {metrics_cal['brier_score']:.4f}",
            f"  - Expected Calibration Error (ECE): {metrics_cal['ece']:.4f}",
            f"  - Maximum Calibration Error (MCE): {metrics_cal['mce']:.4f}",
            "",
            "Improvement:",
            f"  - Brier Score: {metrics_uncal['brier_score'] - metrics_cal['brier_score']:+.4f}",
            f"  - ECE: {metrics_uncal['ece'] - metrics_cal['ece']:+.4f}",
        ])

    report_lines.extend([
        "",
        "=" * 60,
        "Interpretation:",
        "  - Brier Score: Mean squared error of predictions (lower is better)",
        "  - ECE: Average gap between predicted probability and actual frequency",
        "  - MCE: Worst-case calibration error across all bins",
        "=" * 60,
    ])

    report = "\n".join(report_lines)

    # Save report and plot if output_dir provided
    if output_dir:
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        # Save text report
        report_path = output_dir / "calibration_report.txt"
        with open(report_path, 'w') as f:
            f.write(report)
        logger.info(f"Calibration report saved to {report_path}")

        # Save plot
        plot_path = output_dir / "calibration_curve.png"
        plot_calibration_curve(
            y_true, y_prob, y_prob_calibrated,
            output_path=str(plot_path)
        )

    return report
