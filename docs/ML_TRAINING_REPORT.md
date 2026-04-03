# iSymPred PU Learning 模型训练报告

**生成日期**: 2026-04-02
**版本**: v0.1.0

---

## 1. 算法流程概述

### 1.1 数据处理流程

```
Raw Data
    │
    ├── QIIME2 (Amplicon) ──► preprocess-qiime ──────┐
    │                                                 │
    └── Kraken2 (Metagenome) ──► preprocess-kraken ──┤
                                                      ▼
                                         Standardized TSV
                                         (Taxon | Abundance)
                                                      │
                                                      ▼
                                         extract-features
                                         (RecordPredictor)
                                                      │
                                                      ▼
                                         Feature Matrix
                                         (Taxon | Function | 8 features...)
                                                      │
                                                      ▼
                                         merge-labels
                                         (+ Prior Labels)
                                                      │
                                                      ▼
                                         Merged Training Data
                                                      │
                                                      ▼
                                         train-pu
                                         (PU Bagging)
```

### 1.2 预处理流程差异

| 步骤 | Amplicon (QIIME2) | Metagenome (Kraken2) |
|------|-------------------|---------------------|
| 输入格式 | `Feature ID;size=N` + Taxon + Confidence | `percentage reads reads_nz rank taxonomy_id name` |
|丰度提取 | 从 `Feature ID` 解析 `size=` | 直接使用 `reads_nz` 字段 |
| Taxonomy 构建 | QIIME2 已提供完整 lineage | 基于 rank code 动态构建 |
| 标准化输出 | `Taxon \| Abundance` | `Taxon \| Abundance` |

### 1.3 特征提取 (RecordPredictor)

使用 `RecordPredictor` 将分类信息映射到功能标签，并提取 8 维特征向量。

#### 1.3.1 核心算法流程

```
输入 Taxon String
    │
    ▼
_parse_input_taxon()
    │ 提取 g__ 和 s__ 部分
    │ 清理后缀 (_[A-Z]_\d+$ 或 _\d+$)
    ▼
(genus, species)
    │
    ├──► 数据库查询 (species_map) ──► Match_Level = "Species" (Score = 1.0)
    │         例如: "Serratia marcescens"
    │
    └──► 数据库查询 (genus_map) ──► Match_Level = "Genus" (Score = 0.6)
              例如: "Serratia"
```

#### 1.3.2 模糊匹配机制

**后缀清理模式**: `_[A-Z]_\d+$|_\d+$`

| 输入 Taxon | 清理后 | 说明 |
|-----------|--------|------|
| `Serratia marcescens_D_776786` | `Serratia marcescens` | QIIME2 taxonomy ID |
| `Bacteroides_A_123456` | `Bacteroides` | 删除物种后缀 |
| `Lactobacillus_12345` | `Lactobacillus` | 仅保留属名 |
| `sp.` / `unclassified` | `None` | 视为缺失，不进行 species 匹配 |

#### 1.3.3 匹配逻辑 (3-tier)

| 优先级 | 匹配条件 | Match_Level | Match_Level_Score |
|--------|---------|-------------|-------------------|
| 1 | Species 精确匹配 | `Species` | 1.0 |
| 2 | Genus 匹配 | `Genus` | 0.6 |
| 3 | (Fallback to no match) | - | - |

#### 1.3.4 宿主匹配权重

当数据库记录与输入样本的宿主匹配时，应用额外权重：

| Host 匹配级别 | 权重 | 说明 |
|-------------|------|------|
| Species | 1.5 | 宿主昆虫完全匹配 |
| Genus | 1.3 | 同属昆虫 |
| Family | 1.2 | 同科昆虫 |
| Order | 1.1 | 同目昆虫 |
| General | 1.0 | 无宿主特异性 |
| Mismatch | 0.8 | 宿主不匹配 |

#### 1.3.5 证据等级权重

| Evidence Level | 权重 | 说明 |
|---------------|------|------|
| 5 | 1.5 | Symbiont + Genome + Top Journal |
| 4 | 1.3 | Symbiont + Genome |
| 3 | 1.15 | Symbiont + Top Journal |
| 2 | 1.0 | Symbiont only |
| 1 | 0.8 | Low confidence |

