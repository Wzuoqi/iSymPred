# iSymPred 算法现存问题与改进方案

**创建日期**: 2026-04-02
**版本**: v0.1.0

---

## 1. 问题：训练集与数据库覆盖度不匹配

### 1.1 问题描述

部分共生菌（如 Staphylococcus）在 symbiont 数据库中有大量功能记录，但在 PU 模型训练集中没有任何 P（Positive）标签。这导致当新组学数据中出现这些共生菌时，PU 模型难以准确预测其功能。

### 1.2 数据现状

| Taxon | 数据库功能记录数 | 训练集 P 标签数 | 训练集 U 标签数 |
|-------|-----------------|----------------|----------------|
| Staphylococcus | 17 | 0 | 7,618 |
| Streptococcus | 5 | 0 | 3,401 |
| Enterococcus | 12 | 0 | 2,785 |
| Corynebacterium | 8 | 0 | 5,849 |
| ... | ... | ... | ... |

### 1.3 问题根因

**根本原因**: prior labels 数据源与 symbiont 数据库的覆盖度不同

- prior labels 来源于 SRA 元数据中的宿主-共生菌关联记录
- symbiont 数据库功能记录来源于文献挖掘
- 两者并非一一对应，导致部分有文献记录的共生菌在 prior labels 中无对应样本

**影响机制**:
```
┌─────────────────────────────────────────────────────────────┐
│ PU 模型的知识 = 从 P 样本学习特征模式                       │
│                                                             │
│ Staphylococcus 没有任何 P 样本 → 模型未学习到其特征模式      │
│ 即使数据库有 17 条功能记录 → 模型仍可能预测为低概率          │
└─────────────────────────────────────────────────────────────┘
```

### 1.4 具体影响

| 场景 | PU 模型预测 | 期望结果 | 差异原因 |
|------|------------|---------|---------|
| Burkholderia + insect protection | 高概率 P | 高概率 P | 训练集有充足 P 样本 |
| Staphylococcus + pesticide metabolization | 低概率 P | 高概率 P（数据库有记录）| 训练集无 P 样本 |

---

## 2. 改进方案

### 2.1 方案一：Hybrid Prediction（混合预测）

**核心思想**: 在现有 PU 模型框架上叠加数据库直接查询，对不同来源的预测结果进行加权融合

**实现逻辑**:
```
当给定 (Taxon, Function) 进行预测时：

1. PU_Model_Prob = PU_Model.predict(Taxon, Function)  # PU 模型预测概率

2. 如果 Taxon 在训练集中有 P 样本：
   → 信任 PU_Model_Prob
   → Final_Prob = PU_Model_Prob

3. 如果 Taxon 在训练集中无 P 样本（全部为 U）：
   → 检查 DB_Record 是否存在该 (Taxon, Function)
   → 如果存在：使用 DB_Score 计算补充概率
   → Final_Prob = max(PU_Model_Prob, DB_Based_Prob)
```

**DB_Score 计算公式**:
```
DB_Probability = Evidence_Weight × Host_Match_Weight × Normalized_CLR_Score
```

**优点**:
- 保持 PU 模型的原有能力
- 对无 P 标签但有数据库记录的 Taxon 进行合理预测
- 无需重新训练模型

**缺点**:
- 引入了额外的数据库查询逻辑
- DB_Probability 与 PU_Probability 的尺度可能不一致

**优先级**: 高

---

### 2.2 方案二：补充伪标签（Pseudo Labels）

**核心思想**: 从 symbiont 数据库记录生成"伪标签"，扩展训练集

**实现逻辑**:
```
对于数据库中 evidence_level >= 3 的记录：
   生成伪标签 P

例如：
   Staphylococcus + pesticide metabolization + evidence_level=2
   → 标记为 P (伪标签)
```

**风险**:
- 可能引入噪声（文献记录不等于实际检测到）
- 需要人工审核哪些 evidence_level 可以接受

**优先级**: 中

---

