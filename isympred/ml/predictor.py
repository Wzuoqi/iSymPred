"""
PU Learning Model Predictor

Load trained model and make predictions on new data.
"""

import json
import logging
from pathlib import Path
from typing import Optional, Tuple

import numpy as np
import pandas as pd
import joblib

from .pu_learning import PUBaggingClassifier
from .calibration import ProbabilityCalibrator
from .data_loader import FEATURE_COLUMNS

logger = logging.getLogger(__name__)


class PUPredictor:
    """
    PU Learning model predictor.

    Load trained model and calibrator, make predictions on new data.
    """

    def __init__(self, model_dir: str):
        """
        Initialize predictor by loading model from directory.

        Parameters
        ----------
        model_dir : str
            Directory containing pu_model.pkl and calibrator.pkl
        """
        self.model_dir = Path(model_dir)
        self.model = None
        self.calibrator = None
        self.metadata = None

        self._load_model()

    def _load_model(self) -> None:
        """Load model, calibrator, and metadata."""
        model_path = self.model_dir / "pu_model.pkl"
        calibrator_path = self.model_dir / "calibrator.pkl"
        metadata_path = self.model_dir / "model_metadata.json"

        if not model_path.exists():
            raise FileNotFoundError(f"Model not found: {model_path}")

        self.model = PUBaggingClassifier.load(str(model_path))

        if calibrator_path.exists():
            self.calibrator = joblib.load(calibrator_path)

        if metadata_path.exists():
            with open(metadata_path) as f:
                self.metadata = json.load(f)

        logger.info(f"Model loaded from {self.model_dir}")

    def predict(
        self,
        X: np.ndarray,
        calibrate: bool = True,
        threshold: float = 0.5
    ) -> Tuple[np.ndarray, np.ndarray]:
        """
        Make predictions on feature matrix.

        Parameters
        ----------
        X : np.ndarray
            Feature matrix (n_samples, n_features)
        calibrate : bool
            Whether to apply probability calibration
        threshold : float
            Decision threshold

        Returns
        -------
        y_pred : np.ndarray
            Predicted labels (0 or 1)
        y_prob : np.ndarray
            Predicted probabilities
        """
        y_prob = self.model.predict_proba(X)[:, 1]

        if calibrate and self.calibrator is not None:
            y_prob = self.calibrator.calibrate(y_prob)

        y_pred = (y_prob >= threshold).astype(int)

        return y_pred, y_prob

    def predict_dataframe(
        self,
        df: pd.DataFrame,
        calibrate: bool = True,
        threshold: float = 0.5
    ) -> pd.DataFrame:
        """
        Make predictions on DataFrame and return results.

        Parameters
        ----------
        df : pd.DataFrame
            DataFrame with feature columns
        calibrate : bool
            Whether to apply calibration
        threshold : float
            Decision threshold

        Returns
        -------
        result : pd.DataFrame
            Original data with prediction columns added
        """
        # Extract features
        X = df[FEATURE_COLUMNS].values

        # Predict
        y_pred, y_prob = self.predict(X, calibrate, threshold)

        # Get uncertainty
        mean_prob, std_prob, ci_95 = self.model.predict_with_uncertainty(X)

        # Add to dataframe
        result = df.copy()
        result['PU_Probability'] = y_prob
        result['PU_Prediction'] = y_pred
        result['PU_Std'] = std_prob
        result['PU_CI_Lower'] = ci_95[:, 0]
        result['PU_CI_Upper'] = ci_95[:, 1]

        # Add confidence level
        result['Confidence_Level'] = pd.cut(
            y_prob,
            bins=[0, 0.3, 0.5, 0.7, 1.0],
            labels=['Low', 'Medium-Low', 'Medium-High', 'High']
        )

        return result

    def predict_file(
        self,
        input_path: str,
        output_path: str,
        calibrate: bool = True,
        threshold: float = 0.5
    ) -> pd.DataFrame:
        """
        Load data from file, predict, and save results.

        Parameters
        ----------
        input_path : str
            Path to input TSV file
        output_path : str
            Path to save predictions
        calibrate : bool
            Whether to apply calibration
        threshold : float
            Decision threshold

        Returns
        -------
        result : pd.DataFrame
            Predictions
        """
        df = pd.read_csv(input_path, sep='\t')
        result = self.predict_dataframe(df, calibrate, threshold)

        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        result.to_csv(output_path, sep='\t', index=False)

        logger.info(f"Predictions saved to {output_path}")
        return result


def load_and_predict(
    model_dir: str,
    input_path: str,
    output_path: str,
    threshold: float = 0.5
) -> pd.DataFrame:
    """Convenience function to load model and make predictions."""
    predictor = PUPredictor(model_dir)
    return predictor.predict_file(input_path, output_path, threshold=threshold)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Predict with PU model")
    parser.add_argument("-m", "--model", required=True, help="Model directory")
    parser.add_argument("-i", "--input", required=True, help="Input TSV file")
    parser.add_argument("-o", "--output", required=True, help="Output TSV file")
    parser.add_argument("-t", "--threshold", type=float, default=0.5)

    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO)
    load_and_predict(args.model, args.input, args.output, args.threshold)
