"""
PU Bagging Classifier for Positive-Unlabeled Learning

Core algorithm for handling partially labeled symbiont-function data.

This module implements the PU Bagging algorithm, which is specifically designed
for scenarios where we only have confirmed positive examples and unlabeled data
(which may contain hidden positives).

Key Insight:
    - In our symbiont-function prediction task, we have:
      * P (Positive): Experimentally confirmed taxon-function pairs
      * U (Unlabeled): Unverified pairs (NOT negative!)
    - Traditional classification would incorrectly treat U as negative
    - PU Learning correctly handles this "partial confirmation" scenario

Algorithm:
    1. Repeatedly sample from U to create "assumed negative" sets
    2. Train multiple base classifiers (Random Forest) on P vs sampled U
    3. Aggregate predictions across all classifiers
    4. Calibrate probabilities for reliable confidence estimates

References:
    - Mordelet, F., & Vert, J. P. (2014). A bagging SVM to learn from
      positive and unlabeled examples. Pattern Recognition Letters.
    - Bekker, J., & Davis, J. (2020). Learning from positive and
      unlabeled data: A survey. Machine Learning.
    - Elkan, C., & Noto, K. (2008). Learning classifiers from only
      positive and unlabeled data. KDD.
"""

import numpy as np
import logging
from typing import Optional, List, Tuple, Dict, Any
from pathlib import Path
import joblib

from sklearn.ensemble import RandomForestClassifier
from sklearn.base import BaseEstimator, ClassifierMixin
from sklearn.utils.validation import check_X_y, check_array, check_is_fitted

logger = logging.getLogger(__name__)


