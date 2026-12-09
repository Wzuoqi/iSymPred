# iSymPred - Insect Symbiont Predictor

**iSymPred** (Insect Symbiont Predictor) is a bioinformatics CLI tool for predicting insect symbiont functions from 16S amplicon or metagenomic data.

## Project Goals

- **Core Function**: Predict symbiont functions based on 16S amplicon data or metagenomic data
- **Innovation**: Host-context aware predictions (unlike FAPROTAX which ignores host specificity)
- **Evidence Stratification**: 5-level evidence system based on literature quality
- **Conservative Prediction**: Bottleneck effect to avoid false positives

## Architecture

```
cli.py (Click commands)
    │
    ├── predictors/
    │   ├── record_predictor.py    # 16S predictor (core)
    │   ├── meta_predictor.py     # Metagenomic predictor
    │   └── ml/                   # PU Learning module
    │
    ├── database/
    │   ├── query.py              # Database lookup
    │   └── symbiont_record/      # record_db.tsv
    │
    └── utils/
        ├── io.py                  # File I/O
        ├── taxonomy.py           # Taxonomy standardization
        └── host_query.py         # Host query (ete3)
```

## Quick Start

### 1. Install

```bash
cd /data/home/wangzuoqi/01_project/05_iSymPred/iSymPred
pip install -e .
```

### 2. Run 16S Prediction

```bash
isympred predict-16s \
    -i tests/data/test_data.tsv \
    -d isympred/database/symbiont_record/record_db.tsv \
    -o tmp/output.tsv \
    --host "Drosophila melanogaster"
```

### 3. Train PU Learning Model

```bash
isympred train-pu \
    -i data/build/ml/combined/merged_training_data.tsv \
    -o data/build/ml/models/ \
    --n-estimators 100
```

### 4. Predict with Trained Model

```bash
isympred predict-pu \
    -i new_sample.tsv \
    -o predictions.tsv \
    -m data/build/ml/models/
```

## Key Features

| Feature | Description |
|---------|-------------|
| Host-Context Awareness | Multi-level host matching (Species > Genus > Family > Order > General) |
| Evidence Stratification | 5-level evidence system (1-5) |
| Bottleneck Effect | Conservative probability estimation |
| 13-Feature Matrix | ML-ready feature vectors |
| PU Learning | Handles partially labeled data |

## Documentation Index

| Document | Description |
|----------|-------------|
| [logs/Architecture_Logs.md](logs/Architecture_Logs.md) | System design and overview |
| [logs/Record_Predictor_Logs.md](logs/Record_Predictor_Logs.md) | 16S predictor usage and logs |
| [logs/Feature_Matrix_Logs.md](logs/Feature_Matrix_Logs.md) | Feature matrix design |
| [logs/Host_Taxonomy_Logs.md](logs/Host_Taxonomy_Logs.md) | Host taxonomy (ete3) |
| [logs/ML_Training_Logs.md](logs/ML_Training_Logs.md) | PU Learning training |
| [logs/Version_History.md](logs/Version_History.md) | Version history |

## Testing

```bash
# Run all tests
pytest tests/ -v

# Run specific test
pytest tests/test_record.py -v
```

## Requirements

- Python >= 3.8
- pandas, numpy, biopython, click, ete3

---

**Version**: 0.1.0 (Alpha)

<!-- worktree-check: 本行为 2026-12-09 在 Git-修正 worktree 的演示修改，验证改动落在 midjuly/Git-修正 分支而非 main -->

