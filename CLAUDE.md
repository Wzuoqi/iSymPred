# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

**iSymPred** (Insect Symbiont Predictor) is a bioinformatics CLI tool that predicts insect symbiont functions from 16S amplicon or metagenomic data. Similar to FAPROTAX but with enhanced host context awareness.

## Common Commands

```bash
# Install in development mode
pip install -e .

# Run tests
pytest tests/ -v

# Run a single test
pytest tests/test_name.py::test_function_name -v

# Format code
black isympred/

# Check style
flake8 isympred/ --max-line-length=100
```

## CLI Commands

- `isympred build-db` - Build internal database from assets/
- `isympred predict-16s` - Predict from 16S amplicon data
- `isympred predict-meta` - Predict from metagenomic data
- `isympred train-pu` - Train PU Learning model
- `isympred predict-pu` - Make predictions with trained model

## Architecture

```
cli.py (Click commands)
    └── predictors/ (s16_predictor.py, meta_predictor.py, record_predictor.py)
            └── database/ (query.py for database lookups)
            └── ml/ (PU Learning: pu_learning.py, trainer.py, predictor.py)
    └── utils/ (io.py, taxonomy.py, host_query.py)
```

## Key Modules

- **predictors/record_predictor.py** - Main 16S predictor with host-aware matching
- **database/query.py** - Database lookup with 3-tier matching (exact → genus-level → general)
- **ml/pu_learning.py** - PU (Positive-Unlabeled) bagging implementation for ML predictions

## Data Locations

- **Reference data**: `assets/` (raw Excel/FASTA files)
- **Databases**: `isympred/database/symbiont_record/record_db.tsv`
- **Host taxonomy**: `isympred/database/host_taxonomy/insect_taxonomy.db`
- **Test data**: `tests/data/`
- **Temp output**: `tmp/`

## 16S Matching Logic

Priority: exact match (Genus+Species+Host) → genus-level (Genus+Host) → general (Genus+Host="General")
