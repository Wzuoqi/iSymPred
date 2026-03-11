# Phase 1 实现日志：PU Learning 核心算法

**版本**: v1.0
**日期**: 2025-01-15
**状态**: ✅ 已完成

---

## 1. 实现概述

Phase 1 完成了 PU Learning 的核心算法实现，包括：

1. **PUBaggingClassifier** - PU Bagging 核心分类器
2. **ProbabilityCalibrator** - 概率校准模块
3. **单元测试** - 32 个测试用例全部通过

---

## 2. 文件变更

### 2.1 新增/修改的文件

| 文件 | 状态 | 说明 |
|------|------|------|
| `isympred/ml/pu_learning.py` | 重写 | PU Bagging 核心算法实现 |
| `isympred/ml/calibration.py` | 重写 | 概率校准模块实现 |
| `isympred/ml/__init__.py` | 修改 | 更新模块导出 |
| `tests/test_pu_learning.py` | 新增 | 单元测试（32个测试用例） |

### 2.2 代码行数统计

```
isympred/ml/pu_learning.py:   ~610 行
isympred/ml/calibration.py:   ~475 行
tests/test_pu_learning.py:    ~450 行
----------------------------------------
总计:                         ~1535 行
```

---

## 3. PUBaggingClassifier 详细设计

### 3.1 类结构

```python
class PUBaggingClassifier(BaseEstimator, ClassifierMixin):
    """
    PU Bagging 分类器

    继承自 sklearn 的 BaseEstimator 和 ClassifierMixin，
    兼容 sklearn 的 API 规范。
    """

    # 初始化参数
    def __init__(
        self,
        n_estimators=100,        # Bagging 迭代次数
        sampling_ratio=1.0,      # U 采样比例
        base_estimator_params=None,  # 基分类器参数
        random_state=None,       # 随机种子
        n_jobs=1,                # 并行数
        verbose=0                # 详细程度
    )

    # 核心方法
    def fit(X_positive, X_unlabeled)  # 训练
    def predict_proba(X)              # 预测概率
    def predict(X, threshold=0.5)     # 预测标签
    def predict_with_uncertainty(X)   # 带不确定性的预测
    def estimate_class_prior(X_p, X_u)  # 估计类先验

    # 辅助方法
    def get_feature_importance_ranking(feature_names)
    def save(filepath)
    def load(filepath)
```

### 3.2 算法流程

```
输入:
  P = 正例样本 (实验确认)
  U = 未标注样本
  T = 迭代次数 (默认 100)
  k = 每次从 U 采样的数量 (默认 = |P|)

训练过程:
  for t = 1 to T:
    1. 从 U 中随机采样 k 个样本作为"假定负例" N_t
    2. 构建训练集: D_t = P ∪ N_t
    3. 训练 Random Forest 分类器 f_t
    4. 存储 f_t

预测过程:
  f(x) = (1/T) * Σ f_t(x)  # 取所有模型预测的平均值
```

### 3.3 关键特性

1. **Bagging 集成**: 通过多次采样减少标签噪声的影响
2. **类别平衡**: 使用 `class_weight='balanced'` 处理类别不平衡
3. **不确定性估计**: 提供预测的标准差和 95% 置信区间
4. **类先验估计**: 使用 Elkan & Noto (2008) 方法估计 U 中正例比例
5. **特征重要性**: 聚合所有基分类器的特征重要性

### 3.4 基分类器配置

```python
default_params = {
    'n_estimators': 100,      # RF 树的数量
    'max_depth': 10,          # 最大深度
    'min_samples_leaf': 2,    # 叶节点最小样本数
    'n_jobs': -1,             # 使用所有 CPU
    'class_weight': 'balanced'  # 类别平衡
}
```

---

## 4. ProbabilityCalibrator 详细设计

### 4.1 类结构

```python
class ProbabilityCalibrator:
    """
    概率校准器

    支持两种校准方法:
    - isotonic: 等渗回归 (推荐)
    - sigmoid: Platt 缩放
    """

    def __init__(method='isotonic', cv=5)
    def fit(y_true, y_prob)
    def calibrate(y_prob)
    def fit_calibrate(y_true, y_prob)
```

### 4.2 校准指标

| 指标 | 说明 | 理想值 |
|------|------|--------|
| Brier Score | 预测的均方误差 | 越低越好 |
| ECE | 期望校准误差 | 越低越好 |
| MCE | 最大校准误差 | 越低越好 |

### 4.3 辅助函数

```python
# 校准 PU 模型
calibrate_pu_model(model, X_val, y_val, method='isotonic')

# 计算校准指标
compute_calibration_metrics(y_true, y_prob, n_bins=10)

# 绘制校准曲线
plot_calibration_curve(y_true, y_prob, y_prob_calibrated, output_path)

# 生成校准报告
generate_calibration_report(y_true, y_prob, y_prob_calibrated, output_dir)
```

