# iSymPred 机器学习训练方案 v2.0

## PU Learning (Positive-Unlabeled Learning) 框架

**版本**: v2.0
**日期**: 2025-01-15
**核心问题**: Positive-Unlabeled Learning

---

## 1. 问题定义

### 1.1 数据本质

我们的标注数据是**部分确认 (Partial Confirmation)** 的结果：

```
样本 SRR123456 中检测到共生菌: A, B, C, D

文献实验验证: 共生菌 A 具有塑料降解功能

标注结果:
  - A + plastic_degradation = 1 (Positive, 实验确认)
  - B + ? = ? (Unlabeled, 未验证)
  - C + ? = ? (Unlabeled, 未验证)
  - D + ? = ? (Unlabeled, 未验证)
```

### 1.2 PU Learning 问题特征

| 类别 | 含义 | 数据来源 |
|------|------|----------|
| **P (Positive)** | 实验确认的 Taxon-Function 对 | 文献标注 |
| **U (Unlabeled)** | 未验证的 Taxon-Function 对 | 样本中其他组合 |

**关键假设**:
- Unlabeled ≠ Negative
- Unlabeled 中可能包含大量"隐藏的正例"
- 传统二分类会将 Unlabeled 错误地当作 Negative

### 1.3 为什么不能用传统分类？

```
传统方法的错误假设:
  Label = 1 → Positive (正确)
  Label = 0 → Negative (错误！应该是 Unlabeled)

后果:
  - 模型学到"没被标注 = 没有功能"
  - 严重低估真实的正例比例
  - 预测结果偏保守，漏掉大量潜在关键共生菌
```

---

## 2. PU Learning 解决方案

### 2.1 方案对比

| 方案 | 原理 | 优点 | 缺点 | 推荐度 |
|------|------|------|------|--------|
| **Two-Step (Spy)** | 用 P 中的"间谍"估计 U 中的负例 | 简单直观 | 需要假设 P 和 U 中正例分布相似 | ⭐⭐⭐ |
| **Bagging PU** | 多次采样 U 作为负例，集成结果 | 稳健，减少噪声 | 计算量大 | ⭐⭐⭐⭐ |
| **Weighted Loss** | 对 U 样本使用较小的负例权重 | 实现简单 | 权重难以确定 | ⭐⭐ |
| **Biased SVM** | 修改 SVM 损失函数 | 理论完善 | 不适合高维特征 | ⭐⭐ |
| **PU Bagging + Calibration** | Bagging + 概率校准 | 最稳健，可解释 | 实现稍复杂 | ⭐⭐⭐⭐⭐ |

### 2.2 推荐方案：PU Bagging + Probability Calibration

**核心思想**:
1. 将 Unlabeled 样本视为"可能的负例"而非"确定的负例"
2. 通过多次采样和集成减少错误标签的影响
3. 输出校准后的概率，反映真实的置信度

---

## 3. 算法设计

### 3.1 PU Bagging 算法

```
Algorithm: PU Bagging for Key Symbiont Identification

Input:
  P = {(x_i, 1)} : 实验确认的正例 (Positive)
  U = {(x_j, ?)} : 未标注样本 (Unlabeled)
  T = 100        : Bagging 迭代次数
  k = |P|        : 每次从 U 中采样的负例数量

Output:
  f(x) : 预测函数，输出 [0, 1] 概率

Procedure:
  models = []
  for t = 1 to T:
    # 1. 从 U 中随机采样 k 个样本作为"假定负例"
    N_t = RandomSample(U, k)

    # 2. 构建训练集: P 为正例, N_t 为负例
    D_t = P ∪ {(x, 0) for x in N_t}

    # 3. 训练基分类器 (Random Forest)
    model_t = RandomForest.fit(D_t)
    models.append(model_t)

  # 4. 集成预测: 取所有模型预测的平均值
  f(x) = (1/T) * Σ model_t.predict_proba(x)

  return f
```

