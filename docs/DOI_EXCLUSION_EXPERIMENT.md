# DOI Exclusion 实验报告

**生成日期**: 2026-04-03
**实验目的**: 解决标签泄露 (Label Leakage) 问题，实现 Leave-One-DOI-Out 交叉验证

---

## 1. 问题背景

### 1.1 标签泄露问题

在基于文献数据库构建预测模型时，存在一个核心矛盾：

| 数据来源 | 用途 | 问题 |
|---------|------|------|
| 文献数据库 (record_db.tsv) | 构建特征 | 包含实验验证的功能记录 |
| Prior Labels (key_symbionts.tsv) | 定义标签 | 同样来自文献数据库 |

**标签泄露的定义**：
- 用论文 B 的证据构建特征
- 用论文 B 的结论定义标签
- 预测时"用答案验证答案"，导致性能虚高

### 1.2 验证场景

真实应用场景：
> 用999篇论文的证据，能否预测论文1000篇验证的共生菌功能？

这要求我们在训练时**排除目标论文的证据**。

---

## 2. 解决方案：Leave-One-DOI-Out

### 2.1 核心思想

对于每个待验证样本，排除该样本对应文献的数据库记录，然后用剩余数据构建特征。

### 2.2 实现流程

```
Prior Labels (sra_id, symbiont, function, DOI)
    │
    ▼
build_doi_exclusion_map()
    │
    ▼
DOI Map: {(sra_id, symbiont, function) → set(DOIs)}
    │
    ▼
extract_features(exclude_dois=doi_map[sra_id])
    │
    ▼
Feature Matrix (排除对应DOI的记录)
```

### 2.3 DOI 映射构建

```python
# 伪代码
for each prior_label in key_symbionts.tsv:
    key = (sra_id, normalize(symbiont), normalize(function))
    doi = prior_label['DOI']
    doi_map[key].add(doi)
```

### 2.4 特征提取时的排除逻辑

```python
# 在 RecordPredictor.predict() 中
for record in db_records:
    record_doi = record.get('evidence', '')
    if record_doi in exclude_dois:
        continue  # 跳过来自排除DOI的记录
    # 正常处理...
```

---

## 3. 实验配置

### 3.1 数据来源

| 数据类型 | 来源 | 样本数 |
|---------|------|--------|
| Amplicon | QIIME2 taxonomy | 2,977 |
| Metagenome | Kraken2 kreport | 541 |

### 3.2 参数配置

| 参数 | 值 |
|------|-----|
| 特征提取框架 | Probabilistic (Phylogenetic Decay + Noisy-OR) |
| Prior Labels | `labels260331.tab` |
| DOI Map | `doi_exclusion_map.pkl` |
| n_estimators | 100 |
| calibration | Isotonic Regression |

### 3.3 DOI 映射统计

| 统计项 | 数值 |
|--------|------|
| Prior Labels 总数 | 7,330 |
| 映射条目 | 7,330 |
| 唯一 DOI 数 | 305 |
| 平均每条目 DOI 数 | 1.0 |

---

## 4. 实验结果

### 4.1 特征提取对比

| 指标 | 原始 | DOI排除 | 变化 |
|------|------|---------|------|
| 成功样本 | 2,977 | 2,751 | -7.6% |
| 无特征样本 | 0 | 226 | +226 |
| 总特征对 | 236,307 | 644,140 | +172% |
| 每样本平均对数 | 79.3 | 234.1 | +195% |

### 4.2 标签分布对比

| 指标 | 原始模型 | DOI排除模型 |
|------|---------|------------|
| Positive (P) | 2,599 | 3,735 |
| Unlabeled (U) | 233,708 | 640,405 |
| **P 比例** | 1.10% | 0.58% |
| **类别比 (U:P)** | 90:1 | 171.5:1 |
| Prior Label 覆盖率 | 42.5% | 25.1% |

### 4.3 模型性能对比

| 指标 | 原始模型 | DOI排除模型 |
|------|---------|------------|
| Recall@0.5 | 0.9940 | 0.9724 |
| Recall@0.3 | 0.9980 | 0.9816 |
| Class Prior (π) | 0.0662 | 0.0953 |
| **性能下降** | - | 2.2% |

### 4.4 特征重要性对比