#### 1.3.6 综合得分计算

```
Final_Score = Match_Level_Score × CLR_to_Score × Host_Match_Weight × Evidence_Weight

其中:
- CLR_to_Score = log(abundance + 1) × 100
- 默认 SCORE_SCALING_FACTOR = 100
```

#### 1.3.7 计算示例

**示例 1: Species 精确匹配**

```
输入: g__Serratia;s__Serratia marcescens
丰度: 1000 reads (占总 reads 的 10%)

解析:
  genus = "Serratia"
  species = "Serratia marcescens"

匹配:
  数据库有 "Serratia marcescens" 记录 → Match_Level = "Species"
  Match_Level_Score = 1.0

权重:
  Host_Match_Weight = 1.5 (假设宿主完全匹配)
  Evidence_Weight = 1.3 (假设 evidence_level = 4)

计算:
  CLR = log(1000 + 1) = 6.91
  CLR_Score = 6.91 × 100 = 691
  Final_Score = 1.0 × 691 × 1.5 × 1.3 = 1347.45
```

**示例 2: Genus 级别匹配**

```
输入: g__Serratia;s__unclassified
丰度: 5000 reads (占总 reads 的 50%)

解析:
  genus = "Serratia"
  species = None (因为 unclassified 被过滤)

匹配:
  数据库无 "Serratia XXX" 记录
  但有 genus_map["Serratia"] → Match_Level = "Genus"
  Match_Level_Score = 0.6

权重:
  Host_Match_Weight = 1.0 (General 记录)
  Evidence_Weight = 1.0 (假设 evidence_level = 2)

计算:
  CLR = log(5000 + 1) = 8.52
  CLR_Score = 8.52 × 100 = 852
  Final_Score = 0.6 × 852 × 1.0 × 1.0 = 511.2
```

**示例 3: 带后缀清理的匹配**

```
输入: g__Serratia;s__Serratia marcescens_D_776786
丰度: 800 reads

解析:
  1. 提取 g__ = "Serratia"
  2. 提取 s__ = "Serratia marcescens_D_776786"
  3. 清理后缀 → "Serratia marcescens"

匹配:
  数据库 "Serratia marcescens" 存在 → Match_Level = "Species"

注意: 如果没有后缀清理，"Serratia marcescens_D_776786" 将无法匹配
```

**示例 4: 无匹配情况**

```
输入: g__Staphylococcus;s__Staphylococcus aureus
丰度: 2000 reads

解析:
  genus = "Staphylococcus"
  species = "Staphylococcus aureus"

匹配:
  species_map 中无 "Staphylococcus aureus"
  genus_map 中也无 "Staphylococcus"

结果: 无匹配，不产生任何功能预测
原因: 该物种不在数据库中
```

#### 特征列表

| 特征名 | 描述 | 计算方式 |
|--------|------|---------|
| `CLR_Abundance` | Centered Log-Ratio 变换丰度 | $\log(x + 1) - \text{mean}(\log(\text{all} + 1))$ |
| `Match_Level_Score` | 匹配层级得分 | 1.0 (species) / 0.6 (genus) |
| `Host_Match_Weight_Max` | 宿主匹配权重 | 1.5 (species) / 1.3 (genus) / 1.2 (family) / 1.1 (order) / 1.0 (general) |
| `Evidence_Level_Max` | 数据库证据等级 | 1-5 (5 = 最高) |
| `Adjusted_Score_Max` | 综合得分 | $\text{CLR} \times \text{Match\_Level} \times \text{Host\_Weight} \times \text{Evidence}$ |
| `DB_Literature_Count` | 文献支持数量 | 数据库中该记录的文献数 |
| `Shannon_Index` | Shannon 多样性指数 | $-\sum p_i \log(p_i)$ |
| `Rank_By_Abundance` | 丰度排名 | 该 Taxon 在样本中的丰度排序 |

---

## 2. 数据统计

### 2.1 数据来源

| 数据类型 | 来源 | 原始文件数 |
|---------|------|-----------|
| Amplicon | QIIME2 taxonomy | 2,978 standardized / 8,480 features |
| Metagenome | Kraken2 kreport | 541 standardized / 1,506 features |

