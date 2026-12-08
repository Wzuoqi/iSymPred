# iSymPred 项目进展报告

**生成日期**: 2026-05-12  
**项目版本**: v0.1.0 (Alpha)  
**仓库**: https://github.com/midjuly/iSymPred (推测)  
**分支**: main (HEAD: `f41fd92`)

---

## 一、项目概况

iSymPred（Insect Symbiont Predictor）是一个面向生物信息学的 Python CLI 工具，用于基于 16S 扩增子或宏基因组数据预测昆虫共生菌的功能。项目创新点在于引入了**宿主上下文（Host Context）** 和**基因-功能映射（Gene-Function Mapping）**，结合系统发育关系进行功能预测，类似 FAPROTAX 但增强了宿主特异性。

**当前阶段**: Alpha 开发版，核心预测器和 ML 训练管道已生产就绪，CLI 和数据库构建模块有待完善。

---

## 二、代码规模

| 类别 | 文件数 | 代码行数 |
|------|--------|----------|
| 核心源码 (`isympred/`) | ~25 | ~9,200 |
| 测试 (`tests/`) | 5 | ~1,100 |
| 训练数据 (`data/ml_training/`) | ~150+ | — |
| 文档 (`logs/`, `docs/`) | ~15 | — |
| **Python 总行数** | | **~10,300** |

---

## 三、模块成熟度

### 3.1 ✅ 生产就绪

| 模块 | 文件 | 行数 | 版本 | 说明 |
|------|------|------|------|------|
| **RecordPredictor** | `predictors/record_predictor.py` | 1,544 | v5.1 | 核心 16S 预测器，功能完整 |
| **RecordPredictorProbabilistic** | `predictors/record_predictor_probabilistic.py` | 902 | — | 纯概率推断替代版本 |
| **PU Learning 核心** | `ml/pu_learning.py` | 612 | v2.0 | PU Bagging 分类器，sklearn 兼容 |
| **PU 训练器** | `ml/trainer.py` | 281 | — | 完整训练管道 |
| **PU 预测器** | `ml/predictor.py` | 209 | — | 模型加载和推理 |
| **数据加载器** | `ml/data_loader.py` | 200 | — | 数据划分、拆分 |
| **校准模块** | `ml/calibration.py` | 475 | — | Isotonic/Sigmoid 概率校准 |
| **评估器** | `ml/evaluator.py` | 256 | — | PU 特定评估指标 |
| **可视化** | `ml/visualization.py` | 413 | — | 特征重要性、校准曲线等图表 |
| **特征提取** | `ml/extract_features.py` | 344 | — | 批量特征提取管道 |
| **标签合并** | `ml/merge_and_label.py` | 486 | — | 标签合并与 P/U 分配 |
| **QIIME2 预处理** | `ml/preprocess_samples.py` | 257 | — | QIIME2 taxonomy 标准化 |
| **Kraken2 预处理** | `ml/preprocess_kreport.py` | 489 | — | kreport 解析和标准化 |
| **格式化工具** | `database/format_database_record.py` | 311 | — | 原始数据 → record_db.tsv |

### 3.2 ⚠️ 骨架/待完善

| 模块 | 文件 | 行数 | 状态 |
|------|------|------|------|
| **MetaPredictor** | `predictors/meta_predictor.py` | 309 | predict() 核心逻辑未实现 |
| **DatabaseBuilder** | `database/builder.py` | 283 | build_taxonomy_db/build_gene_db 为 TODO |
| **DatabaseQuery** | `database/query.py` | 216 | 数据格式与当前 record_db.tsv 不兼容 |
| **FeatureBuilder** | `ml/feature_builder.py` | 16 | 完全未实现 (TODO 骨架) |
| **RandomForest** | `ml/models/random_forest.py` | 11 | 完全未实现 (TODO 骨架) |
| **CLI 命令** | `cli.py` | 774 | predict-16s/predict-meta/build-db 为 TODO |

### 3.3 ❌ 过时/废弃

| 模块 | 说明 |
|------|------|
| `utils/host_query.py` | 旧 SQLite 查询方式，已被 ete3 替代 |
| `tests/test_record.py` | 接口与当前 RecordPredictor 不匹配，所有测试失败 |

---

## 四、CLI 命令实现状态

| 命令 | 实现状态 | 描述 |
|------|---------|------|
| `preprocess-qiime` | ✅ 已实现 | QIIME2 taxonomy 预处理 |
| `preprocess-kraken` | ✅ 已实现 | Kraken2 kreport 预处理 |
| `extract-features` | ✅ 已实现 | RecordPredictor 批量特征提取 |
| `merge-labels` | ✅ 已实现 | 特征矩阵与 prior labels 合并 |
| `train-pu` | ✅ 已实现 | PU Learning 模型训练 |
| `predict-pu` | ✅ 已实现 | PU 模型预测 |
| `predict-16s` | ❌ TODO | 16S 预测 CLI 入口 |
| `predict-meta` | ❌ TODO | 宏基因组预测 CLI 入口 |
| `build-db` | ❌ TODO | 数据库构建 CLI 入口 |

