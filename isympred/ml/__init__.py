"""
iSymPred Machine Learning Module

PU Learning (Positive-Unlabeled Learning) framework for key symbiont identification.
"""

from .pu_learning import PUBaggingClassifier, train_pu_bagging
from .calibration import (
    ProbabilityCalibrator,
    calibrate_pu_model,
    compute_calibration_metrics,
    plot_calibration_curve,
    generate_calibration_report
)
from .data_loader import (
    load_training_data,
    split_positive_unlabeled,
    prepare_training_data,
    get_feature_names,
    FEATURE_COLUMNS
)
from .trainer import PUTrainer, train_pu_model
from .predictor import PUPredictor, load_and_predict
from .evaluator import (
    recall_at_positive,
    precision_at_k,
    compute_pu_metrics,
    generate_evaluation_report
)
from .visualization import (
    plot_feature_importance,
    plot_calibration_curve,
    plot_probability_distribution,
    plot_training_summary,
    generate_all_plots
)

__all__ = [
    # Core PU Learning
    'PUBaggingClassifier',
    'train_pu_bagging',
    # Calibration
    'ProbabilityCalibrator',
    'calibrate_pu_model',
    'compute_calibration_metrics',
    'plot_calibration_curve',
    'generate_calibration_report',
    # Data Loading
    'load_training_data',
    'split_positive_unlabeled',
    'prepare_training_data',
    'get_feature_names',
    'FEATURE_COLUMNS',
    # Training
    'PUTrainer',
    'train_pu_model',
    # Prediction
    'PUPredictor',
    'load_and_predict',
    # Evaluation
    'recall_at_positive',
    'precision_at_k',
    'compute_pu_metrics',
    'generate_evaluation_report',
    # Visualization
    'plot_feature_importance',
    'plot_calibration_curve',
    'plot_probability_distribution',
    'plot_training_summary',
    'generate_all_plots',
]