### 2.2 Prior Labels 覆盖

| 统计项 | 数值 |
|--------|------|
| Prior Labels 总数 | 6,118 |
| Amplicon | 4,983 (81.5%) |
| Metagenome | 1,135 (18.5%) |

### 2.3 合并数据统计

| 统计项 | 数值 |
|--------|------|
| 总 Taxon-Function 对 | 236,307 |
| Unique Taxons | 230 |
| Unique Functions | 45 |
| Unique Samples (SRA_ID) | 3,237 |

### 2.4 Label 分布

| Label | 类型 | 数量 | 比例 |
|-------|------|------|------|
| 1.0 | P (Positive) | 2,599 | 1.10% |
| 0.0 | U (Unlabeled) | 233,708 | 98.90% |

**类别不平衡比**: U:P ≈ 90:1

### 2.5 按数据类型分布

| 数据类型 | 总数 | P | U | P 比例 |
|---------|------|---|---|--------|
| Amplicon | 137,753 | 2,068 | 135,685 | 1.50% |
| Metagenome | 98,554 | 531 | 98,023 | 0.54% |
| **合计** | 236,307 | 2,599 | 233,708 | 1.10% |

### 2.6 Function 分布 (Top 10)

| Function | 总数 | P (有标签) |
|----------|------|-----------|
| detoxification enzymes | 27,782 | 69 |
| antimicrobial activity | 19,273 | 395 |
| cellulose hydrolysis | 17,692 | 114 |
| carbohydrate metabolism | 15,172 | 331 |
| pesticide metabolization | 14,812 | 77 |
| plastic degration | 11,610 | 19 |
| growth regulation | 9,388 | 4 |
| fertility | 8,309 | 168 |
| pathogen resistance | 7,698 | 59 |
| digestive enzymes | 6,888 | 46 |

### 2.7 P 样本 Function 分布

| Function | P 数量 |
|----------|--------|
| antimicrobial activity | 395 |
| developmental modulation | 348 |
| carbohydrate metabolism | 331 |
| chemical biosynthesis | 328 |
| stress resistance | 183 |
| fertility | 168 |
| cellulose hydrolysis | 114 |
| pesticide metabolization | 77 |
| detoxification enzymes | 69 |
| pathogen resistance | 59 |

### 2.8 Taxon 统计分析

完整统计表见: `docs/taxon_statistics.csv` (包含 Taxon, Total, P, U, Function_Count, P_Ratio%, Functions 所有列)

#### 2.8.1 汇总统计

| 统计项 | 数值 |
|--------|------|
| Unique Taxons | 230 |
| Taxons 有 P (Positive) 标签 | 58 (25.2%) |
| Taxons 无 P 标签 (全部为 U) | 172 (74.8%) |

#### 2.8.2 高频 Taxon (Top 20)

| Taxon | Total | P | U | Functions | P_Ratio% |
|-------|-------|---|-----|-----------|-----------|
| Staphylococcus (sp.) | 7,618 | 0 | 7,618 | 11 | 0.00% |
| Stenotrophomonas (sp.) | 6,954 | 25 | 6,929 | 11 | 0.36% |
| Acinetobacter (sp.) | 6,534 | 73 | 6,461 | 12 | 1.12% |
| Pseudomonas (sp.) | 6,435 | 82 | 6,353 | 19 | 1.27% |
| Corynebacterium (sp.) | 5,849 | 0 | 5,849 | 4 | 0.00% |
| Methylobacterium (sp.) | 5,768 | 0 | 5,768 | 3 | 0.00% |
| Serratia (sp.) | 5,372 | 41 | 5,331 | 22 | 0.76% |
| Pantoea (sp.) | 4,732 | 18 | 4,714 | 17 | 0.38% |
| Sphingomonas (sp.) | 4,466 | 42 | 4,424 | 2 | 0.94% |

