# Phase 2 实现日志：数据加载与训练流程

**日期**: 2025-01-15
**状态**: ✅ 已完成

---

## 1. 实现内容

| 模块 | 文件 | 功能 |
|------|------|------|
| 数据加载 | `data_loader.py` | 加载训练数据，划分 P/U |
| 训练器 | `trainer.py` | 完整训练流程 |
| 预测器 | `predictor.py` | 加载模型并预测 |
| 评估器 | `evaluator.py` | PU 专用评估指标 |

---

## 2. 关键功能

### 2.1 数据加载 (`data_loader.py`)
- `load_training_data()`: 加载 merged_training_data.tsv
- `split_positive_unlabeled()`: 划分 P 和 U
- `train_val_split_by_sample()`: 按 SRA_ID 划分避免数据泄露

### 2.2 训练器 (`trainer.py`)
- `PUTrainer.train()`: 完整流程（加载→训练→校准→保存）
- 自动生成训练报告和校准报告
- 保存模型、校准器、元数据

### 2.3 预测器 (`predictor.py`)
- `PUPredictor`: 加载模型并预测
- 支持概率校准和不确定性估计
- 输出置信度等级

### 2.4 评估器 (`evaluator.py`)
- `recall_at_positive()`: 正例召回率（核心指标）
- `precision_at_k()`: Top-k 精确率
- `ranking_score()`: 排序质量

---

## 3. 训练结果

使用真实数据训练（n_estimators=30 测试）：

```
Data Summary:
  Training - P: 206, U: 12353
  Validation - P: 55, U: 3116

Performance:
  Recall@0.5: 0.9636 (96.4% 的正例被正确识别)
  Recall@0.3: 1.0000 (100%)
  Class Prior (π): 0.0754 (估计 U 中约 7.5% 是隐藏正例)

Feature Importance (Top 3):
  1. Host_Match_Weight_Max: 0.4313 (宿主匹配最重要)
  2. Adjusted_Score_Max: 0.2948
  3. CLR_Abundance: 0.1172
```

---

## 4. 生成的文件

```
data/ml_training/models/
├── pu_model.pkl           # 训练好的模型 (9.4M)
├── calibrator.pkl         # 概率校准器
├── model_metadata.json    # 元数据00
├── training_report.txt    # 训练报告
└── calibration_report.txt # 校准报告
```

---

## 5. 使用方法

```bash
# 训练
python -m isympred.ml.trainer \
    -i data/ml_training/processed/merged_training_data.tsv \
    -o data/ml_training/models/ \
    -n 100

# 预测
python -m isympred.ml.predictor \
    -m data/ml_training/models/ \
    -i new_data.tsv \
    -o predictions.tsv
```

---

## 6. 下一步

- [ ] 使用完整参数（n_estimators=100）重新训练
- [ ] 添加 CLI 命令到 `cli.py`
- [ ] 生成可视化图表（需安装 matplotlib）