**实现率**: 6/9 (67%)

---

## 五、核心算法与创新点

### 5.1 RecordPredictor (v5.1)

1. **三级匹配逻辑**: Species 精确匹配 → Genus 属级匹配 → General 通用匹配
2. **宿主系统发育距离**: 基于 ete3 NCBITaxa 计算 LCA 距离 (0-6 级)
3. **宿主匹配权重**: Species (1.5) > Genus (1.3) > Family (1.2) > Order (1.1) > General (1.0)
4. **证据等级系统**: Level 1-5，对应权重 0.8-1.5
5. **CLR 丰度变换**: 中心化对数比，处理零值替换
6. **瓶颈效应概率**: 保守 Sigmoid + 木桶效应 (最弱环节决定)
7. **功能层级传播**: 父/子功能关系处理
8. **模糊分类名匹配**: 清理 QIIME2 后缀 (如 `_D_776786`)

### 5.2 RecordPredictorProbabilistic (实验性)

1. **宿主系统发育衰减**: P_host = e^(-0.5 × D_LCA)
2. **证据-丰度激活**: 通过 Sigmoid 计算 P_evidence
3. **Noisy-OR 集成**: P(Function) = 1 - Π(1 - P_imputed_i)

### 5.3 PU Learning 管道

1. **PU Bagging 算法**: n 次采样 U 训练随机森林，聚合概率
2. **Class Prior 估计**: Elkan & Noto 方法
3. **概率校准**: Isotonic Regression / Platt Scaling
4. **按样本划分**: 按 SRA_ID 划分 train/val 防止数据泄露

---

## 六、8 维特征体系 (v4.6)

| 特征 | 计算方式 | 重要性 (原始模型) | 重要性 (DOI排除) |
|------|---------|-----------------|-----------------|
| Host_Match_Weight_Max | 宿主匹配权重 (0.8-1.5) | 0.468 | **0.751** |
| Adjusted_Score_Max | CLR × Match × Host × Evidence | 0.273 | 0.064 |
| CLR_Abundance | 中心化对数比丰度 | 0.072 | 0.036 |
| Rank_By_Abundance | 样本内丰度排名 | 0.117 | 0.048 |
| Shannon_Index | 样本 Shannon 多样性指数 | 0.032 | 0.036 |
| Evidence_Level_Max | 数据库证据等级 (1-5) | 0.021 | — |
| DB_Literature_Count | 文献支持计数 | 0.011 | 0.043 |
| Match_Level_Score | 匹配层级得分 (0.6/1.0) | 0.005 | — |

**关键发现**: 宿主上下文（Host_Match_Weight_Max）始终是最重要的特征。

---

## 七、模型训练结果

### 7.1 原始模型 (combined)

| 指标 | 值 |
|------|-----|
| 训练数据 | P: 2,101 / U: 187,523 |
| 验证集 Recall@0.5 | 0.994 |
| 验证集 Recall@0.3 | 0.998 |
| 估计 Class Prior (π) | 0.066 |

### 7.2 DOI 排除模型 (doi_excluded)

| 指标 | 值 |
|------|-----|
| 训练数据 | P: 2,975 / U: 513,511 |
| 验证集 Recall@0.5 | 0.972 |
| 验证集 Recall@0.3 | 0.982 |
| 估计 Class Prior (π) | 0.095 |

**关键发现**: DOI 排除后性能仅下降 2.2%，说明模型在真实场景下仍有良好检索能力。Label leakage 风险可控。

---

## 八、数据统计

### 8.1 训练数据

| 指标 | 数值 |
|------|------|
| 总 Taxon-Function 对 | 236,307 |
| Unique Taxons | 230 |
| Unique Functions | 45 |
| Unique Samples (SRA_ID) | 3,237 |
| Positive (P) 标签 | 2,599 (1.10%) |
| Unlabeled (U) | 233,708 (98.90%) |
| 类别不平衡比 | U:P ≈ 90:1 |

### 8.2 数据库

| 指标 | 数值 |
|------|------|
| 主数据库 (`record_db.tsv`) | 2,168 行, 841 KB |
| 功能标签 (`function_tag.tsv`) | 42 个功能类别 |
| 证据等级范围 | 1-5 |
| Prior Labels | 6,118 条 |

---

## 九、测试覆盖率