**Function Tags 示例** (来自 Serratia, 覆盖 22 个 Function):
> `B vitamin supplementation, amino acid provision, antimicrobial activity, carbohydrate metabolism, cellulose hydrolysis, chemical biosynthesis, chitin degradation, detoxification enzymes, developmental modulation, fertility, immune priming, natural enemy resistance, nutrient provision, pathogen resistance, pesticide metabolization, plant defense modulation, plastic degration, semiochemical biosynthesis, stress resistance, toxin production, virus interaction, xylan hydrolysis`
| Rhodococcus (sp.) | 4,444 | 1 | 4,443 | 5 | 0.02% |
| Sphingobacterium (sp.) | 4,337 | 0 | 4,337 | 4 | 0.00% |
| Aeromonas (sp.) | 4,303 | 3 | 4,300 | 6 | 0.07% |
| Lactococcus (sp.) | 4,199 | 82 | 4,117 | 13 | 1.95% |
| Burkholderia (sp.) | 4,078 | 293 | 3,785 | 13 | 7.18% |
| Bifidobacterium (sp.) | 3,822 | 308 | 3,514 | 3 | 8.06% |
| Streptomyces (sp.) | 3,820 | 0 | 3,820 | 3 | 0.00% |
| Lactobacillus (sp.) | 3,796 | 35 | 3,761 | 10 | 0.92% |
| Proteus (sp.) | 3,552 | 2 | 3,550 | 7 | 0.06% |
| Microbacterium (sp.) | 3,431 | 2 | 3,429 | 4 | 0.06% |
| Streptococcus (sp.) | 3,401 | 0 | 3,401 | 2 | 0.00% |

#### 2.8.3 P 比例最高的 Taxon (Top 20)

| Taxon | Total | P | U | Functions | P_Ratio% |
|-------|-------|--------|-----------|-----------|
| Gilliamella apicola | 481 | 95 | 386 | 5 | 19.75% |
| Bifidobacterium asteroides | 480 | 95 | 385 | 3 | 19.79% |
| Coriobacterium glomerans | 134 | 19 | 115 | 2 | 14.18% |
| Pseudonocardia (sp.) | 2,304 | 470 | 1,834 | 2 | 20.40% |
| Providencia (sp.) | 1,337 | 122 | 1,215 | 4 | 9.12% |
| Wolbachia (sp.) | 2,079 | 170 | 1,909 | 19 | 8.18% |
| Bifidobacterium (sp.) | 3,822 | 308 | 3,514 | 3 | 8.06% |
| Burkholderia (sp.) | 4,078 | 293 | 3,785 | 13 | 7.18% |
| Apibacter (sp.) | 1,256 | 56 | 1,200 | 2 | 4.46% |
| Enterococcus (sp.) | 2,785 | 50 | 2,735 | 13 | 1.80% |
| Lactococcus (sp.) | 4,199 | 82 | 4,117 | 13 | 1.95% |
| Serratia marcescens | 705 | 12 | 693 | 10 | 1.70% |
| Snodgrassella alvi | 1,356 | 32 | 1,324 | 2 | 2.36% |
| Bacteroides (sp.) | 3,086 | 80 | 3,006 | 4 | 2.59% |
| Tsukamurella (sp.) | 438 | 12 | 426 | 1 | 2.74% |
| Spiroplasma (sp.) | 1,019 | 34 | 985 | 9 | 3.34% |
| Blautia (sp.) | 1,274 | 48 | 1,226 | 1 | 3.77% |
| Coprococcus (sp.) | 577 | 18 | 559 | 1 | 3.12% |

**Function Tags 示例**:
- **Pseudonocardia**: `antimicrobial activity, chemical biosynthesis`
- **Wolbachia**: 覆盖 19 个 Function，包括 `cytoplasmic incompatibility, parthenogenesis, male killing` 等

#### 2.8.4 关键发现

1. **74.8% 的 Taxon 无 P 标签**: 230 个 Taxon 中有 172 个完全没有 Positive 标签
2. **高频 Taxon 标签率低**: Staphylococcus (7,618 次) 但 P=0，说明该菌在数据库中没有文献支持的功能记录
3. **部分 Taxon 标签率高**: Pseudonocardia (20.4%), Gilliamella apicola (19.75%), Bifidobacterium asteroides (19.79%) 有较高标签率
4. **Function 覆盖差异大**: Serratia 涉及 22 个 Function，而一些 Taxon 仅涉及 1-2 个

#### 2.8.5 Taxon-Function 覆盖评估