### 3.2 概率校准 (Probability Calibration)

**问题**: PU Bagging 的原始概率可能偏高（因为 U 中包含隐藏正例）

**解决**: 使用 Platt Scaling 或 Isotonic Regression 校准

```python
from sklearn.calibration import CalibratedClassifierCV

# 在验证集上校准概率
calibrated_model = CalibratedClassifierCV(
    base_estimator=pu_bagging_model,
    method='isotonic',  # 或 'sigmoid'
    cv=5
)
```

### 3.3 类先验估计 (Class Prior Estimation)

**目的**: 估计 U 中真实正例的比例 π

**方法**: 使用 Elkan & Noto (2008) 的方法

```
π = E[f(x) | x ∈ U] / E[f(x) | x ∈ P]

其中:
  f(x) = 训练好的分类器对 x 的预测概率
  π = U 中正例的估计比例
```

**用途**:
- 调整预测阈值
- 评估模型性能
- 向审稿人展示数据特性

---

## 4. 实现细节

### 4.1 核心类设计

```python
# isympred/ml/pu_learning.py

class PUBaggingClassifier:
    """
    PU Bagging 分类器

    专门处理 Positive-Unlabeled 学习问题
    """

    def __init__(
        self,
        base_estimator=None,      # 基分类器 (默认 RandomForest)
        n_estimators=100,         # Bagging 迭代次数
        sampling_ratio=1.0,       # U 采样比例 (相对于 P)
        random_state=42
    ):
        pass

    def fit(self, X_positive, X_unlabeled):
        """
        训练 PU Bagging 模型

        Args:
            X_positive: 正例特征矩阵 (实验确认)
            X_unlabeled: 未标注特征矩阵
        """
        pass

    def predict_proba(self, X):
        """返回校准后的概率"""
        pass

    def estimate_class_prior(self, X_unlabeled):
        """估计 U 中正例比例"""
        pass
```

### 4.2 训练流程

