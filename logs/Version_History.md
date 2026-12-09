# Version History

**Project**: iSymPred (Insect Symbiont Predictor)

---

## Record Predictor Versions

| Version | Date | Major Updates |
|---------|------|---------------|
| v5.1 | 2025-01-15 | Fuzzy matching (clean taxonomy suffixes like `_D_776786`) |
| v5.0 | 2025-01-14 | Function hierarchy handling (Parent/Child, probability propagation) |
| v2.4 | 2025-01-08 | Match Records optimization (Top 5, Adjusted Score) |
| v2.3 | 2025-01-08 | Contributor List added |
| v2.2 | 2025-01-08 | Probability algorithm refactored (Bottleneck Effect) |
| v2.1 | 2025-01-08 | Probability feature added |
| v2.0 | 2026-01-07 | Host-Context & Evidence-Level Integration |
| v1.0 | - | Initial version |

---

## Feature Matrix Versions

| Version | Date | Major Updates |
|---------|------|---------------|
| v4.6 | 2025-01-13 | Shannon Index added |
| v4.5 | 2025-01-13 | DOI deduplication |
| v4.4 | 2025-01-13 | Streamlined features (8 core) |
| v4.3 | 2025-01-12 | Taxon-Function deduplication |
| v4.1 | 2025-01-08 | Bottleneck Score update |
| v4.0 | 2025-01-08 | Feature matrix redesign (64 → 12 features) |
| v3.0 | - | Original version |

---

## Host Taxonomy Versions

| Version | Date | Major Updates |
|---------|------|---------------|
| v2.2 | 2026-01-08 | Migrated from SQLite to ete3 (NCBI Taxonomy) |
| v2.1 | - | Initial SQLite version |

---

## ML Training Versions

| Version | Date | Major Updates |
|---------|------|---------------|
| v2.0 | 2025-01-15 | PU Learning framework (current) |
| v1.0 | - | Initial proposal |

---

## Lab Framework Versions

| Version | Date | Major Updates |
|---------|------|---------------|
| v0.1 | 2026-12-09 | Top-level `lab/` created: candidate-algorithm laboratory (directory scaffold, direction registry, 7 status cards with pre-registered success/kill criteria; shared evaluation harness in progress) |

---

## Quick Reference

### Current Stable Versions

- **Record Predictor**: v5.1
- **Feature Matrix**: v4.6
- **Host Taxonomy**: v2.2
- **ML Training**: v2.0 (PU Learning)
- **Lab Framework**: v0.1

---

## Changelog Index

### Architecture & Design
- [Architecture_Logs.md](Architecture_Logs.md) - System design and overview

### Record Predictor
- [Record_Predictor_Logs.md](Record_Predictor_Logs.md) - Development logs

### Feature Matrix
- [Feature_Matrix_Logs.md](Feature_Matrix_Logs.md) - Development logs

### Host Taxonomy
- [Host_Taxonomy_Logs.md](Host_Taxonomy_Logs.md) - Development logs

### ML Training
- [ML_Training_Logs.md](ML_Training_Logs.md) - Development logs

### Lab Framework
- [../lab/README.md](../lab/README.md) - Candidate-algorithm laboratory (direction registry & scoreboard)

---

**Last Updated**: 2026-12-09