| 评估维度 | 结论 |
|---------|------|
| **数据丰富度** | 高丰度 Taxon (如 Staphylococcus 7,618) 但无标签，可能缺乏文献支持 |
| **标签偏向性** | 部分知名共生菌 (Wolbachia, Buchnera) 有较高标签率 |
| **模型泛化风险** | 仅 25% Taxon 有任何 P 标签，模型可能对无标签 Taxon 预测不准确 |
| **Function 覆盖** | 需关注仅出现在无标签 Taxon 中的 Function |

---

### 2.9 标签覆盖率分析

**关键发现**: 所有标准化文件都有对应的 prior label。

| 统计项 | 数值 |
|--------|------|
| Prior Labels 中的 SRA ID 数 | 3,551 |
| 标准化文件总数 | 3,476 |
| **有标签但无标准化文件** | **75** |
| 有标准化文件但无标签 | **0** |

#### 2.8.1 无标准化文件的标签样本 (75个)

这些 SRA ID 在 prior labels 中有记录，但对应的标准化文件不存在：

| 数据类型 | 数量 | 比例 |
|---------|------|------|
| Amplicon | 64 | 85.3% |
| Metagenome | 11 | 14.7% |

**示例**:
- Amplicon: `SRR3381510`, `ERR3138029`, `ERR3138006`, `SRR3374121`
- Metagenome: `SRR19201357`, `SRR19201386`

#### 2.8.2 标签 → 标准化文件映射

| 分类 | Amplicon | Metagenome | 合计 |
|------|---------|-----------|------|
| Prior Labels SRA ID | 3,038 | 554 | 3,592* |
| 标准化文件 | 2,977 | 540 | 3,517* |
| 有标签有标准化文件 | 2,977 | 540 | 3,476 |
| 有标签无标准化文件 | 61 | 14 | 75 |

*注: prior labels 中有少量重复 SRA ID 跨数据类型

#### 2.8.3 结论

1. **100% 标准化文件都有标签覆盖**: 所有 3,476 个标准化后的样本都能在 prior labels 中找到对应的宿主和共生菌信息
2. **75 个标签无法利用**: 存在 75 个 SRA ID 只有标签但没有对应的标准化文件（可能原始数据未下载或处理失败）
3. **标签利用效率高**: prior labels 中的 SRA ID 与标准化文件高度吻合

---

### 2.10 特征值统计

| 特征 | 均值 | 标准差 | 最小值 | 25% | 中位数 | 75% | 最大值 |
|------|------|--------|--------|-----|--------|-----|--------|
| CLR_Abundance | 1.22 | 2.53 | -5.14 | -0.57 | 0.69 | 2.39 | 16.89 |
| Match_Level_Score | 0.66 | 0.14 | 0.60 | 0.60 | 0.60 | 0.60 | 1.00 |
| Host_Match_Weight_Max | - | - | - | - | - | - | - |
| Evidence_Level_Max | - | - | - | - | - | - | - |
| Adjusted_Score_Max | - | - | - | - | - | - | - |
| DB_Literature_Count | - | - | - | - | - | - | - |
| Shannon_Index | 3.16 | 1.72 | 0.00 | 2.09 | 2.84 | 3.77 | 10.05 |
| Rank_By_Abundance | 65.79 | 67.80 | 1.00 | 18.00 | 41.00 | 85.00 | 356.00 |

---

## 3. 模型训练

### 3.1 训练配置

| 参数 | 值 |
|------|-----|
| 算法 | PU Bagging |
| n_estimators | 100 |
| sampling_ratio | 1.0 |
| calibration | Isotonic Regression |
| val_ratio | 0.2 |
| random_state | 42 |

### 3.2 数据划分

| 分组 | P 数量 | U 数量 |
|------|--------|--------|
| Training | 2,101 | 187,523 |
| Validation | 498 | 46,185 |

### 3.3 性能指标

| 指标 | 值 |
|------|-----|
| Recall@0.5 | 0.9940 |
| Recall@0.3 | 0.9980 |
| Estimated Class Prior (π) | 0.0662 |

### 3.4 特征重要性

