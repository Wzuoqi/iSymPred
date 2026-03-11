# ML 数据处理流程文档

**版本**: v1.0
**日期**: 2025-01-15
**状态**: 已完成

---

## 1. 流程概览

```
┌─────────────────────────────────────────────────────────────────────────┐
│                         ML 数据处理流程                                  │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  Step 1: 预处理 (preprocess_samples.py)                                 │
│  ─────────────────────────────────────                                  │
│  raw_samples/*.qiime.taxonomy.tsv                                       │
│           │                                                             │
│           ▼                                                             │
│  processed/standardized/*.tsv                                           │
│  (Taxon, Abundance)                                                     │
│                                                                         │
│           │                                                             │
│           ▼                                                             │
│                                                                         │
│  Step 2: 特征提取 (extract_features.py)                                 │
│  ─────────────────────────────────────                                  │
│  standardized/*.tsv + record_db.tsv + host_mapping                      │
│           │                                                             │
│           ▼                                                             │
│  processed/features/*_feature_matrix.tsv                                │
│  (Taxon, Function, 8 features)                                          │
│                                                                         │
│           │                                                             │
│           ▼                                                             │
│                                                                         │
│  Step 3: 合并 + 打标签 (merge_and_label.py)                             │
│  ─────────────────────────────────────────                              │
│  features/*.tsv + prior_labels/key_symbionts.tsv                        │
│           │                                                             │
│           ▼                                                             │
│  processed/merged_training_data.tsv                                     │
│  (SRA_ID, Taxon, Function, Label, 8 features)                           │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## 2. 输入数据

### 2.1 原始样本文件

**位置**: `data/ml_training/raw_samples/`
**格式**: QIIME taxonomy TSV
**数量**: 549 个文件

```tsv
Feature ID                      Taxon                                                   Confidence
SRR10725966_10;size=656         d__Bacteria; p__Proteobacteria; c__Gammaproteobacteria  0.949
SRR10725966_27;size=33          d__Bacteria; p__Proteobacteria; ...; g__Gilliamella     0.999
```

### 2.2 先验标注文件

**位置**: `data/ml_training/prior_labels/key_symbionts.tsv`
**格式**: TSV
**记录数**: 650 条

```tsv
SRA ID          Host                        Symbiont                Function Tag                        Record ID
SRR17333574     Leptinotarsa decemlineata   Proteus vulgaris Ld01   natural enemy resistance,toxin...   RISB0187
SRR19243493     Odontotaenius disjunctus    Lactococcus             cellulose hydrolysis,xylan...       RISB0449
```

**特点**:
- 一个 Symbiont 可对应多个 Function Tag（逗号分隔）
- 同一样本可有多个关键菌（分行记录）
- 标注的 Symbiont 可能不在对应样本中

### 2.3 共生菌数据库

**位置**: `isympred/database/symbiont_record/record_db.tsv`
**用途**: record_predictor 的参考数据库

---

## 3. Step 1: 预处理

### 3.1 脚本

**文件**: `isympred/ml/preprocess_samples.py`

### 3.2 功能

1. 从 `Feature ID` 中提取丰度 (`size=N`)
2. 标准化 Taxon 格式（移除分号后的空格）
3. 按 Taxon 聚合丰度
4. 按丰度降序排序

### 3.3 命令

```bash
python isympred/ml/preprocess_samples.py \
    --input-dir data/ml_training/raw_samples/ \
    --output-dir data/ml_training/processed/standardized/ \
    --jobs 8
