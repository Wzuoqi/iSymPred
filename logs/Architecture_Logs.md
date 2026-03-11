# Architecture & Design Overview

**Project**: iSymPred (Insect Symbiont Predictor)
**Version**: v0.1.0 (Alpha)

---

## 1. Core Concept

> **基于宿主-共生菌特异性关系，整合分类学、宿主上下文和证据质量，实现高精度的昆虫共生菌功能预测**

### Scientific Innovation

| Traditional Tools (FAPROTAX, PICRUSt2) | iSymPred |
|----------------------------------------|----------|
| Microbiology taxonomy only | Taxonomy + Host Context + Evidence |
| Ignore host specificity | Host-specific predictions |
| Generalized predictions | Precise functional annotation |

---

## 2. Three Design Pillars

### 2.1 Host-Context Awareness
- **Problem**: Same microbe has different functions in different hosts
  - Example: *Wolbachia* causes cytoplasmic incompatibility in mosquitoes, provides nutrition in aphids
- **Solution**: Multi-level host matching (Species > Genus > Family > Order > General)

### 2.2 Evidence-Level Stratification
- **Problem**: Literature quality varies
- **Solution**: 5-level evidence system

| Level | Weight | Description |
|-------|--------|-------------|
| 5 | 1.5× | Symbiont + Genome + Top Journal |
| 4 | 1.3× | Symbiont + Genome |
| 3 | 1.15× | Symbiont + Top Journal |
| 2 | 1.0× | Symbiont only (baseline) |
| 1 | 0.8× | Low confidence / preliminary |

### 2.3 Conservative Prediction (Bottleneck Effect)
- **Problem**: Over-prediction causes false positives
- **Solution**: Bottleneck Effect
```python
Probability = Base_Prob × min(Confidence, Host_Match, Evidence) × Taxa_Factor
```
- Maximum: 0.95 (5% uncertainty reserved)

---

## 3. Algorithm Workflow

```
INPUT
├── OTU abundance table (16S amplicon data)
├── Host Latin name (e.g., "Leptinotarsa decemlineata")
└── Symbiont database (record_db.tsv)
        ↓
STEP 1: Host Taxonomy Query (ete3/NCBI)
        ↓
STEP 2: Taxonomic Matching
        ├── Species-level: weight 1.0
        └── Genus-level: weight 0.6
        ↓
STEP 3: Host Matching Scoring
        ├── Species match: 1.5
        ├── Genus match: 1.3
        ├── Family match: 1.2
        ├── Order match: 1.1
        ├── General: 1.0
        └── Mismatch: 0.8
        ↓
STEP 4: Integrated Scoring
        Base_Score × Host_Weight × Evidence_Weight
        ↓
STEP 5: Probability Estimation
        Sigmoid + Bottleneck Effect
        ↓
OUTPUT (3 Tables)
├── Functions Table (functional summary)
├── Match Records (matching details)
└── Feature Matrix (ML-ready, 13 features)
```

---

## 4. Key Technical Features

### Multi-Level Matching Strategy

| Match Level | Weight | Example |
|-------------|--------|---------|
| Species | 1.0 | *Buchnera aphidicola* |
| Genus | 0.6 | *Buchnera* (sp.) |
| Host-Species | 1.5 | Same host species |
| Host-Genre | 1.3 | Same host genus |
| Host-Family | 1.2 | Same host family |
| General | 1.0 | General host |

### Feature Matrix Design (v4.6)

**13 Core Features** (Taxon-Function pair level)

| Category | Feature | Biological Meaning |
|----------|---------|-------------------|
| **Abundance** | Relative_Abundance_Pct | Microbe abundance |
| | Log_Abundance | Linearized abundance |
| **Taxonomy** | Match_Level_Score | Taxonomy match confidence |
| **Host** | Host_Match_Weight_Max | Best host match (0.8-1.5) |
| | Host_Match_Weight_Mean | Average host match |
| **Evidence** | Evidence_Level_Max | Max evidence level (1-5) |
| | Evidence_Level_Mean | Average evidence level |
| **Quality** | Bottleneck_Score | Bottleneck effect score |
| | Adjusted_Score_Max | Integrated quality score |
| **Support** | DB_Record_Count | Database record count |
| | Function_Support_Count | Supporting taxa count |
| **Ranking** | Rank_By_Abundance | Abundance rank |
| **Distance** | Taxonomic_Distance_Min | Host evolutionary distance |