---

## 5. 单元测试覆盖

### 5.1 测试类别

| 测试类 | 测试数量 | 说明 |
|--------|----------|------|
| TestPUBaggingClassifier | 15 | 核心分类器测试 |
| TestTrainPUBagging | 1 | 便捷函数测试 |
| TestProbabilityCalibrator | 8 | 校准器测试 |
| TestCalibrationMetrics | 2 | 校准指标测试 |
| TestGenerateCalibrationReport | 3 | 报告生成测试 |
| TestIntegration | 3 | 集成测试 |
| **总计** | **32** | **全部通过** |

### 5.2 关键测试用例

1. **test_reproducibility**: 验证相同随机种子产生相同结果
2. **test_class_prior_estimation**: 验证类先验估计的合理性
3. **test_hidden_positives_detection**: 验证模型能识别隐藏的正例
4. **test_full_pipeline**: 验证完整的 PU Learning + 校准流程

### 5.3 测试运行结果

```
======================== 32 passed in 82.59s (0:01:22) =========================
```

---

## 6. 使用示例

### 6.1 基本用法

```python
from isympred.ml import PUBaggingClassifier

# 准备数据
X_positive = ...  # 实验确认的正例特征
X_unlabeled = ... # 未标注样本特征

# 训练模型
clf = PUBaggingClassifier(
    n_estimators=100,
    sampling_ratio=1.0,
    random_state=42,
    verbose=1
)
clf.fit(X_positive, X_unlabeled)

# 预测
proba = clf.predict_proba(X_new)[:, 1]  # 正例概率
y_pred = clf.predict(X_new, threshold=0.5)  # 二分类预测
```

### 6.2 带不确定性的预测

```python
mean_proba, std_proba, ci_95 = clf.predict_with_uncertainty(X_new)

# 输出示例
# mean_proba: [0.85, 0.32, 0.67, ...]
# std_proba:  [0.05, 0.12, 0.08, ...]
# ci_95:      [[0.76, 0.92], [0.15, 0.48], ...]
```

### 6.3 概率校准

```python
from isympred.ml import ProbabilityCalibrator

# 获取未校准的预测
y_prob = clf.predict_proba(X_val)[:, 1]

# 校准
calibrator = ProbabilityCalibrator(method='isotonic')
y_prob_calibrated = calibrator.fit_calibrate(y_val, y_prob)

# 生成报告
from isympred.ml import generate_calibration_report
report = generate_calibration_report(
    y_val, y_prob, y_prob_calibrated,
    output_dir='./calibration_results/'
)
```

### 6.4 特征重要性分析

```python
feature_names = [
    'CLR_Abundance', 'Match_Level_Score', 'Host_Match_Weight_Max',
    'Evidence_Level_Max', 'Adjusted_Score_Max', 'DB_Literature_Count',
    'Shannon_Index', 'Rank_By_Abundance'
]

ranking = clf.get_feature_importance_ranking(feature_names)

for name, importance, std in ranking:
    print(f"{name}: {importance:.4f} ± {std:.4f}")
```

---

## 7. 依赖项

### 7.1 必需依赖

```
numpy>=1.21.0
scikit-learn>=1.0.0
joblib>=1.1.0
```

### 7.2 可选依赖

```
matplotlib>=3.5.0  # 用于绘制校准曲线
```

---

## 8. 下一步计划

Phase 1 已完成核心算法实现，下一步需要：

### Phase 2: 数据加载与训练流程
- [ ] 实现 `data_loader.py` - 加载 merged_training_data.tsv
- [ ] 实现 `trainer.py` - 完整训练流程
- [ ] 实现 `predictor.py` - 预测流程

### Phase 3: 评估与 CLI
- [ ] 实现 `evaluator.py` - PU 专用评估指标
- [ ] 添加 CLI 命令 (`train-pu`, `predict-pu`)

### Phase 4: 实际训练
- [ ] 使用真实数据训练模型
- [ ] 生成模型报告
- [ ] 保存训练好的模型

---

## 9. 参考文献

1. Mordelet, F., & Vert, J. P. (2014). A bagging SVM to learn from positive and unlabeled examples. *Pattern Recognition Letters*.

2. Bekker, J., & Davis, J. (2020). Learning from positive and unlabeled data: A survey. *Machine Learning*.

3. Elkan, C., & Noto, K. (2008). Learning classifiers from only positive and unlabeled data. *KDD*.

4. Niculescu-Mizil, A., & Caruana, R. (2005). Predicting good probabilities with supervised learning. *ICML*.

---

## 10. 变更记录

| 日期 | 版本 | 变更内容 |
|------|------|----------|
| 2025-01-15 | v1.0 | 初始实现：PUBaggingClassifier, ProbabilityCalibrator, 单元测试 |
