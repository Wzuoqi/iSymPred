"""
Unit tests for PU Learning module.

Tests cover:
1. PUBaggingClassifier - core algorithm
2. ProbabilityCalibrator - calibration methods
3. Integration tests with real-like data
"""

import pytest
import numpy as np
import tempfile
from pathlib import Path

# Import modules to test
import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from isympred.ml.pu_learning import PUBaggingClassifier, train_pu_bagging
from isympred.ml.calibration import (
    ProbabilityCalibrator,
    calibrate_pu_model,
    compute_calibration_metrics,
    generate_calibration_report
)


# ============================================================================
# Fixtures
# ============================================================================

@pytest.fixture
def synthetic_pu_data():
    """
    Generate synthetic PU data for testing.

    Creates a scenario where:
    - Positive samples have higher values in features 0 and 1
    - Unlabeled samples are a mix (some are hidden positives)
    """
    np.random.seed(42)

    n_positive = 100
    n_unlabeled = 500
    n_features = 8

    # Positive samples: higher mean in first two features
    X_positive = np.random.randn(n_positive, n_features)
    X_positive[:, 0] += 2.0  # Shift feature 0
    X_positive[:, 1] += 1.5  # Shift feature 1

    # Unlabeled samples: mix of true negatives and hidden positives
    # ~20% are hidden positives
    n_hidden_positive = int(n_unlabeled * 0.2)
    n_true_negative = n_unlabeled - n_hidden_positive

    X_true_negative = np.random.randn(n_true_negative, n_features)
    X_hidden_positive = np.random.randn(n_hidden_positive, n_features)
    X_hidden_positive[:, 0] += 2.0
    X_hidden_positive[:, 1] += 1.5

    X_unlabeled = np.vstack([X_true_negative, X_hidden_positive])

    # Ground truth for unlabeled (for evaluation only)
    y_unlabeled_true = np.concatenate([
        np.zeros(n_true_negative),
        np.ones(n_hidden_positive)
    ])

    # Shuffle unlabeled
    shuffle_idx = np.random.permutation(n_unlabeled)
    X_unlabeled = X_unlabeled[shuffle_idx]
    y_unlabeled_true = y_unlabeled_true[shuffle_idx]

    return {
        'X_positive': X_positive,
        'X_unlabeled': X_unlabeled,
        'y_unlabeled_true': y_unlabeled_true,
        'n_features': n_features,
        'hidden_positive_ratio': 0.2
    }


@pytest.fixture
def small_pu_data():
    """Small dataset for quick tests."""
    np.random.seed(123)

    X_positive = np.random.randn(20, 4)
    X_positive[:, 0] += 2.0

    X_unlabeled = np.random.randn(100, 4)

    return X_positive, X_unlabeled


# ============================================================================
# PUBaggingClassifier Tests
# ============================================================================