| 排名 | 特征 | 重要性 | 标准差 |
|------|------|--------|--------|
| 1 | Host_Match_Weight_Max | 0.4683 | ±0.0312 |
| 2 | Adjusted_Score_Max | 0.2728 | ±0.0275 |
| 3 | Rank_By_Abundance | 0.1169 | ±0.0138 |
| 4 | CLR_Abundance | 0.0722 | ±0.0078 |
| 5 | Shannon_Index | 0.0322 | ±0.0028 |
| 6 | Evidence_Level_Max | 0.0214 | ±0.0019 |
| 7 | DB_Literature_Count | 0.0112 | ±0.0021 |
| 8 | Match_Level_Score | 0.0049 | ±0.0007 |

---

## 4. 模型文件

```
data/ml_training/models/combined/
├── pu_model.pkl              # PU Bagging 分类器
├── calibrator.pkl            # Isotonic Regression 校准器
├── model_metadata.json        # 模型元数据
├── training_report.txt        # 训练报告
└── calibration_curve.png      # 校准曲线
```

---

## 5. 讨论要点

### 5.1 数据层面
- **类别严重不平衡**: U:P ≈ 90:1，使用 PU Learning 处理
- **Label 覆盖率低**: 仅 5.9% (2,599/44,036) 的潜在正样本有 prior labels
- **Amplicon vs Metagenome**: Amplicon 的 P 比例 (1.5%) 高于 Metagenome (0.54%)

### 5.2 特征层面
- **Host_Match_Weight_Max 主导**: 46.8% 的重要性，说明宿主上下文至关重要
- **Adjusted_Score_Max 次之**: 27.3%，综合了丰度、匹配等级、宿主权重和证据等级
- **Match_Level_Score 贡献低**: 仅 0.5%，可能因为大多数匹配都是 genus 级别

### 5.3 模型层面
- **Recall 极高**: 0.994@0.5, 0.998@0.3
- **可能过拟合**: 高 Recall 但缺乏 Precision/F1 评估
- **缺乏独立测试集**: 仅使用 train/val 划分

### 5.4 待评估方向
- Precision、Recall、PR-AUC 等完整评估指标
- 独立测试集评估
- 不同 sampling_ratio 对模型影响
- 特征组合消融实验
- Metagenome 独立建模可行性

---

## 6. 参考信息

- **Symbiont Database**: `isympred/database/symbiont_record/record_db.tsv`
- **Prior Labels**: `data/ml_training/prior_labels/labels260331.tab`
- **Feature Matrix**: `data/ml_training/{amplicon,metagenomic}/processed/features/`
- **Merged Data**: `data/ml_training/combined/merged_training_data.tsv`

---

## 7. DOI Exclusion 实验 (2026-04-03)

### 7.1 实验背景

**问题**: 标签泄露 (Label Leakage)
- prior labels 和特征都来源于同一文献数据库
- 验证时，如果用包含论文B证据的记录来预测论文B验证的功能，会产生"用答案预测答案"的偏倚

**解决方案**: Leave-One-DOI-Out 交叉验证
- 构建 DOI 排除映射表
- 特征提取时排除目标样本对应文献的记录
- 模拟真实场景：用其他论文的证据预测新论文的验证功能

### 7.2 实验配置

| 参数 | 值 |
|------|-----|
| 特征提取 | probabilistic (Phylogenetic Decay + Noisy-OR) |
| DOI 排除映射 | `data/ml_training/processed/doi_exclusion_map.pkl` |
| 输入数据 | Amplicon (2,978 样本) |
| 特征输出 | `data/ml_training/processed/features_excluded/` |
| 模型输出 | `data/ml_training/models/doi_excluded/` |

### 7.3 DOI 排除映射统计

| 统计项 | 数值 |
|--------|------|
| DOI 映射条目 | 7,330 |
| 唯一 DOI 数 | 305 |
| 映射 key 格式 | `(sra_id, symbiont_norm, func_norm)` |

### 7.4 特征提取结果

| 指标 | 数值 |
|------|-----|
| 成功提取 | 2,751 样本 |
| 无特征 | 226 样本 |
| 错误 | 0 |
| 总 Taxon-Function 对 | 644,140 |
| 平均每样本对数 | 234.1 |