```

### 3.4 输出

**位置**: `data/ml_training/processed/standardized/`
**格式**:

```tsv
Taxon                                                                   Abundance
d__Bacteria;p__Proteobacteria;c__Gammaproteobacteria;o__Enterobacterales_A_737866;f__Enterobacteriaceae_A    762
d__Bacteria;p__Firmicutes_D;c__Bacilli;o__Lactobacillales;f__Lactobacillaceae;g__Lactobacillus              10
```

### 3.5 统计

| 指标 | 数值 |
|------|------|
| 输入文件 | 549 |
| 成功处理 | 549 |
| 总 taxa | 47,578 |
| 平均每样本 taxa | 86.7 |
| 总 reads | 1,670,481 |

---

## 4. Step 2: 特征提取

### 4.1 脚本

**文件**: `isympred/ml/extract_features.py`

### 4.2 功能

1. 加载宿主映射（从 prior_labels）
2. 对每个样本运行 `record_predictor`
3. 生成 feature_matrix（8 个特征）

### 4.3 命令

```bash
python isympred/ml/extract_features.py \
    --input-dir data/ml_training/processed/standardized/ \
    --output-dir data/ml_training/processed/features/ \
    --db isympred/database/symbiont_record/record_db.tsv \
    --prior-labels data/ml_training/prior_labels/key_symbionts.tsv
```

### 4.4 输出

**位置**: `data/ml_training/processed/features/`
**格式**:

```tsv
Taxon                   Function                CLR_Abundance   Match_Level_Score   Host_Match_Weight_Max   Evidence_Level_Max  Adjusted_Score_Max  DB_Literature_Count Shannon_Index   Rank_By_Abundance
Snodgrassella alvi      carbohydrate metabolism 1.8128          1.0                 1.5                     5                   589.0               1                   2.4709          3
Gilliamella (sp.)       carbohydrate metabolism 3.0785          0.6                 1.5                     5                   408.4               2                   2.4709          1
```

### 4.5 8 个核心特征

| # | 特征名 | 类型 | 说明 |
|---|--------|------|------|
| 1 | CLR_Abundance | float | 中心对数比转换丰度 |
| 2 | Match_Level_Score | float | 分类匹配置信度 (0.6=Genus, 1.0=Species) |
| 3 | Host_Match_Weight_Max | float | 最佳宿主匹配权重 (0.8-1.5) |
| 4 | Evidence_Level_Max | int | 最高证据等级 (1-5) |
| 5 | Adjusted_Score_Max | float | 综合质量分数 |
| 6 | DB_Literature_Count | int | 文献支持数量 |
| 7 | Shannon_Index | float | 样本 α 多样性 |
| 8 | Rank_By_Abundance | int | 丰度排名 |

### 4.6 统计

| 指标 | 数值 |
|------|------|
| 输入样本 | 549 |
| 成功生成特征 | 510 |
| 无特征（无匹配） | 39 |
| 总 Taxon-Function 对 | 15,730 |
| 平均每样本 | 30.8 |

---

## 5. Step 3: 合并 + 打标签

### 5.1 脚本

**文件**: `isympred/ml/merge_and_label.py`

### 5.2 功能

1. 合并所有样本的 feature_matrix
2. 添加 SRA_ID 列
3. 匹配先验标注（Symbiont 名称模糊匹配）
4. 展开多功能标签
5. 标记 P (Positive) vs U (Unlabeled)

### 5.3 Symbiont 名称匹配策略

```
先验标注: Lactococcus
Feature Matrix: Lactococcus (sp.)

匹配逻辑:
1. 标准化名称（小写，移除 strain 信息）
2. 提取属名
3. 精确匹配 → 部分匹配
```

### 5.4 命令

```bash
python isympred/ml/merge_and_label.py \
    --features-dir data/ml_training/processed/features/ \
    --prior-labels data/ml_training/prior_labels/key_symbionts.tsv \
    --output data/ml_training/processed/merged_training_data.tsv