class TestPUBaggingClassifier:
    """Tests for PUBaggingClassifier."""

    def test_init_default_params(self):
        """Test initialization with default parameters."""
        clf = PUBaggingClassifier()

        assert clf.n_estimators == 100
        assert clf.sampling_ratio == 1.0
        assert clf.random_state is None
        assert clf.verbose == 0

    def test_init_custom_params(self):
        """Test initialization with custom parameters."""
        clf = PUBaggingClassifier(
            n_estimators=50,
            sampling_ratio=0.5,
            random_state=42,
            verbose=1
        )

        assert clf.n_estimators == 50
        assert clf.sampling_ratio == 0.5
        assert clf.random_state == 42
        assert clf.verbose == 1

    def test_fit_basic(self, small_pu_data):
        """Test basic fitting."""
        X_positive, X_unlabeled = small_pu_data

        clf = PUBaggingClassifier(n_estimators=10, random_state=42)
        clf.fit(X_positive, X_unlabeled)

        # Check fitted attributes
        assert hasattr(clf, 'estimators_')
        assert len(clf.estimators_) == 10
        assert clf.n_positive_ == 20
        assert clf.n_unlabeled_ == 100
        assert clf.n_features_in_ == 4

    def test_fit_feature_importances(self, small_pu_data):
        """Test that feature importances are computed."""
        X_positive, X_unlabeled = small_pu_data

        clf = PUBaggingClassifier(n_estimators=10, random_state=42)
        clf.fit(X_positive, X_unlabeled)

        assert hasattr(clf, 'feature_importances_')
        assert len(clf.feature_importances_) == 4
        assert hasattr(clf, 'feature_importances_std_')

        # Feature importances should sum to ~1
        assert 0.9 < np.sum(clf.feature_importances_) < 1.1

    def test_predict_proba_shape(self, small_pu_data):
        """Test predict_proba output shape."""
        X_positive, X_unlabeled = small_pu_data

        clf = PUBaggingClassifier(n_estimators=10, random_state=42)
        clf.fit(X_positive, X_unlabeled)

        # Predict on new data
        X_test = np.random.randn(15, 4)
        proba = clf.predict_proba(X_test)

        assert proba.shape == (15, 2)
        assert np.allclose(proba.sum(axis=1), 1.0)  # Probabilities sum to 1

    def test_predict_proba_range(self, small_pu_data):
        """Test that probabilities are in valid range."""
        X_positive, X_unlabeled = small_pu_data

        clf = PUBaggingClassifier(n_estimators=10, random_state=42)
        clf.fit(X_positive, X_unlabeled)

        proba = clf.predict_proba(X_unlabeled)

        assert np.all(proba >= 0)
        assert np.all(proba <= 1)

    def test_predict_basic(self, small_pu_data):
        """Test basic prediction."""
        X_positive, X_unlabeled = small_pu_data

        clf = PUBaggingClassifier(n_estimators=10, random_state=42)
        clf.fit(X_positive, X_unlabeled)

        y_pred = clf.predict(X_unlabeled)

        assert y_pred.shape == (100,)
        assert set(np.unique(y_pred)).issubset({0, 1})

    def test_predict_with_threshold(self, small_pu_data):
        """Test prediction with different thresholds."""
        X_positive, X_unlabeled = small_pu_data

        clf = PUBaggingClassifier(n_estimators=10, random_state=42)
        clf.fit(X_positive, X_unlabeled)

        y_pred_05 = clf.predict(X_unlabeled, threshold=0.5)
        y_pred_08 = clf.predict(X_unlabeled, threshold=0.8)

        # Higher threshold should predict fewer positives
        assert np.sum(y_pred_08) <= np.sum(y_pred_05)

    def test_predict_with_uncertainty(self, small_pu_data):
        """Test prediction with uncertainty estimates."""
        X_positive, X_unlabeled = small_pu_data

        clf = PUBaggingClassifier(n_estimators=10, random_state=42)
        clf.fit(X_positive, X_unlabeled)

        mean_proba, std_proba, ci_95 = clf.predict_with_uncertainty(X_unlabeled)

        assert mean_proba.shape == (100,)
        assert std_proba.shape == (100,)
        assert ci_95.shape == (100, 2)

        # CI lower should be <= mean <= CI upper
        assert np.all(ci_95[:, 0] <= mean_proba)
        assert np.all(mean_proba <= ci_95[:, 1])

    def test_reproducibility(self, small_pu_data):
        """Test that results are reproducible with same random_state."""
        X_positive, X_unlabeled = small_pu_data

        clf1 = PUBaggingClassifier(n_estimators=10, random_state=42)
        clf1.fit(X_positive, X_unlabeled)
        proba1 = clf1.predict_proba(X_unlabeled)

        clf2 = PUBaggingClassifier(n_estimators=10, random_state=42)
        clf2.fit(X_positive, X_unlabeled)
        proba2 = clf2.predict_proba(X_unlabeled)

        np.testing.assert_array_almost_equal(proba1, proba2)

    def test_class_prior_estimation(self, synthetic_pu_data):
        """Test class prior estimation."""
        data = synthetic_pu_data

        clf = PUBaggingClassifier(n_estimators=20, random_state=42)
        clf.fit(data['X_positive'], data['X_unlabeled'])

        # Estimate class prior
        class_prior = clf.estimate_class_prior(
            data['X_positive'],
            data['X_unlabeled']
        )

        # Should be in valid range
        assert 0 <= class_prior <= 1

        # Should be somewhat close to true ratio (0.2)
        # Allow large margin due to estimation uncertainty
        assert 0.05 < class_prior < 0.5

    def test_feature_importance_ranking(self, synthetic_pu_data):
        """Test feature importance ranking."""
        data = synthetic_pu_data

        clf = PUBaggingClassifier(n_estimators=20, random_state=42)
        clf.fit(data['X_positive'], data['X_unlabeled'])

        feature_names = [f"feature_{i}" for i in range(data['n_features'])]
        ranking = clf.get_feature_importance_ranking(feature_names)

        assert len(ranking) == data['n_features']

        # First two features should be most important (they define the positive class)
        top_features = [r[0] for r in ranking[:2]]
        assert 'feature_0' in top_features or 'feature_1' in top_features

    def test_save_and_load(self, small_pu_data):
        """Test model save and load."""
        X_positive, X_unlabeled = small_pu_data

        clf = PUBaggingClassifier(n_estimators=10, random_state=42)
        clf.fit(X_positive, X_unlabeled)

        proba_before = clf.predict_proba(X_unlabeled)

        with tempfile.TemporaryDirectory() as tmpdir:
            model_path = Path(tmpdir) / "model.pkl"
            clf.save(str(model_path))

            assert model_path.exists()

            clf_loaded = PUBaggingClassifier.load(str(model_path))
            proba_after = clf_loaded.predict_proba(X_unlabeled)

            np.testing.assert_array_almost_equal(proba_before, proba_after)

    def test_not_fitted_error(self):
        """Test that predict raises error if not fitted."""
        clf = PUBaggingClassifier()
        X_test = np.random.randn(10, 4)

        with pytest.raises(Exception):  # sklearn raises NotFittedError
            clf.predict_proba(X_test)

    def test_feature_mismatch_error(self, small_pu_data):
        """Test error when feature dimensions don't match."""
        X_positive, X_unlabeled = small_pu_data

        # Create unlabeled with different number of features
        X_unlabeled_wrong = np.random.randn(100, 5)  # 5 features instead of 4

        clf = PUBaggingClassifier(n_estimators=10, random_state=42)

        with pytest.raises(ValueError):
            clf.fit(X_positive, X_unlabeled_wrong)