### 2.3 方案三：Prioritized Prediction Mode（优先级预测模式）

**核心思想**: 添加 fallback 逻辑，当 PU 模型预测概率低于阈值时，检查数据库

**实现逻辑**:
```
Threshold = 0.5  # 可配置

PU_Prob = PU_Model.predict(Taxon, Function)

if PU_Prob >= Threshold:
    Final_Prob = PU_Prob
    Source = "PU_Model"
else:
    DB_Record = query_database(Taxon, Function)
    if DB_Record exists:
        DB_Prob = calculate_db_probability(DB_Record)
        Final_Prob = max(PU_Prob, DB_Prob)
        Source = "Database_Fallback"
    else:
        Final_Prob = PU_Prob
        Source = "PU_Model_NoDB"
```

**优点**:
- 实现简单，只需在预测层添加 fallback 逻辑
- 不影响现有 PU 模型

**缺点**:
- 需要仔细调优 Threshold 参数

**优先级**: 高

---

### 2.4 方案四：分离建模（Stratified Modeling）

**核心思想**: 分别对有 P 标签和无 P 标签的 Taxon 构建不同的预测模型

**实现逻辑**:
```
1. Taxon_With_P: 使用标准 PU Bagging 训练
2. Taxon_Without_P: 使用基于数据库权重的评分系统
3. 预测时根据 Taxon 类别选择对应模型
```

**优点**:
- 明确区分两类 Taxon 的预测策略
- 模型可解释性更强

**缺点**:
- 需要维护两套模型
- 增加了系统复杂度

**优先级**: 低（实现复杂度高）

---

## 3. 其他已知问题

### 3.1 标签不平衡

**现状**: U:P ≈ 90:1

**影响**: PU 模型可能过度保守，导致 Precision 高但 Recall 不足

**建议**: 在评估指标中增加 PR-AUC 和 F1-score

### 3.2 缺乏独立测试集

**现状**: 仅使用 train/val 划分，无独立测试集

**影响**: 无法准确评估模型的泛化能力

**建议**: 预留 10-20% 数据作为独立测试集

### 3.3 宿主匹配逻辑的宿主覆盖度

**现状**: 部分昆虫宿主无法在 NCBI Taxonomy 中精确定位

**影响**: 无法获取准确的宿主分类信息，导致 Host_Match_Weight 降级

**建议**: 扩展本地宿主数据库或使用模糊匹配

---

## 4. 问题优先级矩阵

| 问题 | 影响范围 | 紧迫度 | 推荐方案 | 状态 |
|------|---------|-------|---------|------|
| 训练集与数据库覆盖度不匹配 | 中等（影响部分共生菌） | 高 | 方案一或方案三 | 待实现 |
| 标签严重不平衡 | 高（影响整体模型） | 中 | 调整 sampling_ratio | 待评估 |
| 缺乏独立测试集 | 中等 | 低 | 预留测试数据 | 待实现 |
| 宿主匹配覆盖度不足 | 低 | 低 | 扩展本地数据库 | 长期规划 |

---

## 5. 行动计划

### 短期（1-2 周）
- [ ] 实现方案三（Prioritized Prediction Mode）作为快速修复
- [ ] 在预测输出中标记预测来源（PU_Model / Database_Fallback）

### 中期（1 个月）
- [ ] 评估方案一的可行性
- [ ] 设计 DB_Probability 与 PU_Probability 的尺度对齐方法
- [ ] 补充独立测试集，完成完整评估

### 长期
- [ ] 考虑方案二（伪标签）的可行性
- [ ] 探索更多prior labels数据源

---

## 6. 参考文件

- **Symbiont Database**: `isympred/database/symbiont_record/record_db.tsv`
- **Prior Labels**: `data/ml_training/prior_labels/labels260331.tab`
- **Training Data**: `data/ml_training/combined/merged_training_data.tsv`
- **Taxon Statistics**: `docs/taxon_statistics.csv`
- **ML Training Report**: `docs/ML_TRAINING_REPORT.md`
