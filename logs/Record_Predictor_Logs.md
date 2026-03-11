# Record Predictor Development Logs

**Module**: 16S Predictor (record_predictor.py)
**Status**: Production Ready

---

## 1. Version History

| Version | Date | Major Updates |
|---------|------|---------------|
| v5.1 | 2025-01-15 | Fuzzy matching (clean taxonomy suffixes like `_D_776786`) |
| v5.0 | 2025-01-14 | Function hierarchy handling (Parent/Child, probability propagation) |
| v2.4 | 2025-01-08 | Match Records optimization (Top 5, Adjusted Score) |
| v2.3 | 2025-01-08 | Contributor List added |
| v2.2 | 2025-01-08 | Probability algorithm refactored (Bottleneck Effect) |
| v2.1 | 2025-01-08 | Probability feature added |
| v2.0 | 2026-01-07 | Host-Context & Evidence-Level Integration |

---

## 2. Core Features

### 2.1 Host-Context Scoring

Multi-level host matching based on host taxonomy (Order, Family, Genus, Species):

| Match Level | Weight | Example |
|-------------|--------|---------|
| Species | 1.5 | User: *Apis mellifera*, DB: *Apis mellifera* |
| Genus | 1.3 | User: *Apis mellifera*, DB: *Apis* sp. |
| Family | 1.2 | User: *Apis mellifera* (Apidae), DB: Apidae |
| Order | 1.1 | User: *Apis mellifera* (Hymenoptera), DB: Hymenoptera |
| General | 1.0 | DB: host = "General" |
| Mismatch | 0.8 | User: *Apis mellifera*, DB: *Drosophila* |

### 2.2 Evidence-Level Integration

Literature quality weighting based on evidence level:

| Level | Weight | Composition |
|-------|--------|-------------|
| 5 | 1.5× | Symbiont + Genome + Top Journal |
| 4 | 1.3× | Symbiont + Genome |
| 3 | 1.15× | Symbiont + Top Journal |
| 2 | 1.0× | Symbiont only |
| 1 | 0.8× | Low confidence |

### 2.3 Bottleneck Effect

Conservative probability estimation where any短板 limits final probability:

```python
Bottleneck = min(Confidence_Factor, Host_Factor, Evidence_Factor)
Probability = Base_Prob × Bottleneck × Taxa_Factor
Maximum: 0.95
```

---

## 3. Scoring Formula

### Current Version (v2.0+)

```
Final_Score = Base_Score × Host_Match_Weight × Evidence_Weight

Where:
  Base_Score = Taxon_Match_Weight × log10(RA% + 1) × 100
  Host_Match_Weight = 0.8 ~ 1.5
  Evidence_Weight = 0.8 ~ 1.5
```

### Examples

**High-quality match**:
- OTU: *Buchnera aphidicola*, RA = 10%
- Host: *Acyrthosiphon pisum*
- Evidence Level: 5
- Final = 1.0 × log10(11) × 100 × 1.5 × 1.5 = 234.2

**Low-quality match**:
- OTU: *Serratia* sp., RA = 2%
- Host: *Apis mellifera* (mismatch)
- Evidence Level: 2
- Final = 0.6 × log10(3) × 100 × 0.8 × 1.0 = 23.0

---

## 4. Output Format

### Functions Table

| Column | Description |
|--------|-------------|
| Function | Predicted function category |
| Final_Score_Sum | Total integrated score |
| Total_RA_Pct | Total relative abundance (%) |
| Mean_Host_Match | Average host match weight |
| Mean_Evidence_Weight | Average evidence weight |
| Taxa_Count | Number of contributing taxa |
| Dominant_Contributor | Primary contributor |

### Match Records Table

| Column | Description |
|--------|-------------|
| Symbiont_Taxon | Symbiont taxonomy |
| Predicted_Function | Predicted function |
| Final_Score | Final integrated score |
| Base_Score | Base score (only taxonomy + abundance) |
| Host_Match_Weight | Host match weight (0.8-1.5) |
| Host_Match_Level | Host match level |
| Evidence_Level | Evidence level (1-5) |
| Evidence_Weight | Evidence weight (0.8-1.5) |

---

## 5. Usage

### Basic Usage

```bash
python isympred/predictors/record_predictor.py \
    -i your_otu_table.tsv \
    -d isympred/database/symbiont_record/record_db.tsv \
    -o output_results.tsv
```

### With Host (Recommended)

```bash
python isympred/predictors/record_predictor.py \
    -i your_otu_table.tsv \
    -d isympred/database/symbiont_record/record_db.tsv \
    -o output_results.tsv \
    --host "Apis mellifera"
```

---

## 6. Input Format

### OTU Table (TSV)

```
Taxon	Abundance
d__Bacteria; p__Pseudomonadota; c__Gammaproteobacteria; o__Enterobacterales; f__Enterobacteriaceae; g__Buchnera; s__Buchnera aphidicola	15000
d__Bacteria; p__Pseudomonadota; c__Gammaproteobacteria; o__Enterobacterales; f__Enterobacteriaceae; g__Serratia; s__Serratia symbiotica	8500
```

---

## 7. Key Implementations

### Host Taxonomy Query (ete3)

Uses `ete3` NCBITaxa for online NCBI Taxonomy queries:

```python
from ete3 import NCBITaxa

ncbi = NCBITaxa()
lineage = ncbi.get_lineage(taxid)
ranks = ncbi.get_rank(lineage)
# Returns: {order, family, genus, species}
```

### Database Fields Required

- `taxonomy`: QIIME2 format taxonomy string
- `host`: Host species name
- `function`: Function tag
- `host_order`: Host order (optional)
- `host_family`: Host family (optional)
- `evidence_level`: Evidence level 1-5 (optional)

---

## 8. Troubleshooting

### Q: Why scores lower after specifying host?

**A**: Normal. Host matching reduces mismatched records (×0.8) and increases matched records (×1.1-1.5). Overall may decrease but **predictions are more accurate**.

### Q: Host name not found?

**A**:
1. Use standard Latin name (e.g., "Apis mellifera" not "honeybee")
2. Check if host is within Insecta
3. Program warns and continues without host scoring

### Q: How to interpret confidence?

**High confidence**:
- Final_Score_Sum > 200
- Mean_Host_Match > 1.2
- Evidence_Level ≥ 4

**Low confidence**:
- Final_Score_Sum < 100
- Mean_Host_Match < 1.0 (mismatch)
- Evidence_Level = 1

---

## 9. Migration Guide

### From v1.0 to v2.0

**Step 1: Update database**
```bash
python isympred/database/format_database_record.py \
    -i raw_symbiont_record.tsv \
    -o record_db.tsv
```

**Step 2: Update command**
```bash
# Old (still works)
python record_predictor.py -i otu.tsv -d record_db.tsv -o output.tsv

# New (recommended)
python record_predictor.py -i otu.tsv -d record_db.tsv -o output.tsv \
    --host "Apis mellifera"
```

---

## 10. Backward Compatibility

- ✅ Compatible with old database format (uses defaults for missing fields)
- ✅ `--host` parameter optional
- ✅ Output format extended (new columns, core columns unchanged)

---

**Last Updated**: 2025-01-15