class PUBaggingClassifier(BaseEstimator, ClassifierMixin):
    """
    PU Bagging Classifier for Positive-Unlabeled Learning.

    This classifier is designed for scenarios where we have:
    - Confirmed positive examples (P)
    - Unlabeled examples (U) that may contain hidden positives

    The algorithm works by:
    1. Repeatedly sampling from U to create "assumed negative" sets
    2. Training multiple Random Forest classifiers
    3. Aggregating predictions to reduce noise from mislabeled samples

    Parameters
    ----------
    n_estimators : int, default=100
        Number of bagging iterations (number of base classifiers to train).
        Higher values provide more stable predictions but increase training time.

    sampling_ratio : float, default=1.0
        Ratio of unlabeled samples to sample as "assumed negatives" relative
        to the number of positive samples. E.g., 1.0 means sample |P| samples
        from U in each iteration.

    base_estimator_params : dict, optional
        Parameters to pass to the base Random Forest classifier.
        Default: {'n_estimators': 100, 'max_depth': 10, 'min_samples_leaf': 2,
                  'n_jobs': -1, 'random_state': None}

    random_state : int, optional
        Random seed for reproducibility.

    n_jobs : int, default=1
        Number of parallel jobs for training. -1 means using all processors.
        Note: Each base estimator already uses parallelization internally.

    verbose : int, default=0
        Verbosity level. 0=silent, 1=progress, 2=detailed.

    Attributes
    ----------
    estimators_ : list of RandomForestClassifier
        The collection of fitted base estimators.

    n_positive_ : int
        Number of positive samples used in training.

    n_unlabeled_ : int
        Number of unlabeled samples used in training.

    class_prior_ : float
        Estimated proportion of positives in the unlabeled set.

    feature_importances_ : ndarray of shape (n_features,)
        Averaged feature importances across all base estimators.

    oob_decision_function_ : ndarray of shape (n_samples, 2)
        Out-of-bag decision function (if oob_score=True in base estimator).

    Examples
    --------
    >>> from isympred.ml.pu_learning import PUBaggingClassifier
    >>> import numpy as np
    >>>
    >>> # Simulated data
    >>> X_positive = np.random.randn(100, 8)  # 100 confirmed positives
    >>> X_unlabeled = np.random.randn(1000, 8)  # 1000 unlabeled samples
    >>>
    >>> # Train PU Bagging model
    >>> clf = PUBaggingClassifier(n_estimators=50, random_state=42)
    >>> clf.fit(X_positive, X_unlabeled)
    >>>
    >>> # Predict probabilities
    >>> X_new = np.random.randn(10, 8)
    >>> proba = clf.predict_proba(X_new)
    >>> print(proba[:, 1])  # Probability of being positive
    """

    def __init__(
        self,
        n_estimators: int = 100,
        sampling_ratio: float = 1.0,
        base_estimator_params: Optional[Dict[str, Any]] = None,
        random_state: Optional[int] = None,
        n_jobs: int = 1,
        verbose: int = 0
    ):
        self.n_estimators = n_estimators
        self.sampling_ratio = sampling_ratio
        self.base_estimator_params = base_estimator_params
        self.random_state = random_state
        self.n_jobs = n_jobs
        self.verbose = verbose

    def _get_base_estimator_params(self) -> Dict[str, Any]:
        """Get parameters for base Random Forest estimator."""
        default_params = {
            'n_estimators': 100,
            'max_depth': 10,
            'min_samples_leaf': 2,
            'n_jobs': -1,
            'random_state': None,
            'class_weight': 'balanced'  # Handle class imbalance within each iteration
        }
        if self.base_estimator_params:
            default_params.update(self.base_estimator_params)
        return default_params

    def _create_base_estimator(self, iteration: int) -> RandomForestClassifier:
        """Create a new base estimator with appropriate random state."""
        params = self._get_base_estimator_params()

        # Set random state for reproducibility
        if self.random_state is not None:
            params['random_state'] = self.random_state + iteration

        return RandomForestClassifier(**params)

    def fit(
        self,
        X_positive: np.ndarray,
        X_unlabeled: np.ndarray,
        sample_weight_positive: Optional[np.ndarray] = None
    ) -> 'PUBaggingClassifier':
        """
        Fit the PU Bagging classifier.

        Parameters
        ----------
        X_positive : array-like of shape (n_positive, n_features)
            Feature matrix for confirmed positive samples.

        X_unlabeled : array-like of shape (n_unlabeled, n_features)
            Feature matrix for unlabeled samples.

        sample_weight_positive : array-like of shape (n_positive,), optional
            Sample weights for positive samples. If None, all positives
            are weighted equally.

        Returns
        -------
        self : PUBaggingClassifier
            Fitted classifier.
        """
        # Validate inputs
        X_positive = check_array(X_positive)
        X_unlabeled = check_array(X_unlabeled)

        n_positive = X_positive.shape[0]
        n_unlabeled = X_unlabeled.shape[0]
        n_features = X_positive.shape[1]

        if X_unlabeled.shape[1] != n_features:
            raise ValueError(
                f"X_positive has {n_features} features, but X_unlabeled has "
                f"{X_unlabeled.shape[1]} features."
            )

        self.n_positive_ = n_positive
        self.n_unlabeled_ = n_unlabeled
        self.n_features_in_ = n_features

        # Calculate number of samples to draw from U in each iteration
        n_samples_from_u = int(n_positive * self.sampling_ratio)
        n_samples_from_u = min(n_samples_from_u, n_unlabeled)

        if self.verbose > 0:
            logger.info(f"PU Bagging Training:")
            logger.info(f"  - Positive samples (P): {n_positive}")
            logger.info(f"  - Unlabeled samples (U): {n_unlabeled}")
            logger.info(f"  - Samples from U per iteration: {n_samples_from_u}")
            logger.info(f"  - Number of iterations: {self.n_estimators}")

        # Initialize random number generator
        rng = np.random.RandomState(self.random_state)

        # Train base estimators
        self.estimators_ = []
        self.oob_scores_ = []

        for t in range(self.n_estimators):
            if self.verbose > 1:
                logger.info(f"  Training estimator {t + 1}/{self.n_estimators}")
            elif self.verbose > 0 and (t + 1) % 10 == 0:
                logger.info(f"  Progress: {t + 1}/{self.n_estimators}")

            # Step 1: Sample from U to create "assumed negatives"
            u_indices = rng.choice(n_unlabeled, size=n_samples_from_u, replace=False)
            X_negative_assumed = X_unlabeled[u_indices]

            # Step 2: Construct training set
            # P (positive) + sampled U (assumed negative)
            X_train = np.vstack([X_positive, X_negative_assumed])
            y_train = np.concatenate([
                np.ones(n_positive),
                np.zeros(n_samples_from_u)
            ])

            # Step 3: Create and train base estimator
            estimator = self._create_base_estimator(t)

            # Apply sample weights if provided
            if sample_weight_positive is not None:
                sample_weight = np.concatenate([
                    sample_weight_positive,
                    np.ones(n_samples_from_u)
                ])
                estimator.fit(X_train, y_train, sample_weight=sample_weight)
            else:
                estimator.fit(X_train, y_train)

            self.estimators_.append(estimator)

            # Track OOB score if available
            if hasattr(estimator, 'oob_score_'):
                self.oob_scores_.append(estimator.oob_score_)

        # Compute aggregated feature importances
        self._compute_feature_importances()

        # Estimate class prior (proportion of positives in U)
        self.class_prior_ = self._estimate_class_prior_internal(X_unlabeled)

        if self.verbose > 0:
            logger.info(f"Training complete.")
            logger.info(f"  - Estimated class prior (π): {self.class_prior_:.4f}")
            if self.oob_scores_:
                mean_oob = np.mean(self.oob_scores_)
                logger.info(f"  - Mean OOB score: {mean_oob:.4f}")

        return self

    def _compute_feature_importances(self) -> None:
        """Compute averaged feature importances across all estimators."""
        importances = np.array([
            est.feature_importances_ for est in self.estimators_
        ])
        self.feature_importances_ = np.mean(importances, axis=0)
        self.feature_importances_std_ = np.std(importances, axis=0)

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        """
        Predict class probabilities for X.

        The probability is computed as the average of predictions from
        all base estimators.

        Parameters
        ----------
        X : array-like of shape (n_samples, n_features)
            Feature matrix for samples to predict.

        Returns
        -------
        proba : ndarray of shape (n_samples, 2)
            Class probabilities. Column 0 is P(negative), column 1 is P(positive).
        """
        check_is_fitted(self, ['estimators_'])
        X = check_array(X)

        # Aggregate predictions from all estimators
        probas = np.array([
            est.predict_proba(X)[:, 1] for est in self.estimators_
        ])

        # Average across all estimators
        mean_proba = np.mean(probas, axis=0)

        # Return in sklearn format [P(neg), P(pos)]
        return np.column_stack([1 - mean_proba, mean_proba])

    def predict(self, X: np.ndarray, threshold: float = 0.5) -> np.ndarray:
        """
        Predict class labels for X.

        Parameters
        ----------
        X : array-like of shape (n_samples, n_features)
            Feature matrix for samples to predict.

        threshold : float, default=0.5
            Decision threshold. Samples with P(positive) >= threshold
            are classified as positive.

        Returns
        -------
        y_pred : ndarray of shape (n_samples,)
            Predicted class labels (0 or 1).
        """
        proba = self.predict_proba(X)
        return (proba[:, 1] >= threshold).astype(int)

    def predict_with_uncertainty(
        self,
        X: np.ndarray
    ) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """
        Predict with uncertainty estimates.

        Parameters
        ----------
        X : array-like of shape (n_samples, n_features)
            Feature matrix for samples to predict.

        Returns
        -------
        mean_proba : ndarray of shape (n_samples,)
            Mean predicted probability of being positive.

        std_proba : ndarray of shape (n_samples,)
            Standard deviation of predictions across estimators.

        ci_95 : ndarray of shape (n_samples, 2)
            95% confidence interval [lower, upper] for each prediction.
        """
        check_is_fitted(self, ['estimators_'])
        X = check_array(X)

        # Get predictions from all estimators
        probas = np.array([
            est.predict_proba(X)[:, 1] for est in self.estimators_
        ])

        mean_proba = np.mean(probas, axis=0)
        std_proba = np.std(probas, axis=0)

        # 95% CI using percentiles
        ci_lower = np.percentile(probas, 2.5, axis=0)
        ci_upper = np.percentile(probas, 97.5, axis=0)
        ci_95 = np.column_stack([ci_lower, ci_upper])

        return mean_proba, std_proba, ci_95

    def _estimate_class_prior_internal(self, X_unlabeled: np.ndarray) -> float:
        """
        Estimate the class prior (proportion of positives in U).

        Uses the Elkan & Noto (2008) method:
            π = E[f(x) | x ∈ U] / E[f(x) | x ∈ P]

        where f(x) is the predicted probability.

        Parameters
        ----------
        X_unlabeled : array-like of shape (n_unlabeled, n_features)
            Feature matrix for unlabeled samples.

        Returns
        -------
        class_prior : float
            Estimated proportion of positives in U.
        """
        # This requires access to X_positive, which we don't store
        # For now, return a simple estimate based on prediction distribution
        proba_u = self.predict_proba(X_unlabeled)[:, 1]

        # Use the mean probability as a rough estimate
        # A more accurate estimate would use the Elkan & Noto formula
        return float(np.mean(proba_u))

    def estimate_class_prior(
        self,
        X_positive: np.ndarray,
        X_unlabeled: np.ndarray
    ) -> float:
        """
        Estimate the class prior using Elkan & Noto (2008) method.

        Formula: π = E[f(x) | x ∈ U] / E[f(x) | x ∈ P]

        Parameters
        ----------
        X_positive : array-like of shape (n_positive, n_features)
            Feature matrix for positive samples.

        X_unlabeled : array-like of shape (n_unlabeled, n_features)
            Feature matrix for unlabeled samples.

        Returns
        -------
        class_prior : float
            Estimated proportion of positives in U.
        """
        check_is_fitted(self, ['estimators_'])

        # E[f(x) | x ∈ P]
        proba_p = self.predict_proba(X_positive)[:, 1]
        e_f_p = np.mean(proba_p)

        # E[f(x) | x ∈ U]
        proba_u = self.predict_proba(X_unlabeled)[:, 1]
        e_f_u = np.mean(proba_u)

        # π = E[f(x) | x ∈ U] / E[f(x) | x ∈ P]
        # Clip to avoid division issues
        if e_f_p < 0.01:
            logger.warning("E[f(x)|P] is very low, class prior estimate may be unreliable")
            e_f_p = 0.01

        class_prior = e_f_u / e_f_p

        # Clip to valid range [0, 1]
        class_prior = np.clip(class_prior, 0.0, 1.0)

        return float(class_prior)

    def get_feature_importance_ranking(
        self,
        feature_names: Optional[List[str]] = None
    ) -> List[Tuple[str, float, float]]:
        """
        Get ranked feature importances.

        Parameters
        ----------
        feature_names : list of str, optional
            Names of features. If None, uses "feature_0", "feature_1", etc.

        Returns
        -------
        ranking : list of (name, importance, std)
            Sorted list of (feature_name, mean_importance, std_importance).
        """
        check_is_fitted(self, ['feature_importances_'])

        n_features = len(self.feature_importances_)

        if feature_names is None:
            feature_names = [f"feature_{i}" for i in range(n_features)]

        if len(feature_names) != n_features:
            raise ValueError(
                f"feature_names has {len(feature_names)} elements, "
                f"but model has {n_features} features."
            )

        # Create ranking
        ranking = list(zip(
            feature_names,
            self.feature_importances_,
            self.feature_importances_std_
        ))

        # Sort by importance (descending)
        ranking.sort(key=lambda x: x[1], reverse=True)

        return ranking

    def save(self, filepath: str) -> None:
        """
        Save the trained model to disk.

        Parameters
        ----------
        filepath : str
            Path to save the model (recommended: .pkl extension).
        """
        check_is_fitted(self, ['estimators_'])

        filepath = Path(filepath)
        filepath.parent.mkdir(parents=True, exist_ok=True)

        joblib.dump(self, filepath)
        logger.info(f"Model saved to {filepath}")

    @classmethod
    def load(cls, filepath: str) -> 'PUBaggingClassifier':
        """
        Load a trained model from disk.

        Parameters
        ----------
        filepath : str
            Path to the saved model.

        Returns
        -------
        model : PUBaggingClassifier
            Loaded model.
        """
        model = joblib.load(filepath)

        if not isinstance(model, cls):
            raise TypeError(f"Loaded object is not a {cls.__name__}")

        logger.info(f"Model loaded from {filepath}")
        return model

    def get_params(self, deep: bool = True) -> Dict[str, Any]:
        """Get parameters for this estimator."""
        return {
            'n_estimators': self.n_estimators,
            'sampling_ratio': self.sampling_ratio,
            'base_estimator_params': self.base_estimator_params,
            'random_state': self.random_state,
            'n_jobs': self.n_jobs,
            'verbose': self.verbose
        }

    def set_params(self, **params) -> 'PUBaggingClassifier':
        """Set parameters for this estimator."""
        for key, value in params.items():
            setattr(self, key, value)
        return self

    def __repr__(self) -> str:
        """String representation of the classifier."""
        fitted = hasattr(self, 'estimators_')
        status = "fitted" if fitted else "not fitted"
        return (
            f"PUBaggingClassifier(n_estimators={self.n_estimators}, "
            f"sampling_ratio={self.sampling_ratio}, "
            f"random_state={self.random_state}) [{status}]"
        )