class TestTrainPUBagging:
    """Tests for train_pu_bagging convenience function."""

    def test_basic_usage(self, small_pu_data):
        """Test basic usage of convenience function."""
        X_positive, X_unlabeled = small_pu_data

        clf = train_pu_bagging(
            X_positive, X_unlabeled,
            n_estimators=10,
            random_state=42,
            verbose=0
        )

        assert isinstance(clf, PUBaggingClassifier)
        assert hasattr(clf, 'estimators_')


# ============================================================================
# ProbabilityCalibrator Tests
# ============================================================================

class TestProbabilityCalibrator:
    """Tests for ProbabilityCalibrator."""

    def test_init_isotonic(self):
        """Test initialization with isotonic method."""
        calibrator = ProbabilityCalibrator(method='isotonic')
        assert calibrator.method == 'isotonic'
        assert not calibrator.is_fitted_

    def test_init_sigmoid(self):
        """Test initialization with sigmoid method."""
        calibrator = ProbabilityCalibrator(method='sigmoid')
        assert calibrator.method == 'sigmoid'

    def test_init_invalid_method(self):
        """Test that invalid method raises error."""
        with pytest.raises(ValueError):
            ProbabilityCalibrator(method='invalid')

    def test_fit_isotonic(self):
        """Test fitting with isotonic regression."""
        np.random.seed(42)
        y_true = np.random.randint(0, 2, 100)
        y_prob = np.random.rand(100)

        calibrator = ProbabilityCalibrator(method='isotonic')
        calibrator.fit(y_true, y_prob)

        assert calibrator.is_fitted_

    def test_fit_sigmoid(self):
        """Test fitting with sigmoid (Platt scaling)."""
        np.random.seed(42)
        y_true = np.random.randint(0, 2, 100)
        y_prob = np.random.rand(100)

        calibrator = ProbabilityCalibrator(method='sigmoid')
        calibrator.fit(y_true, y_prob)

        assert calibrator.is_fitted_

    def test_calibrate_output_range(self):
        """Test that calibrated probabilities are in valid range."""
        np.random.seed(42)
        y_true = np.random.randint(0, 2, 100)
        y_prob = np.random.rand(100)

        calibrator = ProbabilityCalibrator(method='isotonic')
        calibrator.fit(y_true, y_prob)

        y_calibrated = calibrator.calibrate(y_prob)

        assert np.all(y_calibrated >= 0)
        assert np.all(y_calibrated <= 1)

    def test_calibrate_not_fitted_error(self):
        """Test that calibrate raises error if not fitted."""
        calibrator = ProbabilityCalibrator()
        y_prob = np.random.rand(10)

        with pytest.raises(RuntimeError):
            calibrator.calibrate(y_prob)

    def test_fit_calibrate(self):
        """Test fit_calibrate convenience method."""
        np.random.seed(42)
        y_true = np.random.randint(0, 2, 100)
        y_prob = np.random.rand(100)

        calibrator = ProbabilityCalibrator(method='isotonic')
        y_calibrated = calibrator.fit_calibrate(y_true, y_prob)

        assert calibrator.is_fitted_
        assert len(y_calibrated) == 100