```
┌─────────────────────────────────────────────────────────────┐
│                    数据准备阶段                              │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  SRA Samples + Prior Labels                                 │
│         │                                                   │
│         ▼                                                   │
│  ┌─────────────────┐    ┌─────────────────┐                │
│  │ record_predictor│    │  Prior Labels   │                │
│  │ (特征提取)       │    │  (实验确认)     │                │
│  └────────┬────────┘    └────────┬────────┘                │
│           │                      │                          │
│           ▼                      ▼                          │
│  ┌─────────────────────────────────────────┐               │
│  │         Feature Matrix (All Pairs)       │               │
│  │  Taxon | Function | Features... | Label  │               │
│  │  ─────────────────────────────────────── │               │
│  │  A     | plastic  | ...         | 1 (P)  │               │
│  │  B     | plastic  | ...         | ? (U)  │               │
│  │  C     | vitamin  | ...         | ? (U)  │               │
│  │  A     | vitamin  | ...         | ? (U)  │               │
│  └─────────────────────────────────────────┘               │
│                                                             │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                    PU Learning 训练阶段                      │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  Split: P (Label=1) vs U (Label=?)                         │
│         │                                                   │
│         ▼                                                   │
│  ┌─────────────────────────────────────────┐               │
│  │           PU Bagging (T=100)            │               │
│  │  ┌─────────────────────────────────┐    │               │
│  │  │ Iteration t:                    │    │               │
│  │  │  1. Sample N_t from U           │    │               │
│  │  │  2. Train RF on P ∪ N_t         │    │               │
│  │  │  3. Store model_t               │    │               │
│  │  └─────────────────────────────────┘    │               │
│  └─────────────────────────────────────────┘               │
│                              │                              │
│                              ▼                              │
│  ┌─────────────────────────────────────────┐               │
│  │        Probability Calibration          │               │
│  │        (Isotonic Regression)            │               │
│  └─────────────────────────────────────────┘               │
│                              │                              │
│                              ▼                              │
│  ┌─────────────────────────────────────────┐               │
│  │        Class Prior Estimation           │               │
│  │        π = P(Y=1 | U)                   │               │
│  └─────────────────────────────────────────┘               │
│                                                             │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                    输出与评估                                │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  1. Trained PU Model (.pkl)                                │
│  2. Estimated Class Prior (π)                              │
│  3. Feature Importance Ranking                             │
│  4. Calibration Curve                                      │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

---

## 5. 评估策略

### 5.1 PU Learning 专用评估指标

传统的 Accuracy、F1 在 PU 问题中**不适用**（因为没有真正的负例）。

**推荐指标**:

| 指标 | 公式 | 说明 |
|------|------|------|
| **Recall@P** | TP / |P| | 在已知正例中的召回率 |
| **Precision@k** | P@k | Top-k 预测中的精确率 |
| **PU-AUC** | 修正的 AUC | 考虑 U 中隐藏正例 |
| **Ranking Loss** | - | 正例排名是否高于 U |

### 5.2 评估方法

#### 方法 1: Hold-out Positive Validation

```
1. 将 P 分为 P_train (80%) 和 P_val (20%)
2. 在 P_train + U 上训练
3. 在 P_val 上评估 Recall
4. 检查 P_val 中的正例是否被高概率预测
```

#### 方法 2: Cross-Study Validation

```
1. 按 SRA 样本划分（而非随机划分）
2. 确保训练集和测试集来自不同研究
3. 评估模型的泛化能力
```

#### 方法 3: Biological Validation

```
1. 选择高置信度预测 (prob > 0.8)
2. 检查是否有独立文献支持
3. 计算"文献验证率"
```

### 5.3 向审稿人展示的关键图表

1. **Calibration Curve**: 展示预测概率的可靠性
2. **Class Prior Distribution**: 展示 U 中估计的正例比例
3. **Feature Importance**: 展示模型学到的生物学相关特征
4. **Recall@P Curve**: 展示在不同阈值下的正例召回率
5. **Case Studies**: 展示高置信度预测的生物学解释

---

## 6. 应对审稿人的关键论点

### 6.1 "为什么不用传统分类？"

**回答**:
> 我们的标注数据本质上是 Positive-Unlabeled (PU) 数据。传统分类假设未标注样本为负例，这在生物学上是错误的——未被实验验证不等于没有功能。PU Learning 专门处理这种"部分确认"的数据特性，避免了将潜在正例错误地当作负例训练。

### 6.2 "如何保证预测的可靠性？"

**回答**:
> 1. **概率校准**: 使用 Isotonic Regression 校准预测概率，确保输出概率反映真实置信度
> 2. **类先验估计**: 估计未标注数据中的正例比例，提供数据特性的量化描述
> 3. **Bagging 集成**: 100 次采样集成减少单次采样的偏差
> 4. **生物学验证**: 高置信度预测与独立文献的一致性检验

### 6.3 "模型学到了什么？"

**回答**:
> 通过特征重要性分析，模型主要依赖以下生物学相关特征：
> 1. **Evidence_Level_Max**: 文献证据质量（最重要）
> 2. **Host_Match_Weight_Max**: 宿主特异性匹配
> 3. **DB_Literature_Count**: 文献支持数量
> 4. **CLR_Abundance**: 相对丰度（组成性数据校正后）
>
> 这些特征与共生菌功能研究的生物学直觉一致。

### 6.4 "数据量是否足够？"

**回答**:
> 1. PU Bagging 通过多次采样有效利用有限的正例
> 2. 随机森林对小样本具有天然的正则化效果
> 3. 我们报告了置信区间和交叉验证结果，量化了不确定性
> 4. 类先验估计提供了数据稀疏性的量化描述

---

## 7. 代码实现

### 7.1 核心脚本

```
isympred/ml/
├── __init__.py
├── pu_learning.py          # PU Bagging 核心算法
├── feature_builder.py      # 特征构建（复用 record_predictor）
├── trainer.py              # 训练入口
├── predictor.py            # 预测入口
├── evaluator.py            # PU 专用评估指标
└── calibration.py          # 概率校准
```

### 7.2 关键参数

```python
# 推荐参数配置
PU_CONFIG = {
    # PU Bagging 参数
    'n_estimators': 100,        # Bagging 迭代次数
    'sampling_ratio': 1.0,      # U 采样比例

    # 基分类器参数 (Random Forest)
    'rf_n_estimators': 200,
    'rf_max_depth': 10,
    'rf_min_samples_leaf': 2,

    # 概率校准
    'calibration_method': 'isotonic',
    'calibration_cv': 5,

    # 评估
    'validation_split': 0.2,    # P 的验证集比例
    'random_state': 42
}
```

### 7.3 CLI 命令

```bash
# 训练 PU 模型
isympred train-pu \
    --samples-dir data/ml_training/raw_samples/ \
    --prior-labels data/ml_training/prior_labels/key_symbionts.tsv \
    --output-dir data/ml_training/models/ \
    --n-estimators 100

