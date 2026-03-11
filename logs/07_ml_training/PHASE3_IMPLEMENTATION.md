# Phase 3 实现日志：CLI 集成与可视化

**日期**: 2025-01-16
**状态**: ✅ 已完成

---

## 1. 实现概述

Phase 3 完成了以下内容：

1. **完整参数模型训练** - 使用 n_estimators=100 重新训练模型
2. **CLI 命令集成** - 添加 `train-pu` 和 `predict-pu` 命令
3. **可视化模块** - 特征重要性图、训练摘要图等

---

## 2. 文件变更

### 2.1 新增/修改的文件

| 文件 | 状态 | 说明 |
|------|------|------|
| `isympred/cli.py` | 修改 | 添加 train-pu 和 predict-pu 命令 |
| `isympred/ml/visualization.py` | 新增 | 可视化模块 (~320 行) |
| `isympred/ml/__init__.py` | 修改 | 导出可视化函数 |
| `data/ml_training/models/pu_model.pkl` | 更新 | 完整参数训练的模型 |
| `data/ml_training/models/plots/` | 新增 | 可视化图表目录 |

### 2.2 生成的文件

```
data/ml_training/models/
├── pu_model.pkl              # 训练好的模型 (n=100)
├── calibrator.pkl            # 概率校准器
├── model_metadata.json       # 元数据
├── training_report.txt       # 训练报告
├── calibration_report.txt    # 校准报告
└── plots/
    ├── feature_importance.png   # 特征重要性图
    └── training_summary.png     # 训练摘要图
```

---

## 3. 完整参数训练结果

使用 `n_estimators=100` 重新训练后的结果：

```
============================================================
PU LEARNING MODEL TRAINING REPORT
============================================================

Timestamp: 2026-01-16T10:19:43.739473

Data Summary:
  Training - P: 206, U: 12353
  Validation - P: 55, U: 3116

Model Configuration:
  n_estimators: 100
  sampling_ratio: 1.0
  calibration: isotonic

Performance:
  Recall@0.5 (validation P): 0.9636
  Recall@0.3 (validation P): 1.0000
  Estimated class prior (π): 0.0757

Feature Importance (Top 5):
  Host_Match_Weight_Max: 0.4220 ± 0.0353
  Adjusted_Score_Max: 0.2973 ± 0.0300
  CLR_Abundance: 0.1200 ± 0.0141
  Rank_By_Abundance: 0.0691 ± 0.0113
  Shannon_Index: 0.0436 ± 0.0078
============================================================
```

### 3.1 与 n=30 对比

| 指标 | n=30 | n=100 | 变化 |
|------|------|-------|------|
| Recall@0.5 | 0.9636 | 0.9636 | 持平 |
| Recall@0.3 | 1.0000 | 1.0000 | 持平 |
| Class Prior (π) | 0.0754 | 0.0757 | +0.04% |
| Host_Match_Weight_Max | 0.4313 | 0.4220 | -2.2% |
| Adjusted_Score_Max | 0.2948 | 0.2973 | +0.8% |

**结论**: 增加迭代次数后，模型性能稳定，特征重要性估计更加稳定（标准差略有下降）。

---

## 4. CLI 命令详解

### 4.1 train-pu 命令

训练 PU Learning 模型。

```bash
isympred train-pu [OPTIONS]

Options:
  -i, --input PATH            训练数据路径 (必需)
  -o, --output PATH           模型输出目录 (默认: data/ml_training/models)
  -n, --n-estimators INTEGER  Bagging 迭代次数 (默认: 100)
  --val-ratio FLOAT           验证集比例 (默认: 0.2)
  --seed INTEGER              随机种子 (默认: 42)
  -v, --verbose               详细输出
  --help                      显示帮助
```

**使用示例**:
```bash
# 基本用法
isympred train-pu -i data/ml_training/processed/merged_training_data.tsv

# 完整参数
isympred train-pu \
    -i data/ml_training/processed/merged_training_data.tsv \
    -o models/ \
    -n 100 \
    --val-ratio 0.2 \
    --seed 42 \
    -v
```

### 4.2 predict-pu 命令

使用训练好的模型进行预测。

```bash
isympred predict-pu [OPTIONS]

Options:
  -i, --input PATH       输入数据路径 (必需)
  -o, --output PATH      输出文件路径 (必需)
  -m, --model-dir PATH   模型目录 (默认: data/ml_training/models)
  -t, --threshold FLOAT  决策阈值 (默认: 0.5)
  --no-calibrate         禁用概率校准
  --help                 显示帮助
```

**使用示例**:
```bash
# 基本用法
isympred predict-pu -i new_data.tsv -o predictions.tsv

# 指定模型和阈值
isympred predict-pu \
    -i new_data.tsv \
    -o predictions.tsv \
    -m models/ \
    -t 0.3
```