---

## 5. Database Design

### Core Data Structure

```
record_db.tsv (Symbiont Function Database)
├── taxonomy          : Microbe taxonomy (g__Genus;s__Species)
├── function          : Function tag (e.g., "nitrogen fixation")
├── host              : Host species (e.g., "Apis mellifera")
├── host_order        : Host order (e.g., "Hymenoptera")
├── host_family       : Host family (e.g., "Apidae")
├── evidence_level    : Evidence level (1-5)
├── description       : Function description
└── evidence          : Literature source
```

---

## 6. Comparison with Existing Tools

| Feature | FAPROTAX | PICRUSt2 | **iSymPred** |
|---------|----------|----------|--------------|
| Input | 16S OTU | 16S OTU | 16S OTU + Host |
| Basis | Taxonomy | Genome inference | Taxonomy + Host + Evidence |
| Host Specificity | ❌ | ❌ | ✅ Multi-level |
| Evidence Stratification | ❌ | ❌ | ✅ 5-level |
| Probability Output | ❌ | ❌ | ✅ Conservative |
| ML-Ready | ❌ | ❌ | ✅ 13-feature matrix |
| Target | Environment | Human microbiome | **Insect symbionts** |

---

## 7. Technology Stack

```python
# Data Processing
pandas >= 1.3.0
numpy >= 1.21.0

# Bioinformatics
biopython >= 1.79
ete3 >= 3.1.2

# CLI
click >= 8.0.0

# Optional
biom-format >= 2.1.10
diamond (external)
```

---

## 8. Software Architecture

```
iSymPred/
├── isympred/
│   ├── cli.py                    # CLI entry point
│   ├── config.py                 # Configuration
│   ├── database/
│   │   ├── builder.py            # Database builder
│   │   ├── query.py              # Database query
│   │   └── symbiont_record/      # Symbiont database
│   ├── predictors/
│   │   ├── record_predictor.py  # 16S predictor (core)
│   │   └── meta_predictor.py    # Metagenomic predictor
│   ├── ml/
│   │   ├── pu_learning.py       # PU Learning algorithm
│   │   ├── trainer.py            # Training entry
│   │   └── predictor.py          # Prediction entry
│   └── utils/
│       ├── io.py                 # File I/O
│       ├── taxonomy.py           # Taxonomy standardization
│       └── host_query.py         # Host query utility
├── tests/                        # Unit tests
└── setup.py                      # Installation
```

---

## 9. Quick Start

### Installation

```bash
git clone https://github.com/yourusername/iSymPred.git
cd iSymPred
pip install -e .
```

### Run Prediction

```bash
isympred predict-16s \
    -i examples/demo_otu.txt \
    -d isympred/database/symbiont_record/record_db.tsv \
    -o output_results.tsv \
    --host "Leptinotarsa decemlineata"
```

### Output Files

- `output_results_functions.tsv` - Functional summary
- `output_results_match_records.tsv` - Matching details
- `output_results_feature_matrix.tsv` - Feature matrix (ML-ready)

---

## 10. Performance Metrics

| Data Size | OTUs | Time | Memory |
|-----------|------|------|--------|
| Small | <100 | <5s | <100MB |
| Medium | 100-1000 | <30s | <500MB |
| Large | >1000 | <2min | <1GB |

---

## 11. Future Directions

### Short-term (3-6 months)
- [ ] Expand database (500+ records)
- [ ] Train random forest classifier
- [ ] Web interface (Flask/Django)
- [ ] BIOM format support

### Medium-term (6-12 months)
- [ ] Metagenomic module (DIAMOND + KEGG)
- [ ] Functional hierarchy aggregation
- [ ] Visualization module
- [ ] Publish to Bioconda

### Long-term (1-2 years)
- [ ] Deep learning model (Transformer)
- [ ] Multi-omics integration
- [ ] Experimental validation
- [ ] Publish paper

---

**Document Version**: v1.0
**Last Updated**: 2026-01-12