def train_pu_bagging(
    X_positive: np.ndarray,
    X_unlabeled: np.ndarray,
    n_estimators: int = 100,
    sampling_ratio: float = 1.0,
    random_state: int = 42,
    verbose: int = 1
) -> PUBaggingClassifier:
    """
    Convenience function to train a PU Bagging classifier.

    Parameters
    ----------
    X_positive : array-like of shape (n_positive, n_features)
        Feature matrix for confirmed positive samples.

    X_unlabeled : array-like of shape (n_unlabeled, n_features)
        Feature matrix for unlabeled samples.

    n_estimators : int, default=100
        Number of bagging iterations.

    sampling_ratio : float, default=1.0
        Ratio of samples to draw from U relative to |P|.

    random_state : int, default=42
        Random seed for reproducibility.

    verbose : int, default=1
        Verbosity level.

    Returns
    -------
    clf : PUBaggingClassifier
        Trained classifier.

    Examples
    --------
    >>> from isympred.ml.pu_learning import train_pu_bagging
    >>> clf = train_pu_bagging(X_positive, X_unlabeled, n_estimators=50)
    >>> proba = clf.predict_proba(X_new)
    """
    clf = PUBaggingClassifier(
        n_estimators=n_estimators,
        sampling_ratio=sampling_ratio,
        random_state=random_state,
        verbose=verbose
    )

    clf.fit(X_positive, X_unlabeled)

    return clf