# 预测新样本
isympred predict-pu \
    --input new_sample.tsv \
    --model data/ml_training/models/pu_model.pkl \
    --output predictions.tsv \
    --threshold 0.5

# 评估模型
isympred evaluate-pu \
    --model data/ml_training/models/pu_model.pkl \
    --test-samples data/ml_training/test_samples/ \
    --output evaluation_report.html
```

---

## 8. 输出格式

### 8.1 预测结果

```tsv
Taxon	Function_Tag	PU_Probability	Confidence_Level	Evidence_Support	Interpretation
Buchnera aphidicola	amino_acid_provision	0.92	High	Literature+DB	Strong candidate
Wolbachia	cytoplasmic_incompatibility	0.78	Medium	DB_only	Likely candidate
Serratia marcescens	plastic_degradation	0.65	Medium	Novel	Potential discovery
Lactobacillus	nutrient_provision	0.35	Low	Weak	Uncertain
```

### 8.2 模型报告

```
=== PU Learning Model Report ===

Data Summary:
  - Positive samples (P): 156
  - Unlabeled samples (U): 12,450
  - Estimated class prior (π): 0.08 ± 0.02

Model Performance:
  - Recall@P (validation): 0.89 ± 0.05
  - Precision@100: 0.72
  - PU-AUC: 0.85

Feature Importance (Top 5):
  1. Evidence_Level_Max: 0.23
  2. Host_Match_Weight_Max: 0.18
  3. DB_Literature_Count: 0.15
  4. CLR_Abundance: 0.12
  5. Match_Level_Score: 0.09

Calibration:
  - Brier Score: 0.12
  - Expected Calibration Error: 0.05
```

---

## 9. 参考文献

1. Elkan, C., & Noto, K. (2008). Learning classifiers from only positive and unlabeled data. KDD.
2. Mordelet, F., & Vert, J. P. (2014). A bagging SVM to learn from positive and unlabeled examples. Pattern Recognition Letters.
3. Bekker, J., & Davis, J. (2020). Learning from positive and unlabeled data: A survey. Machine Learning.

---

## 10. 总结

### 为什么这个方案是"当前数据局限性下的最优解"？

1. **正确建模问题**: 将数据正确识别为 PU Learning 问题，而非传统二分类
2. **稳健的算法**: PU Bagging 通过集成学习减少标签噪声的影响
3. **可靠的概率**: 概率校准确保输出置信度的可解释性
4. **量化不确定性**: 类先验估计和置信区间提供不确定性的量化
5. **生物学可解释**: 特征重要性与生物学直觉一致
6. **透明的局限性**: 明确承认数据的部分确认性质，而非假装有完整标注

**核心信息**: 我们没有假装拥有完美的标注数据，而是采用了专门处理"部分确认"数据的 PU Learning 框架，这是在当前数据局限性下最诚实、最科学的方法。