**输出列说明**:
| 列名 | 说明 |
|------|------|
| PU_Probability | 预测概率 (0-1) |
| PU_Prediction | 预测标签 (0 或 1) |
| PU_Std | 预测标准差 |
| PU_CI_Lower | 95% 置信区间下界 |
| PU_CI_Upper | 95% 置信区间上界 |
| Confidence_Level | 置信度等级 (Low/Medium-Low/Medium-High/High) |

---

## 5. 可视化模块

### 5.1 模块结构

```python
# isympred/ml/visualization.py

# 主要函数
plot_feature_importance()      # 特征重要性条形图
plot_calibration_curve()       # 校准曲线对比图
plot_probability_distribution() # 概率分布直方图
plot_training_summary()        # 训练摘要综合图
generate_all_plots()           # 生成所有图表
```

### 5.2 使用方法

```python
from isympred.ml import generate_all_plots

# 生成所有图表
plot_paths = generate_all_plots(
    model_dir='data/ml_training/models/',
    output_dir='data/ml_training/models/plots/'
)

# 或单独生成
from isympred.ml import plot_feature_importance

plot_feature_importance(
    feature_importance=[('Feature1', 0.5, 0.1), ('Feature2', 0.3, 0.05)],
    output_path='feature_imp.png'
)
```

**命令行使用**:
```bash
python -m isympred.ml.visualization \
    -m data/ml_training/models/ \
    -o data/ml_training/models/plots/
```

### 5.3 生成的图表

1. **feature_importance.png** - 特征重要性条形图
   - 显示各特征的重要性得分
   - 包含误差棒（标准差）
   - 按重要性降序排列

2. **training_summary.png** - 训练摘要综合图
   - 左上：特征重要性
   - 右上：模型性能指标 (Recall@0.5, Recall@0.3, Class Prior)
   - 左下：数据摘要信息
   - 右下：特征列表

---

## 6. 完整工作流程

### 6.1 从数据到模型

```bash
# Step 1: 准备训练数据 (已在 Phase 2 完成)
# merged_training_data.tsv 包含特征和标签

# Step 2: 训练模型
isympred train-pu \
    -i data/ml_training/processed/merged_training_data.tsv \
    -o data/ml_training/models/ \
    -n 100 \
    -v

# Step 3: 生成可视化
python -m isympred.ml.visualization \
    -m data/ml_training/models/

# Step 4: 使用模型预测
isympred predict-pu \
    -i new_samples.tsv \
    -o predictions.tsv \
    -m data/ml_training/models/
```

### 6.2 Python API 使用

```python
from isympred.ml import PUTrainer, PUPredictor, generate_all_plots

# 训练
trainer = PUTrainer(n_estimators=100, verbose=1)
results = trainer.train(
    data_path='data/ml_training/processed/merged_training_data.tsv',
    output_dir='models/'
)

# 可视化
generate_all_plots('models/', 'models/plots/')

# 预测
predictor = PUPredictor('models/')
result_df = predictor.predict_file(
    input_path='new_data.tsv',
    output_path='predictions.tsv'
)
```

---

## 7. 依赖项更新

### 7.1 必需依赖

```
numpy>=1.21.0
pandas>=1.3.0
scikit-learn>=1.0.0
joblib>=1.1.0
click>=8.0.0
```

### 7.2 可选依赖

```
matplotlib>=3.5.0  # 用于可视化
```

---

## 8. 下一步计划

Phase 3 已完成 CLI 集成和可视化。后续可考虑：

### Phase 4: 高级功能 (可选)
- [ ] 添加交叉验证支持
- [ ] 实现模型比较功能
- [ ] 添加超参数调优
- [ ] 支持增量学习

### Phase 5: 集成与部署 (可选)
- [ ] 与 16S 预测器集成
- [ ] 添加 Web API 接口
- [ ] 编写用户文档
- [ ] 发布到 PyPI

---

## 9. 变更记录

| 日期 | 版本 | 变更内容 |
|------|------|----------|
| 2025-01-16 | v1.0 | Phase 3 完成：CLI 命令、可视化模块、完整参数训练 |

---

## 10. 附录：特征重要性解读

| 特征 | 重要性 | 解读 |
|------|--------|------|
| Host_Match_Weight_Max | 0.4220 | **最重要**：宿主匹配权重是区分真正共生菌的关键 |
| Adjusted_Score_Max | 0.2973 | 调整后的综合得分，综合考虑多种因素 |
| CLR_Abundance | 0.1200 | CLR 转换后的丰度，反映物种在样本中的相对丰度 |
| Rank_By_Abundance | 0.0691 | 丰度排名，高丰度物种更可能是关键共生菌 |
| Shannon_Index | 0.0436 | 样本多样性指数，反映群落复杂度 |
| Evidence_Level_Max | 0.0352 | 证据等级，文献支持程度 |
| Match_Level_Score | 0.0058 | 分类匹配等级得分 |
| DB_Literature_Count | 0.0055 | 数据库文献计数 |

**关键发现**: 宿主匹配权重 (Host_Match_Weight_Max) 贡献了约 42% 的预测能力，说明宿主-共生菌的特异性关系是识别关键共生菌的最重要因素。
