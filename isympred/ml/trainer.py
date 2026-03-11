"""
PU Learning Model Trainer

Complete training pipeline: load data -> train -> calibrate -> save.
"""

import json
import logging
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict, Any

import numpy as np
import joblib

from .pu_learning import PUBaggingClassifier
from .calibration import ProbabilityCalibrator, generate_calibration_report
from .data_loader import prepare_training_data, get_feature_names

logger = logging.getLogger(__name__)


class PUTrainer:
    """
    PU Learning model trainer.

    Handles the complete training pipeline including:
    - Data loading and splitting
    - Model training
    - Probability calibration
    - Model saving and report generation
    """

    def __init__(
        self,
        n_estimators: int = 100,
        sampling_ratio: float = 1.0,
        calibration_method: str = 'isotonic',
        random_state: int = 42,
        verbose: int = 1
    ):
        self.n_estimators = n_estimators
        self.sampling_ratio = sampling_ratio
        self.calibration_method = calibration_method
        self.random_state = random_state
        self.verbose = verbose

        self.model = None
        self.calibrator = None
        self.training_info = {}

    def train(
        self,
        data_path: str,
        output_dir: str,
        val_ratio: float = 0.2
    ) -> Dict[str, Any]:
        """
        Run complete training pipeline.

        Parameters
        ----------
        data_path : str
            Path to merged_training_data.tsv
        output_dir : str
            Directory to save model and reports
        val_ratio : float
            Validation set ratio

        Returns
        -------
        results : dict
            Training results and metrics
        """
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        # Step 1: Load data
        logger.info("Loading training data...")
        data = prepare_training_data(data_path, val_ratio, self.random_state)

        self.training_info = {
            'data_path': str(data_path),
            'n_train_p': len(data['X_train_p']),
            'n_train_u': len(data['X_train_u']),
            'n_val_p': len(data['X_val_p']),
            'n_val_u': len(data['X_val_u']),
            'feature_names': data['feature_names'],
            'timestamp': datetime.now().isoformat()
        }

        # Step 2: Train PU Bagging model
        logger.info("Training PU Bagging model...")
        self.model = PUBaggingClassifier(
            n_estimators=self.n_estimators,
            sampling_ratio=self.sampling_ratio,
            random_state=self.random_state,
            verbose=self.verbose
        )
        self.model.fit(data['X_train_p'], data['X_train_u'])

        # Step 3: Evaluate on validation set
        logger.info("Evaluating on validation set...")
        X_val_all = np.vstack([data['X_val_p'], data['X_val_u']])
        y_val_all = np.concatenate([
            np.ones(len(data['X_val_p'])),
            np.zeros(len(data['X_val_u']))
        ])
        y_prob = self.model.predict_proba(X_val_all)[:, 1]

        # Step 4: Calibrate probabilities
        logger.info("Calibrating probabilities...")
        self.calibrator = ProbabilityCalibrator(method=self.calibration_method)
        y_prob_calibrated = self.calibrator.fit_calibrate(y_val_all, y_prob)

        # Step 5: Compute metrics
        results = self._compute_metrics(data, y_val_all, y_prob, y_prob_calibrated)

        # Step 6: Save model and reports
        self._save_all(output_dir, data, y_val_all, y_prob, y_prob_calibrated, results)

        logger.info(f"Training complete. Model saved to {output_dir}")
        return results

    def _compute_metrics(
        self,
        data: Dict,
        y_val: np.ndarray,
        y_prob: np.ndarray,
        y_prob_calibrated: np.ndarray
    ) -> Dict[str, Any]:
        """Compute training metrics."""
        # Recall on positive validation samples
        n_val_p = len(data['X_val_p'])
        proba_val_p = y_prob[:n_val_p]
        recall_at_05 = np.mean(proba_val_p >= 0.5)
        recall_at_03 = np.mean(proba_val_p >= 0.3)

        # Class prior estimation
        class_prior = self.model.estimate_class_prior(
            data['X_train_p'], data['X_train_u']
        )

        # Feature importance
        ranking = self.model.get_feature_importance_ranking(data['feature_names'])

        return {
            'recall_at_0.5': float(recall_at_05),
            'recall_at_0.3': float(recall_at_03),
            'class_prior': float(class_prior),
            'feature_importance': [(n, float(i), float(s)) for n, i, s in ranking],
            'n_estimators': self.n_estimators,
            'sampling_ratio': self.sampling_ratio
        }

    def _save_all(
        self,
        output_dir: Path,
        data: Dict,
        y_val: np.ndarray,
        y_prob: np.ndarray,
        y_prob_calibrated: np.ndarray,
        results: Dict
    ) -> None:
        """Save model, calibrator, and reports."""
        # Save model
        model_path = output_dir / "pu_model.pkl"
        self.model.save(str(model_path))

        # Save calibrator
        calibrator_path = output_dir / "calibrator.pkl"
        joblib.dump(self.calibrator, calibrator_path)

        # Save metadata
        metadata = {
            **self.training_info,
            **results
        }
        metadata_path = output_dir / "model_metadata.json"
        with open(metadata_path, 'w') as f:
            json.dump(metadata, f, indent=2)

        # Generate calibration report
        generate_calibration_report(
            y_val, y_prob, y_prob_calibrated,
            output_dir=str(output_dir)
        )

        # Generate summary report
        self._generate_summary_report(output_dir, results)

    def _generate_summary_report(self, output_dir: Path, results: Dict) -> None:
        """Generate training summary report."""
        report_lines = [
            "=" * 60,
            "PU LEARNING MODEL TRAINING REPORT",
            "=" * 60,
            "",
            f"Timestamp: {self.training_info['timestamp']}",
            "",
            "Data Summary:",
            f"  Training - P: {self.training_info['n_train_p']}, U: {self.training_info['n_train_u']}",
            f"  Validation - P: {self.training_info['n_val_p']}, U: {self.training_info['n_val_u']}",
            "",
            "Model Configuration:",
            f"  n_estimators: {self.n_estimators}",
            f"  sampling_ratio: {self.sampling_ratio}",
            f"  calibration: {self.calibration_method}",
            "",
            "Performance:",
            f"  Recall@0.5 (validation P): {results['recall_at_0.5']:.4f}",
            f"  Recall@0.3 (validation P): {results['recall_at_0.3']:.4f}",
            f"  Estimated class prior (π): {results['class_prior']:.4f}",
            "",
            "Feature Importance (Top 5):",
        ]

        for name, imp, std in results['feature_importance'][:5]:
            report_lines.append(f"  {name}: {imp:.4f} ± {std:.4f}")

        report_lines.extend(["", "=" * 60])

        report = "\n".join(report_lines)
        report_path = output_dir / "training_report.txt"
        with open(report_path, 'w') as f:
            f.write(report)

        if self.verbose:
            print(report)


def train_pu_model(
    data_path: str,
    output_dir: str,
    n_estimators: int = 100,
    val_ratio: float = 0.2,
    random_state: int = 42
) -> Dict[str, Any]:
    """
    Convenience function to train a PU model.

    Parameters
    ----------
    data_path : str
        Path to merged_training_data.tsv
    output_dir : str
        Directory to save model
    n_estimators : int
        Number of bagging iterations
    val_ratio : float
        Validation set ratio
    random_state : int
        Random seed

    Returns
    -------
    results : dict
        Training results
    """
    trainer = PUTrainer(
        n_estimators=n_estimators,
        random_state=random_state,
        verbose=1
    )
    return trainer.train(data_path, output_dir, val_ratio)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Train PU Learning model")
    parser.add_argument("-i", "--input", required=True, help="Path to training data")
    parser.add_argument("-o", "--output", required=True, help="Output directory")
    parser.add_argument("-n", "--n-estimators", type=int, default=100)
    parser.add_argument("--val-ratio", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=42)

    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO)
    train_pu_model(args.input, args.output, args.n_estimators, args.val_ratio, args.seed)
