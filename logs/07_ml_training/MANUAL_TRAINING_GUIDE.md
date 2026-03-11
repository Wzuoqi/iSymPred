# PU Learning 模型手动训练操作指南

**版本**: v1.0
**日期**: 2025-01-16
**适用场景**: 新增训练数据后重新训练模型

---

## 📋 目录

1. [前置准备](#1-前置准备)
2. [数据准备](#2-数据准备)
3. [Step 1: 预处理样本](#3-step-1-预处理样本)
4. [Step 2: 特征提取](#4-step-2-特征提取)
5. [Step 3: 合并与打标签](#5-step-3-合并与打标签)
6. [Step 4: 模型训练](#6-step-4-模型训练)
7. [Step 5: 生成可视化](#7-step-5-生成可视化)
8. [常见问题](#8-常见问题)
9. [快速参考](#9-快速参考)

---

## 1. 前置准备

### 1.1 环境要求

```bash
# 确保在项目根目录
cd /data/home/wangzuoqi/01_project/05_iSymPred/iSymPred

# 检查 Python 环境
python --version  # 需要 Python 3.8+

# 检查必要依赖
pip list | grep -E "numpy|pandas|scikit-learn|joblib|click"
```

### 1.2 目录结构确认

```bash
# 确认目录结构存在
ls -la data/ml_training/
# 应该看到: raw_samples/, prior_labels/, processed/, models/
```

如果目录不存在，创建它们：
```bash
mkdir -p data/ml_training/{raw_samples,prior_labels,processed/{standardized,features},models}
```

---

## 2. 数据准备

### 2.1 准备原始样本文件

**位置**: `data/ml_training/raw_samples/`

**格式**: QIIME taxonomy TSV 文件，命名为 `{SRA_ID}.qiime.taxonomy.tsv`

**示例内容**:
```tsv
Feature ID	Taxon	Confidence
SRR12345678_1;size=1500	d__Bacteria; p__Proteobacteria; c__Gammaproteobacteria; o__Enterobacterales; f__Enterobacteriaceae; g__Buchnera; s__Buchnera aphidicola	0.999
SRR12345678_2;size=800	d__Bacteria; p__Proteobacteria; c__Alphaproteobacteria; o__Rickettsiales; f__Anaplasmataceae; g__Wolbachia	0.985
```

**⚠️ 注意事项**:
- 文件名必须以 `.qiime.taxonomy.tsv` 结尾
- `Feature ID` 中必须包含 `size=N` 表示丰度
- `Taxon` 使用 QIIME 格式（分号分隔的分类层级）

**操作**:
```bash
# 将新的样本文件复制到 raw_samples 目录
cp /path/to/new_samples/*.qiime.taxonomy.tsv data/ml_training/raw_samples/

# 检查文件数量
ls data/ml_training/raw_samples/*.qiime.taxonomy.tsv | wc -l
```

### 2.2 准备/更新先验标注文件

**位置**: `data/ml_training/prior_labels/key_symbionts.tsv`

**格式**: TSV 文件，包含实验验证的关键共生菌信息

**必需列**:
| 列名 | 说明 | 示例 |
|------|------|------|
| SRA ID | 样本 ID | SRR12345678 |
| Host | 宿主物种名 | Acyrthosiphon pisum |
| Symbiont | 共生菌名称 | Buchnera aphidicola |
| Function Tag | 功能标签（可多个，逗号分隔） | amino acid provision,vitamin synthesis |
| Record ID | 记录 ID（可选） | RISB0001 |

**示例内容**:
```tsv
SRA ID	Host	Symbiont	Function Tag	Record ID
SRR12345678	Acyrthosiphon pisum	Buchnera aphidicola	amino acid provision,vitamin synthesis	RISB0001
SRR12345678	Acyrthosiphon pisum	Wolbachia	cytoplasmic incompatibility	RISB0002
SRR87654321	Drosophila melanogaster	Lactobacillus	nutrient provision,immune modulation	RISB0003
```

**⚠️ 注意事项**:
- `Symbiont` 名称会进行模糊匹配（属级别）
- `Function Tag` 多个功能用英文逗号分隔
- 确保 `SRA ID` 与 raw_samples 中的文件名对应

**操作**:
```bash
# 如果是新增数据，追加到现有文件
cat new_labels.tsv >> data/ml_training/prior_labels/key_symbionts.tsv

# 或者替换整个文件
cp new_key_symbionts.tsv data/ml_training/prior_labels/key_symbionts.tsv

# 检查记录数
wc -l data/ml_training/prior_labels/key_symbionts.tsv
```

---

## 3. Step 1: 预处理样本

**目的**: 将 QIIME 格式转换为标准化格式，提取丰度信息

### 3.1 运行命令

```bash
python isympred/ml/preprocess_samples.py \
    --input-dir data/ml_training/raw_samples/ \
    --output-dir data/ml_training/processed/standardized/ \
    --jobs 8
```

**参数说明**:
| 参数 | 说明 | 默认值 |
|------|------|--------|
| `-i, --input-dir` | 原始样本目录 | 必需 |
| `-o, --output-dir` | 输出目录 | 必需 |
| `-j, --jobs` | 并行进程数 | 4 |

### 3.2 检查输出

```bash
# 检查生成的文件数量
ls data/ml_training/processed/standardized/*.tsv | wc -l

# 查看处理日志
cat data/ml_training/processed/standardized/_processing_log.tsv

# 查看一个样本的输出格式
head data/ml_training/processed/standardized/SRR*.tsv | head -10
```

**预期输出格式**:
```tsv
Taxon	Abundance
d__Bacteria;p__Proteobacteria;c__Gammaproteobacteria;...;g__Buchnera;s__Buchnera aphidicola	1500
d__Bacteria;p__Proteobacteria;c__Alphaproteobacteria;...;g__Wolbachia	800
```

### 3.3 常见问题

❌ **问题**: 某些文件处理失败
```bash
# 查看失败的文件
grep "FAILED" data/ml_training/processed/standardized/_processing_log.tsv
```
**解决**: 检查原始文件格式是否正确，特别是 `size=N` 是否存在

---

## 4. Step 2: 特征提取

**目的**: 对每个样本运行 record_predictor，生成 8 个特征

### 4.1 运行命令

```bash
python isympred/ml/extract_features.py \
    --input-dir data/ml_training/processed/standardized/ \
    --output-dir data/ml_training/processed/features/ \
    --db isympred/database/symbiont_record/record_db.tsv \
    --prior-labels data/ml_training/prior_labels/key_symbionts.tsv
```

**参数说明**:
| 参数 | 说明 | 默认值 |
|------|------|--------|
| `-i, --input-dir` | 标准化样本目录 | 必需 |
| `-o, --output-dir` | 特征输出目录 | 必需 |
| `-d, --db` | 共生菌数据库路径 | 必需 |
| `-p, --prior-labels` | 先验标注文件（用于宿主映射） | 必需 |

### 4.2 检查输出

```bash
# 检查生成的特征文件数量
ls data/ml_training/processed/features/*_feature_matrix.tsv | wc -l

# 查看特征提取日志
cat data/ml_training/processed/features/_feature_extraction_log.tsv | head -20

# 查看一个样本的特征矩阵
head data/ml_training/processed/features/SRR*_feature_matrix.tsv | head -5
```

**预期输出格式**:
```tsv
Taxon	Function	CLR_Abundance	Match_Level_Score	Host_Match_Weight_Max	Evidence_Level_Max	Adjusted_Score_Max	DB_Literature_Count	Shannon_Index	Rank_By_Abundance
Buchnera aphidicola	amino acid provision	2.5	1.0	1.5	5	450.0	3	2.1	1
Wolbachia (sp.)	cytoplasmic incompatibility	1.8	0.6	1.3	4	280.0	2	2.1	2
```

### 4.3 8 个特征说明

| 特征 | 类型 | 范围 | 说明 |
|------|------|------|------|
| CLR_Abundance | float | -∞ ~ +∞ | 中心对数比转换丰度 |
| Match_Level_Score | float | 0.6 ~ 1.0 | 分类匹配置信度 |
| Host_Match_Weight_Max | float | 0.8 ~ 1.5 | 宿主匹配权重 |
| Evidence_Level_Max | int | 1 ~ 5 | 证据等级 |
| Adjusted_Score_Max | float | 0 ~ 1000+ | 综合质量分数 |
| DB_Literature_Count | int | 0 ~ N | 文献支持数量 |
| Shannon_Index | float | 0 ~ 5+ | 样本多样性 |
| Rank_By_Abundance | int | 1 ~ N | 丰度排名 |

### 4.4 常见问题

❌ **问题**: 某些样本没有生成特征文件
```bash
# 查看哪些样本没有特征
grep "no_features" data/ml_training/processed/features/_feature_extraction_log.tsv
```
**原因**: 样本中的菌没有匹配到数据库中的任何记录
**解决**: 这是正常现象，这些样本会被跳过

---

## 5. Step 3: 合并与打标签

**目的**: 合并所有特征文件，并根据先验标注打上 P/U 标签

### 5.1 运行命令

```bash
python isympred/ml/merge_and_label.py \
    --features-dir data/ml_training/processed/features/ \
    --prior-labels data/ml_training/prior_labels/key_symbionts.tsv \
    --output data/ml_training/processed/merged_training_data.tsv
```

**参数说明**:
| 参数 | 说明 | 默认值 |
|------|------|--------|
| `-f, --features-dir` | 特征文件目录 | 必需 |
| `-p, --prior-labels` | 先验标注文件 | 必需 |
| `-o, --output` | 输出文件路径 | 必需 |

### 5.2 检查输出

```bash
# 查看合并摘要
cat data/ml_training/processed/merge_summary.txt

# 查看数据统计
echo "总行数: $(wc -l < data/ml_training/processed/merged_training_data.tsv)"
echo "P 标签数: $(awk -F'\t' '$4==1' data/ml_training/processed/merged_training_data.tsv | wc -l)"
echo "U 标签数: $(awk -F'\t' '$4==0' data/ml_training/processed/merged_training_data.tsv | wc -l)"

# 查看数据格式
head -5 data/ml_training/processed/merged_training_data.tsv | cut -f1-6
```

**预期输出格式**:
```tsv
SRA_ID	Taxon	Function	Label	Label_Type	Matched_Symbiont	CLR_Abundance	...
SRR12345678	Buchnera aphidicola	amino acid provision	1.0	P	buchnera aphidicola	2.5	...
SRR12345678	Wolbachia (sp.)	cytoplasmic incompatibility	1.0	P	wolbachia	1.8	...
SRR12345678	Serratia (sp.)	nutrient provision	0.0	U	serratia	0.5	...
```

### 5.3 标签说明

| Label | Label_Type | 含义 |
|-------|------------|------|
| 1.0 | P (Positive) | 实验确认的关键共生菌-功能对 |
| 0.0 | U (Unlabeled) | 未验证（可能是正例也可能是负例） |

### 5.4 常见问题

❌ **问题**: P 标签数量很少
**原因**: 先验标注的菌可能不在样本中，或功能不匹配
```bash
# 查看匹配详情
grep -c "P" data/ml_training/processed/merge_summary.txt
```
**解决**: 这是 PU Learning 的典型场景，P 标签少是正常的

---

## 6. Step 4: 模型训练

**目的**: 使用 PU Bagging 算法训练模型

### 6.1 运行命令

```bash
# 方式 1: 使用 CLI 命令（推荐）
isympred train-pu \
    -i data/ml_training/processed/merged_training_data.tsv \
    -o data/ml_training/models/ \
    -n 100 \
    -v

# 方式 2: 直接运行 Python 模块
python -m isympred.ml.trainer \
    -i data/ml_training/processed/merged_training_data.tsv \
    -o data/ml_training/models/ \
    -n 100 \
    --seed 42
```

**参数说明**:
| 参数 | 说明 | 默认值 | 建议值 |
|------|------|--------|--------|
| `-i, --input` | 训练数据路径 | 必需 | - |
| `-o, --output` | 模型输出目录 | data/ml_training/models | - |
| `-n, --n-estimators` | Bagging 迭代次数 | 100 | 100 (正式), 30 (测试) |
| `--val-ratio` | 验证集比例 | 0.2 | 0.2 |
| `--seed` | 随机种子 | 42 | 42 |
| `-v, --verbose` | 详细输出 | False | 建议开启 |

### 6.2 训练时间参考

| n_estimators | 数据量 | 预计时间 |
|--------------|--------|----------|
| 30 | ~15,000 | ~1-2 分钟 |
| 100 | ~15,000 | ~3-5 分钟 |
| 100 | ~50,000 | ~10-15 分钟 |

### 6.3 检查输出

```bash
# 查看生成的文件
ls -la data/ml_training/models/

# 查看训练报告
cat data/ml_training/models/training_report.txt

# 查看模型元数据
cat data/ml_training/models/model_metadata.json | python -m json.tool
```

**预期输出文件**:
```
data/ml_training/models/
├── pu_model.pkl           # 训练好的模型 (~10MB)
├── calibrator.pkl         # 概率校准器 (~1KB)
├── model_metadata.json    # 元数据
├── training_report.txt    # 训练报告
└── calibration_report.txt # 校准报告
```

### 6.4 关键指标解读

| 指标 | 理想值 | 说明 |
|------|--------|------|
| Recall@0.5 | > 0.90 | 阈值 0.5 时正例召回率 |
| Recall@0.3 | > 0.95 | 阈值 0.3 时正例召回率 |
| Class Prior (π) | 0.05-0.15 | 估计 U 中正例比例 |

### 6.5 常见问题

❌ **问题**: 训练报错 `ModuleNotFoundError`
```bash
# 安装缺失依赖
pip install scikit-learn joblib numpy pandas
```

❌ **问题**: Recall 很低
**原因**: 可能是数据质量问题或特征不够区分
**解决**: 检查先验标注是否正确，增加更多高质量标注

---

## 7. Step 5: 生成可视化

**目的**: 生成特征重要性图和训练摘要图

### 7.1 运行命令

```bash
python -m isympred.ml.visualization \
    -m data/ml_training/models/ \
    -o data/ml_training/models/plots/
```

### 7.2 检查输出

```bash
# 查看生成的图表
ls -la data/ml_training/models/plots/
```

**预期输出**:
```
data/ml_training/models/plots/
├── feature_importance.png   # 特征重要性条形图
└── training_summary.png     # 训练摘要综合图
```

### 7.3 常见问题

❌ **问题**: `matplotlib not installed`
```bash
pip install matplotlib
```

---

## 8. 常见问题

### Q1: 如何只处理新增的样本？

目前脚本会处理目录中的所有文件。如果只想处理新增样本：

```bash
# 方法 1: 将新样本放到临时目录单独处理
mkdir -p data/ml_training/raw_samples_new/
cp new_samples/*.qiime.taxonomy.tsv data/ml_training/raw_samples_new/

# 运行 Step 1-2 处理新样本
python isympred/ml/preprocess_samples.py -i data/ml_training/raw_samples_new/ -o data/ml_training/processed/standardized/
python isympred/ml/extract_features.py -i data/ml_training/processed/standardized/ -o data/ml_training/processed/features/ ...

# 然后将新样本移动到主目录
mv data/ml_training/raw_samples_new/*.tsv data/ml_training/raw_samples/
```

### Q2: 如何备份旧模型？

```bash
# 备份当前模型
timestamp=$(date +%Y%m%d_%H%M%S)
cp -r data/ml_training/models/ data/ml_training/models_backup_${timestamp}/
```

### Q3: 如何验证模型效果？

```bash
# 使用训练数据进行预测测试
isympred predict-pu \
    -i data/ml_training/processed/merged_training_data.tsv \
    -o tmp/test_predictions.tsv \
    -m data/ml_training/models/

# 查看预测结果统计
echo "预测为正例的数量:"
awk -F'\t' 'NR>1 && $16==1' tmp/test_predictions.tsv | wc -l
echo "高置信度预测数量:"
awk -F'\t' 'NR>1 && $20=="High"' tmp/test_predictions.tsv | wc -l
```

### Q4: 特征重要性排名变化很大怎么办？

这是正常现象，因为 Bagging 有随机性。如果需要更稳定的结果：
- 增加 `n_estimators`（如 200）
- 固定 `--seed` 参数

---

## 9. 快速参考

### 完整流程一键脚本

将以下内容保存为 `scripts/retrain_model.sh`：

```bash
#!/bin/bash
# PU Learning 模型重训练脚本
# 使用方法: bash scripts/retrain_model.sh

set -e  # 遇到错误立即退出

echo "=========================================="
echo "PU Learning 模型重训练"
echo "=========================================="

# 进入项目目录
cd /data/home/wangzuoqi/01_project/05_iSymPred/iSymPred

# Step 1: 预处理
echo ""
echo "[Step 1/5] 预处理样本..."
python isympred/ml/preprocess_samples.py \
    -i data/ml_training/raw_samples/ \
    -o data/ml_training/processed/standardized/ \
    -j 8

# Step 2: 特征提取
echo ""
echo "[Step 2/5] 特征提取..."
python isympred/ml/extract_features.py \
    -i data/ml_training/processed/standardized/ \
    -o data/ml_training/processed/features/ \
    -d isympred/database/symbiont_record/record_db.tsv \
    -p data/ml_training/prior_labels/key_symbionts.tsv

# Step 3: 合并与打标签
echo ""
echo "[Step 3/5] 合并与打标签..."
python isympred/ml/merge_and_label.py \
    -f data/ml_training/processed/features/ \
    -p data/ml_training/prior_labels/key_symbionts.tsv \
    -o data/ml_training/processed/merged_training_data.tsv

# Step 4: 模型训练
echo ""
echo "[Step 4/5] 模型训练..."
python -m isympred.ml.trainer \
    -i data/ml_training/processed/merged_training_data.tsv \
    -o data/ml_training/models/ \
    -n 100 \
    --seed 42

# Step 5: 生成可视化
echo ""
echo "[Step 5/5] 生成可视化..."
python -m isympred.ml.visualization \
    -m data/ml_training/models/ \
    -o data/ml_training/models/plots/

echo ""
echo "=========================================="
echo "训练完成！"
echo "模型保存在: data/ml_training/models/"
echo "可视化保存在: data/ml_training/models/plots/"
echo "=========================================="
```

### 命令速查表

| 步骤 | 命令 |
|------|------|
| Step 1 | `python isympred/ml/preprocess_samples.py -i raw_samples/ -o processed/standardized/ -j 8` |
| Step 2 | `python isympred/ml/extract_features.py -i processed/standardized/ -o processed/features/ -d record_db.tsv -p key_symbionts.tsv` |
| Step 3 | `python isympred/ml/merge_and_label.py -f processed/features/ -p key_symbionts.tsv -o merged_training_data.tsv` |
| Step 4 | `isympred train-pu -i merged_training_data.tsv -o models/ -n 100 -v` |
| Step 5 | `python -m isympred.ml.visualization -m models/` |

---

## 📝 更新记录

| 日期 | 版本 | 变更 |
|------|------|------|
| 2025-01-16 | v1.0 | 初始版本 |
