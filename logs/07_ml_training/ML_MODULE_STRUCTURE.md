# ML Module File Structure

**Date**: 2025-01-15
**Status**: Scaffolding Complete

## Directory Structure

```
iSymPred/
├── isympred/
│   └── ml/                          # Machine Learning Module
│       ├── __init__.py              # Module exports
│       ├── pu_learning.py           # PU Bagging core algorithm
│       ├── feature_builder.py       # Batch feature extraction
│       ├── data_loader.py           # Data loading and PU splitting
│       ├── trainer.py               # Model training pipeline
│       ├── predictor.py             # Prediction pipeline
│       ├── evaluator.py             # PU-specific evaluation metrics
│       ├── calibration.py           # Probability calibration
│       └── models/                  # Model implementations
│           ├── __init__.py
│           └── random_forest.py     # Random Forest for PU Learning
│
└── data/
    └── ml_training/                 # Training Data Directory
        ├── README.md                # Data format documentation
        ├── raw_samples/             # Input: SRA sample files (QIIME)
        ├── prior_labels/            # Input: Prior annotation TSV
        ├── processed/               # Intermediate: Feature matrices
        │   └── features/            # Per-sample features
        └── models/                  # Output: Trained models
```

## Module Responsibilities

| File | Purpose | Key Functions |
|------|---------|---------------|
| `pu_learning.py` | PU Bagging algorithm | `PUBaggingClassifier.fit()`, `.predict_proba()` |
| `feature_builder.py` | Batch feature extraction | `process_sample()`, `merge_features()` |
| `data_loader.py` | Data loading & splitting | `load_prior_labels()`, `split_positive_unlabeled()` |
| `trainer.py` | Training pipeline | `train_pu_model()`, `save_model()` |
| `predictor.py` | Prediction pipeline | `load_model()`, `predict()` |
| `evaluator.py` | PU evaluation metrics | `recall_at_positive()`, `pu_auc_score()` |
| `calibration.py` | Probability calibration | `calibrate_isotonic()`, `plot_calibration_curve()` |

## Implementation Priority

1. **Phase 1**: `pu_learning.py` - Core PU Bagging algorithm
2. **Phase 2**: `feature_builder.py`, `data_loader.py` - Data pipeline
3. **Phase 3**: `trainer.py`, `predictor.py` - Training & prediction
4. **Phase 4**: `evaluator.py`, `calibration.py` - Evaluation & calibration

## Dependencies

```txt
# requirements-ml.txt
scikit-learn>=1.0.0
joblib>=1.1.0
numpy>=1.21.0
pandas>=1.3.0
```

## Next Steps

1. Implement `PUBaggingClassifier` in `pu_learning.py`
2. Implement feature extraction pipeline
3. Add CLI commands to `cli.py`
4. Write unit tests
