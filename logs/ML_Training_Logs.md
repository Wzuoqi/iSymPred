# ML Training Module Logs

**Module**: Machine Learning Training (PU Learning)
**Status**: In Development

---

## 1. Overview

The ML module implements **PU Learning (Positive-Unlabeled Learning)** for symbiont function prediction, specifically designed for partially labeled data where only positive examples are confirmed.

---

## 2. Problem Definition

### Data Nature

Our annotation data is **partially confirmed**:

```
Sample SRR123456 detected symbionts: A, B, C, D
Literature verified: Symbiont A has plastic degradation function

Annotation:
  - A + plastic_degradation = 1 (Positive, experimentally confirmed)
  - B + ? = ? (Unlabeled, not verified)
  - C + ? = ? (Unlabeled, not verified)
  - D + ? = ? (Unlabeled, not verified)
```

### Why Not Traditional Classification?

| Traditional Assumption | Reality |
|----------------------|---------|
| Label = 1 → Positive | Correct |
| Label = 0 → Negative | **Wrong!** Should be Unlabeled |

**Consequences**:
- Model learns "unannotated = no function"
- Severely underestimates true positive rate
- Misses many potentially key symbionts

---

## 3. Solution: PU Bagging

### Algorithm

```
Input:
  P = {(x_i, 1)} : Confirmed positives (from literature)
  U = {(x_j, ?)} : Unlabeled samples
  T = 100        : Bagging iterations

Procedure:
  for t = 1 to T:
    N_t = RandomSample(U, k)  # Sample from unlabeled
    D_t = P ∪ {(x, 0) for x in N_t}  # P as positive, N_t as negative
    model_t = RandomForest.fit(D_t)  # Train classifier

  f(x) = (1/T) × Σ model_t.predict_proba(x)  # Ensemble prediction
```

### Key Components

1. **Bagging**: Multiple sampling reduces noise from incorrectly labeled negatives
2. **Probability Calibration**: Platt Scaling or Isotonic Regression
3. **Class Prior Estimation**: Estimate π = P(Y=1 | U)

---

## 4. Module Structure

```
isympred/ml/
├── __init__.py
├── pu_learning.py          # PU Bagging core algorithm
├── feature_builder.py      # Feature construction
├── trainer.py              # Training entry point
├── predictor.py            # Prediction entry point
├── evaluator.py            # PU-specific evaluation metrics
├── calibration.py          # Probability calibration
├── data_loader.py          # Data loading utilities
├── merge_and_label.py      # Label merging
├── preprocess_samples.py   # Sample preprocessing
├── extract_features.py     # Feature extraction
├── visualization.py        # Visualization utilities
└── models/
    └── random_forest.py    # Random Forest wrapper
```

---

## 5. CLI Commands

### Training

```bash
isympred train-pu \
    --input data/ml_training/processed/merged_training_data.tsv \
    --output data/ml_training/models/ \
    --n-estimators 100 \
    --val-ratio 0.2 \
    --seed 42
```

### Prediction

```bash
isympred predict-pu \
    --input new_sample.tsv \
    --output predictions.tsv \
    --model-dir data/ml_training/models/ \
    --threshold 0.5 \
    --no-calibrate
```

---

## 6. PU Learning Evaluation Metrics

### Recommended Metrics

| Metric | Description |
|--------|-------------|
| Recall@P | Recall on known positives |
| Precision@k | Precision at top-k predictions |
| PU-AUC | Modified AUC considering hidden positives in U |
| Ranking Loss | Whether positives rank higher than U |

### Evaluation Methods

1. **Hold-out Positive Validation**
   - Split P into P_train (80%) and P_val (20%)
   - Train on P_train + U, evaluate on P_val

2. **Cross-Study Validation**
   - Split by SRA sample (not random)
   - Test generalization across studies

3. **Biological Validation**
   - Select high-confidence predictions (prob > 0.8)
   - Verify with independent literature
   - Calculate "literature verification rate"

---

## 7. Output Format

### Prediction Results

```tsv
Taxon        Function_Tag         PU_Probability  Confidence_Level  Evidence_Support
Buchnera     amino_acid_provision 0.92            High              Literature+DB
Wolbachia    cytoplasmic_incompatibility 0.78   Medium            DB_only
Serratia     plastic_degradation   0.65            Medium            Novel
Lactobacillus nutrient_provision  0.35            Low               Weak
```

### Model Report

```
=== PU Learning Model Report ===

Data Summary:
  - Positive samples (P): 156
  - Unlabeled samples (U): 12,450
  - Estimated class prior (π): 0.08 ± 0.02

Model Performance:
  - Recall@P (validation): 0.89 ± 0.05
  - Precision@100: 0.72
  - PU-AUC: 0.85

Feature Importance (Top 5):
  1. Evidence_Level_Max: 0.23
  2. Host_Match_Weight_Max: 0.18
  3. DB_Literature_Count: 0.15
  4. CLR_Abundance: 0.12
  5. Match_Level_Score: 0.09
```

---

## 8. Recommended Parameters

```python
PU_CONFIG = {
    # PU Bagging
    'n_estimators': 100,
    'sampling_ratio': 1.0,

    # Random Forest
    'rf_n_estimators': 200,
    'rf_max_depth': 10,
    'rf_min_samples_leaf': 2,

    # Calibration
    'calibration_method': 'isotonic',
    'calibration_cv': 5,

    # Validation
    'validation_split': 0.2,
    'random_state': 42
}
```

---

## 9. Addressing Reviewer Concerns

### Q: Why not use traditional classification?

**A**: Our annotation data is inherently PU data. Traditional classification assumes unlabeled = negative, which is biologically incorrect. PU Learning specifically handles this "partially confirmed" data characteristic.

### Q: How to ensure prediction reliability?

**A**:
1. Probability calibration ensures output reflects true confidence
2. Class prior estimation quantifies data characteristics
3. Bagging ensemble reduces single-sampling bias
4. Biological validation with independent literature

### Q: Is data volume sufficient?

**A**:
1. PU Bagging effectively uses limited positives through multiple sampling
2. Random Forest has natural regularization for small samples
3. We report confidence intervals and cross-validation results
4. Class prior estimation quantifies data sparsity

---

## 10. References

1. Elkan, C., & Noto, K. (2008). Learning classifiers from only positive and unlabeled data. KDD.
2. Mordelet, F., & Vert, J. P. (2014). A bagging SVM to learn from positive and unlabeled examples. Pattern Recognition Letters.
3. Bekker, J., & Davis, J. (2020). Learning from positive and unlabeled data: A survey. Machine Learning.

---

**Last Updated**: 2025-01-15