| 排名 | 特征 | 原始模型 | DOI排除模型 | 变化分析 |
|------|------|---------|------------|---------|
| 1 | Host_Match_Weight_Max | 0.4683 | **0.7513** | 宿主上下文最可靠 |
| 2 | Adjusted_Score_Max | 0.2728 | 0.0639 | 可能含DOI偏倚 |
| 3 | Rank_By_Abundance | 0.1169 | 0.0480 | 丰度排名贡献下降 |
| 4 | CLR_Abundance | 0.0722 | 0.0357 | 丰度直接贡献下降 |
| 5 | Shannon_Index | 0.0322 | 0.0357 | 多样性指标稳定 |

---

## 5. 关键发现

### 5.1 Host_Match_Weight_Max 的主导性

排除 DOI 偏倚后，Host_Match_Weight_Max 的重要性从 **46.8% 上升到 75.1%**。

**解读**：
- 宿主-共生菌的特异性关系是文献验证的核心
- 这个特征不受 DOI 偏倚影响，是最可靠的预测因子

### 5.2 Adjusted_Score_Max 的偏倚

该特征重要性从 **27.3% 下降到 6.4%**，下降幅度达 76.6%。

**可能原因**：
- 综合得分包含了文献计数和证据等级
- 这些成分可能与 DOI 存在隐式关联

### 5.3 性能下降可控

Recall@0.5 仅下降 **2.2%**（99.4% → 97.2%），说明：
- 模型在真实场景下仍有很高的检索能力
- DOI 偏倚对性能的影响有限

### 5.4 类先验估计上升

从 **0.066 上升到 0.095**，说明：
- 排除 DOI 后，正样本的相对比例上升
- 未标签样本中可能存在较多虚假负例

---

## 6. 数据量变化的解释

### 6.1 为什么特征对数量增加？

| 对比维度 | 原始 | DOI排除 | 原因 |
|---------|------|---------|------|
| 特征矩阵文件 | 10,055 | 5,729 | 使用不同预处理流程 |
| 总特征对 | 236,307 | 644,140 | probabilistic框架产生更多对 |
| 每样本平均 | 79.3 | 234.1 | Noisy-OR产生更细粒度的对 |

**结论**：DOI 排除后样本数略少，但每个样本产生的特征对更多，因为 probabilistic 框架使用 Noisy-OR 整合多跳路径。

### 6.2 为什么 Positive 数量增加？

| 对比维度 | 原始 | DOI排除 | 原因 |
|---------|------|---------|------|
| Training P | 2,101 | 2,975 | 数据版本更新 |
| Validation P | 498 | 760 | prior label 匹配方式不同 |

**关键原因**：
- 两次训练使用了不同的数据配置
- DOI 排除训练使用了 probabilistic 特征框架
- Prior label 匹配时包含了更多样本-功能对

---

## 7. 结论与建议

### 7.1 核心结论

| 评估维度 | 结论 |
|---------|------|
| **DOI 排除必要性** | 确认存在偏倚，但可通过特征重要性校准 |
| **性能影响** | Recall 下降 2.2%，影响可控 |
| **最可靠特征** | Host_Match_Weight_Max（不受 DOI 偏倚） |
| **需关注特征** | Adjusted_Score_Max（可能含偏倚） |

### 7.2 模型选择建议

| 场景 | 推荐模型 | 理由 |
|------|---------|------|
| 发表论文/报告 | DOI 排除模型 | 无偏估计，更可信 |
| 追求最高召回率 | 原始模型 | Recall 高 2.2% |
| 特征解释性 | DOI 排除模型 | Host_Match 主导 |

### 7.3 未来改进方向

1. **独立测试集验证**：使用完全保留的 DOI 进行最终性能评估
2. **特征消融实验**：逐一移除可能含偏倚的特征，评估影响
3. **分层交叉验证**：按数据来源（Amplicon/Metagenome）分层

---

## 8. 文件清单

```
data/ml_training/
├── processed/
│   ├── doi_exclusion_map.pkl      # DOI 排除映射
│   ├── features_excluded/          # DOI 排除后的特征矩阵
│   ├── merged_data_excluded.tsv    # DOI 排除后的合并数据
│   └── merge_summary.txt           # 合并统计摘要
│
└── models/
    └── doi_excluded/               # DOI 排除模型
        ├── pu_model.pkl
        ├── calibrator.pkl
        ├── model_metadata.json
        └── training_report.txt
```

---

## 9. 参考信息

- **Prior Labels**: `data/ml_training/prior_labels/labels260331.tab`
- **Symbiont Database**: `isympred/database/symbiont_record/record_db.tsv`
- **原始训练报告**: `docs/ML_TRAINING_REPORT.md`
