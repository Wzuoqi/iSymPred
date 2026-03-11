# Feature Matrix Development Logs

**Module**: Feature Matrix for Machine Learning
**Status**: Production Ready

---

## 1. Version History

| Version | Date | Major Updates |
|---------|------|---------------|
| v4.6 | 2025-01-13 | Shannon Index added |
| v4.5 | 2025-01-13 | DOI deduplication |
| v4.4 | 2025-01-13 | Streamlined features (8 core) |
| v4.3 | 2025-01-12 | Taxon-Function deduplication |
| v4.1 | 2025-01-08 | Bottleneck Score update |
| v4.0 | 2025-01-08 | Feature matrix redesign |
| v3.0 | - | Original version (64 features) |

---

## 2. Design Evolution

### v3.0 → v4.0 (Major Redesign)

**User Request**: "64 features too many for small sample training. Keep biologically meaningful features only. Output should be Taxon-Function pair level, not Taxon aggregate."

| Metric | v3.0 | v4.0 | Change |
|--------|------|------|--------|
| Feature Count | 64 | 12 | ↓ 81% |
| Output Granularity | Taxon | Taxon-Function | ✅ |
| Training Samples | 55 | 223 | ↑ 305% |
| Overfitting Risk | High | Low | ✅ |

### v4.x Updates

- **v4.3**: Taxon-Function deduplication (51.7% → 0% redundancy)
- **v4.4**: Streamlined to 8 core features
- **v4.5**: DOI deduplication
- **v4.6**: Shannon Index added

---

## 3. Current Features (v4.6)

### 12 Core Features

| Category | Feature | Description |
|----------|---------|-------------|
| **Abundance** | Relative_Abundance_Pct | Relative abundance percentage |
| | Log_Abundance | Log-transformed abundance |
| **Taxonomy** | Match_Level_Score | Taxonomy match confidence (Species=1.0, Genus=0.6) |
| | Is_Known_Symbiont | Known symbiont genus marker (0/1) |
| **Host Context** | Host_Match_Weight | Host match weight (0.8-1.5) |
| | Host_Match_Level | Host match level (Species/Genus/Family/Order/General/Mismatch) |
| **Evidence** | Evidence_Level | Evidence level (1-5) |
| | Has_Genome_Data | Genome data availability (0/1) |
| **Confidence** | Function_Probability | Function existence probability (0-1) |
| | Adjusted_Score | Integrated quality score |
| **Support** | Function_Support_Count | Taxa count supporting this function |
| **Ranking** | Rank_By_Abundance | Abundance rank |

---

## 4. Output Format

### File Structure

```
output_feature_matrix.tsv
├── Columns: 14 (2 identifiers + 12 features)
├── Rows: 223 (Taxon-Function pairs)
├── Unique taxa: 55
└── Unique functions: 31
```

### Example

```tsv
Taxon                    Function                      Relative_Abundance_Pct  Match_Level_Score  Host_Match_Weight  Evidence_Level
Buchnera aphidicola      amino acid provision          5.2                    1.0                1.5                5
Wolbachia (sp.)          cytoplasmic incompatibility   1.124                  0.6                1.3                5
Lactococcus lactis       pesticide metabolization      3.988                  1.0                1.1                3
```

---

## 5. Usage

### Generate Feature Matrix

```bash
python isympred/predictors/record_predictor.py \
    -i your_otu_table.tsv \
    -d isympred/database/symbiont_record/record_db.tsv \
    -o output/results.tsv \
    --host "Your Host Species"
```

### Use for ML Training

```python
import pandas as pd
from sklearn.ensemble import RandomForestClassifier

# Load feature matrix
features = pd.read_csv('output_results_feature_matrix.tsv', sep='\t')

# Prepare features
X = features[['Relative_Abundance_Pct', 'Log_Abundance',
              'Match_Level_Score', 'Is_Known_Symbiont',
              'Host_Match_Weight', 'Evidence_Level',
              'Function_Probability', 'Adjusted_Score',
              'Function_Support_Count', 'Rank_By_Abundance']]

# One-hot encode categorical variables
X = pd.get_dummies(X, columns=['Host_Match_Level'])

# Add labels (manually annotated)
y = features['Is_Key_Function']

# Train model (small sample parameters)
rf = RandomForestClassifier(
    n_estimators=50,
    max_depth=5,
    min_samples_split=5,
    class_weight='balanced',
    random_state=42
)
rf.fit(X_train, y_train)
```

---

## 6. Small Sample Training Guidelines

### Sample Size Requirements

- **Minimum**: 60-120 annotated Taxon-Function pairs
- **Recommended**: 150-300 pairs
- **Ideal**: >300 pairs

### Recommended Parameters

```python
RandomForestClassifier(
    n_estimators=50,        # Fewer trees (avoid overfitting)
    max_depth=5,            # Limit depth
    min_samples_split=5,    # Minimum split samples
    min_samples_leaf=2,     # Minimum leaf samples
    class_weight='balanced',
    random_state=42
)
```

### Annotation Strategy

1. **Prioritize**:
   - Classic functions of known symbionts
   - Primary functions of high-abundance taxa
   - High Adjusted_Score pairs

2. **Sources**:
   - Published literature
   - Expert knowledge
   - Database records

3. **Quality Control**:
   - Annotations for same Taxon should be consistent
   - Key annotations need expert review
   - Regular validation and updates

---

## 7. Expected Feature Importance

Based on biological knowledge:

1. **Function_Probability** - Model's overall confidence
2. **Adjusted_Score** - Integrated quality score
3. **Host_Match_Weight** - Host specificity
4. **Relative_Abundance_Pct** - Ecological importance
5. **Is_Known_Symbiont** - Prior knowledge

---

## 8. Performance

| Metric | Value |
|--------|-------|
| Processing Speed | <2s (55 taxa, 223 pairs) |
| Memory Usage | ~80MB |
| Scalability | Linear O(n) |

---

## 9. Deduplication Results (v4.3)

- **Data Redundancy**: 0% (reduced from 51.7%)
- **Matrix Rows**: Reduced 51.7% (224 → 108)
- **Unique Taxon-Function Pairs**: Maintained 100% (107 pairs)

---

**Last Updated**: 2025-01-13