```

### 5.5 输出

**位置**: `data/ml_training/processed/merged_training_data.tsv`
**格式**:

```tsv
SRA_ID          Taxon               Function                Label   Label_Type  Matched_Symbiont    CLR_Abundance   ...
SRR27445261     Lactococcus (sp.)   probiotic               0.0     U           lactococcus         1.4311          ...
SRR27445222     Burkholderia (sp.)  fertility               1.0     P           burkholderia        2.1234          ...
```

### 5.6 PU 标签定义

| Label | Label_Type | 含义 |
|-------|------------|------|
| 1 | P (Positive) | 实验确认的 Taxon-Function 对 |
| 0 | U (Unlabeled) | 未验证的 Taxon-Function 对（可能是正例也可能是负例） |

### 5.7 统计

| 指标 | 数值 |
|------|------|
| 总 Taxon-Function 对 | 15,730 |
| Positive (P) | 261 (1.66%) |
| Unlabeled (U) | 15,469 (98.34%) |
| 类别比例 (U:P) | 59.3:1 |

### 5.8 先验标签匹配分析

| 原因 | 数量 | 说明 |
|------|------|------|
| 成功匹配 | 261 | 样本中有该菌且预测到该功能 |
| 样本无 feature matrix | 74 | 样本中没有匹配到数据库的菌 |
| 样本中无该菌 | 324 | 先验标注的菌不在样本的 feature matrix 中 |
| 菌存在但无该功能预测 | 38 | 菌存在但数据库中没有预测到该功能 |

**覆盖率**: 261/697 = 37.4%

---

## 6. 输出文件汇总

```
data/ml_training/
├── raw_samples/                          # 原始输入 (549 files)
│   └── SRR*.qiime.taxonomy.tsv
├── prior_labels/                         # 先验标注
│   └── key_symbionts.tsv
└── processed/                            # 处理结果
    ├── standardized/                     # Step 1 输出 (549 files)
    │   ├── _processing_log.tsv
    │   └── SRR*.tsv
    ├── features/                         # Step 2 输出 (510 files)
    │   ├── _feature_extraction_log.tsv
    │   ├── SRR*_feature_matrix.tsv
    │   ├── SRR*_functions.tsv
    │   └── SRR*_match_records.tsv
    ├── merged_training_data.tsv          # Step 3 输出 (最终训练数据)
    └── merge_summary.txt                 # 合并摘要
```

---

## 7. 一键运行

```bash
# Step 1: 预处理
python isympred/ml/preprocess_samples.py \
    -i data/ml_training/raw_samples/ \
    -o data/ml_training/processed/standardized/ \
    -j 8

# Step 2: 特征提取
python isympred/ml/extract_features.py \
    -i data/ml_training/processed/standardized/ \
    -o data/ml_training/processed/features/ \
    -d isympred/database/symbiont_record/record_db.tsv \
    -p data/ml_training/prior_labels/key_symbionts.tsv

# Step 3: 合并 + 打标签
python isympred/ml/merge_and_label.py \
    -f data/ml_training/processed/features/ \
    -p data/ml_training/prior_labels/key_symbionts.tsv \
    -o data/ml_training/processed/merged_training_data.tsv
```

---

## 8. 注意事项

### 8.1 数据质量

1. **先验标签覆盖率**: 仅 37.4% 的先验标签被成功匹配
   - 主要原因是样本中没有检测到先验标注的菌
   - 这是 PU Learning 的典型场景

2. **类别不平衡**: U:P = 59.3:1
   - 需要使用 PU Learning 算法处理
   - 不能简单地将 U 当作负例

### 8.2 Symbiont 匹配

- 使用属级别模糊匹配
- 先验标注中的 strain 信息会被忽略
- 例如: `Proteus vulgaris Ld01` → `proteus vulgaris`

### 8.3 Function 匹配

- 使用小写精确匹配
- 多功能标签会被展开为多行

---

## 9. 下一步

使用 `merged_training_data.tsv` 进行 PU Learning 模型训练：

1. 实现 PU Bagging 算法
2. 训练模型
3. 概率校准
4. 模型评估

详见: `ML_TRAINING_PROPOSAL_v2_PU_LEARNING.md`
