# iSymPred Lab Scoreboard

Generated: 2026-12-09T08:26:39Z | Protocol: `doi_blocked_v1` | split_hash: `sha256:ca8182f7985c29f9a81a57ad357dea4e02b8ba9d3e49de6aeefe5569031e0638`

Mean ± std over folds. `Row Pos Cov` = share of positives that received any score (the ceiling for row-level recall). Unserved cells rank tied-last.

## Primary Table

| Method | Kind | Leakage | Row AP | Row AUROC | Row Pos Cov | Sample AUROC | Sample AUPRC | Sample R@5 | No-Top5 Sample AUPRC |
|--------|--------|--------|--------|--------|--------|--------|--------|--------|--------|
| `pu_pretrained` | baseline | LEAKED | 0.046±0.028 | 0.666±0.040 | 0.333±0.081 | 0.680±0.055 | 0.121±0.039 | 0.320±0.134 | 0.112±0.043 |
| `pu_retrained` | baseline | CLEAN | 0.035±0.036 | 0.666±0.040 | 0.333±0.081 | 0.696±0.073 | 0.115±0.052 | 0.347±0.146 | 0.089±0.025 |
| `record_predictor` | baseline | CLEAN | 0.037±0.016 | 0.666±0.040 | 0.333±0.081 | 0.696±0.070 | 0.126±0.043 | 0.417±0.139 | 0.121±0.081 |
| `record_probabilistic` | baseline | CLEAN | 0.006±0.003 | 0.774±0.065 | 0.552±0.130 | 0.620±0.016 | 0.051±0.016 | 0.216±0.068 | 0.051±0.020 |

## Per-Category Sample AUPRC (mean)

| Method | Defense | Nutrition | Other | Physiology | Unmapped |
|--------|-------|-------|-------|-------|-------|
| `pu_pretrained` | 0.206 | 0.087 | 0.023 | 0.222 | 0.093 |
| `pu_retrained` | 0.189 | 0.067 | 0.023 | 0.208 | 0.083 |
| `record_predictor` | 0.193 | 0.139 | 0.019 | 0.163 | 0.015 |
| `record_probabilistic` | 0.093 | 0.033 | 0.025 | 0.105 | 0.014 |

## Footnotes

1. `pu_pretrained`: trained on data containing every fold's test samples; shown as LEAKED reference only, excluded from best-baseline comparison
2. `record_predictor`: keep-top-5 records per taxon (record_predictor.py:1286) truncates well-studied genera
3. `record_probabilistic`: unmodified product code has a pre-existing defect (record_predictor_probabilistic.py:601-610): the per-function probability of the last taxon overwrites all others, so row-level scores are degenerate within a function