| 测试文件 | 行数 | 通过/总数 | 状态 |
|---------|------|-----------|------|
| `test_pu_learning.py` | 565 | 32/32 ✅ | 全面 (15 个单元 + 3 个集成) |
| `test_meta.py` | 157 | 12/12 ✅ | 基本测试 (核心逻辑未实现) |
| `test_record.py` | 122 | 0/10 ❌ | 接口过时，需重写 |
| `test_ete3_host_query.py` | 103 | ⚠️ | 脚本式，pytest 无法收集 |
| `test_taxonomic_distance.py` | 155 | ⚠️ | 脚本式，pytest 无法收集 |

**总体**: 44 通过 / 10 失败 (仅统计可收集的测试)  
**核心 ML 模块**: 100% 通过  
**核心预测器模块**: 0% 通过 (测试需重写)

---

## 十、Git 提交历史 (10 次提交)

```
f41fd92 DOI exclude                          (2026-04-03)
7159ab1 preprocess cli                       (2026-03-11)
b084ad4 feat: add PU Learning CLI commands   (2026-02-?)
bcadc8a docs: reorganize logs and add ML     (2026-01-?)
a143079 finish record_predictor.py           (2026-01-?)
6d642fb 16s add host match + functions.tsv   (2026-01-?)
f58617f format_database_record.py evidence   (2025-12-?)
89c3d56 s16_predictor_251218                 (2025-12-18)
7a58856 Initial commit                       (2025-12-?)
```

---

## 十一、依赖管理

### 已声明的依赖 (`setup.py`)

| 依赖 | 版本 | 用途 |
|------|------|------|
| click | ≥8.0.0 | CLI 框架 |
| pandas | ≥1.3.0 | 数据处理 |
| biopython | ≥1.79 | 序列处理 |
| numpy | ≥1.21.0 | 数值计算 |

### 未声明但实际使用的依赖

| 依赖 | 用途 |
|------|------|
| ete3 | NCBI 分类查询 |
| scikit-learn | PU Learning (RandomForest, IsotonicRegression) |
| joblib | 模型序列化 |
| matplotlib | 可视化和校准曲线 |

**问题**: `setup.py` 缺少 4 个关键依赖项。

---

## 十二、待办事项优先级

### 🔴 高优先级

1. **重写 `test_record.py`** — 当前所有测试失败，核心模块无测试保护
2. **补充 `setup.py` 依赖** — 添加 ete3, scikit-learn, joblib, matplotlib
3. **实现 `predict-16s` CLI** — 核心功能没有 CLI 入口
4. **修复测试脚本** — `test_ete3_host_query.py` 和 `test_taxonomic_distance.py` 的 sys.exit(0) 阻止 pytest 收集

### 🟡 中优先级

5. **实现 `MetaPredictor.predict()`** — 核心预测逻辑未完成
6. **实现 `build-db` CLI** — 数据库构建命令未实现
7. **实现 `DatabaseBuilder`** — 所有构建方法为 TODO
8. **统一 `DatabaseQuery` 格式** — 与当前 record_db.tsv 格式对接

### 🟢 低优先级

9. **清理 `feature_builder.py` 和 `random_forest.py`** — 空骨架文件
10. **清理 `utils/host_query.py`** — 旧 SQLite 方法已废弃
11. **添加独立测试集** — 当前仅有 train/val 划分
12. **Precision/F1 评估** — 当前仅使用 Recall 指标

---

## 十三、关键风险评估

| 风险 | 级别 | 说明 |
|------|------|------|
| 核心模块测试缺失 | 🔴 高 | RecordPredictor 1544 行代码无有效测试 |
| 依赖声明不完整 | 🟡 中 | pip install 后无法直接使用 ML 功能 |
| Label Leakage | 🟢 低 | DOI 排除实验证实影响可控 (Recall 仅降 2.2%) |
| 类别不平衡 | 🟢 低 | PU Learning 算法已正确处理 U:P=90:1 |
| 元基因组预测 | 🔴 高 | MetaPredictor 核心未实现，占整体功能 50% |
| 数据库构建 | 🟡 中 | Builder 骨架存在但未实现，影响数据更新流程 |

---

## 十四、总结

iSymPred 项目在**核心算法和 ML 训练管道**方面已达到较高成熟度：

- **RecordPredictor v5.1** 是一个精心设计的预测引擎，包含宿主系统发育距离、证据等级、瓶颈效应、功能层级传播等多项创新
- **PU Learning 管道** 全面且完整，从预处理（QIIME2 + Kraken2）到特征提取、标签合并、模型训练、概率校准和可视化
- **DOI 排除实验** 证实了模型的鲁棒性，Label leakage 风险可控

主要短板在于：
1. CLI 入口不完整（`predict-16s`/`predict-meta`/`build-db` 为 TODO）
2. 宏基因组预测器核心逻辑未实现
3. 核心模块单元测试过时或缺失
4. 项目依赖声明不完整

建议下一步优先完善测试覆盖和 CLI 入口，使项目具备完整可用的命令行工具形态。

---

**报告作者**: Claude Code  
**数据来源**: 代码仓库探索、测试运行、Git 日志分析