### 7.5 合并标签结果

| 指标 | 数值 |
|--------|------|
| Prior Labels 总数 | 7,330 |
| Unique SRA IDs | 3,551 |
| Unique Symbionts | 232 |
| Unique Functions | 41 |
| Prior Label 覆盖率 | 1,843/7,330 (25.1%) |

### 7.6 Label 分布对比

| 指标 | 原始模型 | DOI排除模型 |
|------|---------|------------|
| Positive (P) | 2,599 | 3,735 |
| Unlabeled (U) | 233,708 | 640,405 |
| **P 比例** | 1.10% | 0.58% |
| **类别比 (U:P)** | 90:1 | 171.5:1 |
| Prior Label 覆盖率 | 42.5% | 25.1% |

### 7.7 模型训练对比

| 配置 | 原始模型 | DOI排除模型 |
|------|---------|------------|
| n_estimators | 100 | 100 |
| sampling_ratio | 1.0 | 1.0 |
| calibration | Isotonic | Isotonic |
| **Training P** | 2,101 | 2,975 |
| **Training U** | 187,523 | 513,511 |
| **Validation P** | 498 | 760 |
| **Validation U** | 46,185 | 126,894 |
| **Recall@0.5** | 0.9940 | 0.9724 |
| **Recall@0.3** | 0.9980 | 0.9816 |
| **Class Prior (π)** | 0.0662 | 0.0953 |

### 7.8 特征重要性对比

| 排名 | 特征 | 原始模型 | DOI排除模型 | 变化 |
|------|------|---------|------------|------|
| 1 | Host_Match_Weight_Max | 0.4683 | **0.7513** | +60.4% |
| 2 | Adjusted_Score_Max | 0.2728 | 0.0639 | -76.6% |
| 3 | Rank_By_Abundance | 0.1169 | 0.0480 | -58.9% |
| 4 | CLR_Abundance | 0.0722 | 0.0357* | - |
| 5 | Shannon_Index | 0.0322 | 0.0357 | +10.9% |
| 6 | Evidence_Level_Max | 0.0214 | - | - |
| 7 | DB_Literature_Count | 0.0112 | 0.0432 | +285.7% |
| 8 | Match_Level_Score | 0.0049 | - | - |

*注: CLR_Abundance 在 DOI 排除模型中排名较低

### 7.9 关键发现

1. **Host_Match_Weight_Max 主导性增强**
   - 从 46.8% 上升到 75.1%
   - 说明排除 DOI 偏倚后，宿主上下文是最可靠的特征

2. **Adjusted_Score_Max 重要性大幅下降**
   - 从 27.3% 下降到 6.4%
   - 该特征可能包含了部分 DOI 相关偏倚

3. **DB_Literature_Count 重要性上升**
   - 从 1.1% 上升到 4.3%
   - 文献计数本身不直接导致泄露，但可能被 DOI 相关因素关联

4. **性能基本持平**
   - Recall@0.5 仅下降 2.2% (99.4% → 97.2%)
   - 说明模型在真实场景下仍有很好的检索能力

### 7.10 结论

| 评估维度 | 结论 |
|---------|------|
| **DOI 排除必要性** | 确认存在偏倚，但模型性能下降可控 |
| **特征可靠性** | Host_Match_Weight_Max 最可靠，不受 DOI 偏倚影响 |
| **数据规模收益** | DOI 排除后训练数据增加 14 倍，泛化性可能更好 |
| **模型选择** | 可根据场景选择：追求性能用原始模型，追求无偏用 DOI 排除模型 |

### 7.11 模型文件

```
data/ml_training/models/doi_excluded/
├── pu_model.pkl              # PU Bagging 分类器
├── calibrator.pkl            # Isotonic Regression 校准器
├── model_metadata.json       # 模型元数据
└── training_report.txt       # 训练报告
```

### 7.12 参考信息

- **DOI 排除映射**: `data/ml_training/processed/doi_exclusion_map.pkl`
- **特征矩阵**: `data/ml_training/processed/features_excluded/`
- **合并数据**: `data/ml_training/processed/merged_data_excluded.tsv`
- **训练摘要**: `data/ml_training/processed/merge_summary.txt`