class TestCalibrationMetrics:
    """Tests for calibration metrics."""

    def test_compute_calibration_metrics(self):
        """Test computing calibration metrics."""
        np.random.seed(42)
        y_true = np.random.randint(0, 2, 100)
        y_prob = np.random.rand(100)

        metrics = compute_calibration_metrics(y_true, y_prob)

        assert 'brier_score' in metrics
        assert 'ece' in metrics
        assert 'mce' in metrics

        # Brier score should be in [0, 1]
        assert 0 <= metrics['brier_score'] <= 1

        # ECE and MCE should be in [0, 1]
        assert 0 <= metrics['ece'] <= 1
        assert 0 <= metrics['mce'] <= 1

    def test_perfect_calibration(self):
        """Test metrics for perfectly calibrated predictions."""
        # Perfect calibration: predicted prob = actual frequency
        y_true = np.array([0, 0, 0, 0, 0, 1, 1, 1, 1, 1])
        y_prob = np.array([0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 1.0, 1.0, 1.0, 1.0])

        metrics = compute_calibration_metrics(y_true, y_prob, n_bins=2)

        # Brier score should be 0 for perfect predictions
        assert metrics['brier_score'] == 0.0


class TestGenerateCalibrationReport:
    """Tests for calibration report generation."""

    def test_generate_report_basic(self):
        """Test basic report generation."""
        np.random.seed(42)
        y_true = np.random.randint(0, 2, 100)
        y_prob = np.random.rand(100)

        report = generate_calibration_report(y_true, y_prob)

        assert "PROBABILITY CALIBRATION REPORT" in report
        assert "Brier Score" in report
        assert "ECE" in report

    def test_generate_report_with_calibrated(self):
        """Test report with calibrated probabilities."""
        np.random.seed(42)
        y_true = np.random.randint(0, 2, 100)
        y_prob = np.random.rand(100)
        y_prob_calibrated = np.random.rand(100)

        report = generate_calibration_report(y_true, y_prob, y_prob_calibrated)

        assert "Calibrated Model" in report
        assert "Improvement" in report

    def test_generate_report_save_to_dir(self):
        """Test saving report to directory."""
        np.random.seed(42)
        y_true = np.random.randint(0, 2, 100)
        y_prob = np.random.rand(100)

        with tempfile.TemporaryDirectory() as tmpdir:
            report = generate_calibration_report(
                y_true, y_prob,
                output_dir=tmpdir
            )

            report_path = Path(tmpdir) / "calibration_report.txt"
            assert report_path.exists()


# ============================================================================
# Integration Tests
# ============================================================================

class TestIntegration:
    """Integration tests combining PU Learning and Calibration."""

    def test_full_pipeline(self, synthetic_pu_data):
        """Test full PU Learning + Calibration pipeline."""
        data = synthetic_pu_data

        # Step 1: Train PU Bagging model
        clf = PUBaggingClassifier(n_estimators=20, random_state=42)
        clf.fit(data['X_positive'], data['X_unlabeled'])

        # Step 2: Get predictions
        y_prob = clf.predict_proba(data['X_unlabeled'])[:, 1]

        # Step 3: Calibrate probabilities
        calibrator = ProbabilityCalibrator(method='isotonic')
        y_prob_calibrated = calibrator.fit_calibrate(
            data['y_unlabeled_true'],  # Using ground truth for calibration
            y_prob
        )

        # Step 4: Compute metrics
        metrics_before = compute_calibration_metrics(
            data['y_unlabeled_true'], y_prob
        )
        metrics_after = compute_calibration_metrics(
            data['y_unlabeled_true'], y_prob_calibrated
        )

        # Calibration should generally improve or maintain metrics
        # (not always guaranteed, but usually true)
        assert metrics_after['brier_score'] <= metrics_before['brier_score'] + 0.1

    def test_positive_samples_high_probability(self, synthetic_pu_data):
        """Test that positive samples get high probability predictions."""
        data = synthetic_pu_data

        clf = PUBaggingClassifier(n_estimators=30, random_state=42)
        clf.fit(data['X_positive'], data['X_unlabeled'])

        # Predict on positive samples
        proba_positive = clf.predict_proba(data['X_positive'])[:, 1]

        # Most positive samples should have high probability
        assert np.mean(proba_positive > 0.5) > 0.7

    def test_hidden_positives_detection(self, synthetic_pu_data):
        """Test that hidden positives in U get higher probabilities."""
        data = synthetic_pu_data

        clf = PUBaggingClassifier(n_estimators=30, random_state=42)
        clf.fit(data['X_positive'], data['X_unlabeled'])

        # Predict on unlabeled
        proba_unlabeled = clf.predict_proba(data['X_unlabeled'])[:, 1]

        # Split by ground truth
        hidden_positive_mask = data['y_unlabeled_true'] == 1
        true_negative_mask = data['y_unlabeled_true'] == 0

        mean_prob_hidden_positive = np.mean(proba_unlabeled[hidden_positive_mask])
        mean_prob_true_negative = np.mean(proba_unlabeled[true_negative_mask])

        # Hidden positives should have higher average probability
        assert mean_prob_hidden_positive > mean_prob_true_negative


# ============================================================================
# Run tests
# ============================================================================

if __name__ == "__main__":
    pytest.main([__file__, "-v"])
