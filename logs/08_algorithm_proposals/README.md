# 08_algorithm_proposals — 备选算法方向提案（不含实现）

**创建日期**: 2026-10-18
**性质**: 设计提案 / 预研论证。所有方向均基于当前仓库的真实数据资产设计，不涉及代码改动。
**目标期刊**: Bioinformatics (Oxford)、Briefings in Bioinformatics (BIB)
**配套文档**: 每个方向一份独立 Markdown 报告（本目录下 01–07）；参考文献与代码库汇总见 [00_references_and_repos.md](00_references_and_repos.md)（2026-10-18 联网核实，标注 ✅/⚠️ 状态）；LLM 咨询提示词工具包见 [08_llm_consultation_prompt.md](08_llm_consultation_prompt.md)（§〇 精简版日常用；完整版 + 红队/深挖/英文变体 + 跨模型汇总模板备深度咨询）；**最终决策见 [09_final_decision.md](09_final_decision.md)（v1.2, 2026-11-02：双线小步走 + A 线两阶段——A1 纯文献贝叶斯（第 1–6 周）→ A2 双通道联合模型（样本标注作第二观测通道，第 7–9 周）；B 线 = 01 元路径先行；含数据资产利用矩阵、全资产块切分防循环协议、止损判据与兜底条款）**

---

## 1. 背景与提案动机

iSymPred 当前有两条可用的预测技术路线：

| 路线 | 实现 | 算法本质 | 局限 |
|------|------|----------|------|
| 记录查表预测器 | `isympred/predictors/record_predictor.py`（1544 行） | 数据库精确/模糊匹配 + 手工乘性权重（属级匹配 0.6、宿主权重 1.5→1.0、证据权重 1.5→0.8）+ `min()` 瓶颈因子 | 无学习成分；权重全手工设定；无法泛化到 DB 之外的分类群；不产生原则性不确定度 |
| 概率版预测器 | `isympred/predictors/record_predictor_probabilistic.py` | 宿主谱系距离指数衰减 `P_host = e^(-α·D_LCA)`（单参数点估计） | 仍是启发式，无联合后验，无共生菌侧谱系 |
| PU Bagging | `isympred/ml/pu_learning.py`（PU Bagging + RandomForest + 校准） | 在 236,308 行 (样本×分类群×功能) 13 维特征上做正-无标注学习 | 特征大多派生自查表分数（存在"特征循环"）；标签间独立性假设忽略功能层级；PU 方法本身是 2014 年代的 Bagging 变体 |

与之相对，仓库中已沉淀但**尚未被任何算法利用**的数据结构资产包括：

1. **三元组结构本身**：(宿主, 共生菌属, 功能) 三分关系网络，天然适合链接预测 / 张量建模；
2. **功能层级**：`function_tag.tsv` 的两级 Parent 树 + 四大类（Defense / Nutrition / Physiology / Other），可做层级标签学习；
3. **自由文本证据**：`record_db.tsv` 的 `description`（2168 条文献机制描述）与 `function_tag.tsv` 的 `Definition` + `Expanded explanation`（每个功能两段结构化文本定义），完全未被模型使用；
4. **宿主系统发育距离**：ete3 NCBI Taxonomy 可给出连续谱系距离（现仅用于点衰减）；
5. **样本共现结构**：3551 个 SRA 样本的分类群组成与共现网络（现仅以 Shannon / Rank 形式压缩进 2 个标量特征）；
6. **证据分级弱监督**：`evidence_level` 2–5 级分布（2:1281, 3:572, 4:132, 5:183），是现成的可靠性权重 / 课程学习信号；
7. **跨模态配对**：Amplicon 4983 条 / Metagenome 1135 条先验标注指向同一功能标签空间，可做跨平台迁移。

本目录提出 7 个相互独立、均可单独成文的算法方向。所有方向共享同一套数据资产与统一评估协议（见 §3、§4），可以按资源择优实施，也可以组合成一条主线 + 增强模块。

---

## 2. 数据资产清单（实测统计，2026-10-18）

### 2.1 `isympred/database/symbiont_record/record_db.tsv`

| 统计量 | 数值 |
|--------|------|
| 记录总数 | 2,168 |
| 唯一宿主物种 | 544 |
| 唯一共生菌属 | 270 |
| 唯一功能标签 | 48 |
| 宿主目数量 | 16（Hemiptera 624 / Coleoptera 519 / Lepidoptera 372 / Diptera 330 / Hymenoptera 190 / Blattodea 84 …） |
| 证据等级分布 | L2: 1281, L3: 572, L4: 132, L5: 183 |

字段：`taxonomy`（Greengunes 风格谱系串）、`host`、`function`、`symbiont_phylum/order/genus`、`host_order/family`、`description`（自由文本）、`evidence`（DOI）、`genome_id`、`journal`、`evidence_level`。

**密度视角**（对算法选型关键）：属×功能矩阵为 270×48 = 12,960 格，按 (属,功能) 去重后填充率约 17% —— 对链接预测/矩阵补全而言**相当稠密**；但加入宿主维度后（544 宿主×270×48 ≈ 707 万格）骤降至 <0.03% —— 这是"宿主条件化"与"稀疏建模"的取舍核心，各方向报告内部分别讨论。

### 2.2 `isympred/database/symbiont_record/function_tag.tsv`

两级功能树：48 个功能标签 → Parent（如 stress resistance / nutrient provision / plant biomass digestion）→ Parent Category（Defense / Nutrition / Physiology / Other）。每个功能带 `Counts`、`Definition`、`Expanded explanation` 两段文本定义。

### 2.3 `data/ml_training/prior_labels/labels260331.tab`

| 统计量 | 数值 |
|--------|------|
| 标注行数 | 6,118 |
| 唯一 SRA 样本 | 3,551 |
| 唯一宿主 | 153 |
| 唯一共生菌 | 236 |
| 数据类型 | Amplicon 4,983 / Metagenome 1,135 |

字段：`Data Type, SRA ID, Host, Symbiont, Functtion Tag（原表头即如此拼写）, Record ID, DOI`。注意 **Record ID / DOI 把每条样本级标注回链到 record_db 的文献来源** —— 这是评估泄漏控制的锚点。

### 2.4 测序数据与训练矩阵

- 原始样本：`amplicon/raw_samples/` 2,977 个 QIIME taxonomy 文件；`metagenomic/raw_samples/` 541 个 Kraken2 报告。
- `data/ml_training/combined/merged_training_data.tsv`：236,308 行 (SRA_ID × Taxon × Function)，3,237 个唯一样本；标签 P 2,599 / U 233,708（正例率 ~1.1%）。
- 现有 13 维特征（v4.6，见 `logs/Feature_Matrix_Logs.md`）：丰度类（CLR_Abundance 等）、匹配类（Match_Level_Score、Host_Match_Weight_Max、Evidence_Level_Max、Adjusted_Score_Max、DB_Literature_Count —— 后五者全部派生自记录预测器打分）、生态类（Shannon_Index、Rank_By_Abundance）。
- 评估设施：`isympred/ml/evaluator.py` 已实现 `recall_at_positive`、`precision_at_k`、`average_precision_at_positive`、`ranking_score`、`compute_pu_metrics`。
- 泄漏控制设施：`data/ml_training/processed/doi_exclusion_map.pkl` 与 `merged_data_excluded.tsv` 表明 DOI 级排除已进入 `merge_and_label.py` 流程。

---

## 3. 统一评估协议（所有方向共用）

任何新算法的评估必须能回答两个问题：**在已见过的 (宿主, 分类群) 上是否比手工权重更准**；**在真正的新场景（新文献、新目、新属）下是否退化可控**。为此规定四层切分，全部方向统一使用：

1. **DOI-blocked 切分（主协议）**：以文献（DOI）为单位切分。训练时不仅剔除测试 DOI 的样本行，还须从 record_db 中剔除同 DOI 的记录（复用 `doi_exclusion_map.pkl` 机制并扩展到记录侧）。模拟"预测一篇全新文献将报道的功能"。
2. **Leave-one-host-order-out（泛化协议）**：按 16 个宿主目轮换留出。检验谱系先验是否真的学到了跨目结构。
3. **Taxon cold-start 切分**：整体屏蔽若干共生菌属（从 record_db 与先验标注中同时移除），仅保留其在 NCBI 谱系树上的位置。检验归纳能力（方向 1/3/4 的主打场景）。
4. **样本级回补（端到端协议）**：对 prior_labels 中的 (SRA, 功能) 二元组做留出，要求模型从样本组成恢复该样本被文献证实的功能集合。

指标：沿用 evaluator 现有的 recall@positive、precision@k、average precision，另加 sample-level AUROC/AUPRC 与功能分层（四大类）分解报告。基线固定为三条：record_predictor（查表）、record_predictor_probabilistic（谱系衰减）、pu_model.pkl（PU Bagging）。

**评估伦理红线**：任何方向的训练特征中都不得包含测试 DOI 对应的 `description` 文本或其派生嵌入（方向 4 特别注意，见其报告 §8）。

---

## 4. 共享风险登记册

以下风险为所有方向共有，各方向报告中不再重复：

| # | 风险 | 影响 | 总体缓解 |
|---|------|------|----------|
| R0 | **标签循环性**：先验标注与 record_db 同源（文献），"正例"本身是文献检索偏倚的产物 | 所有监督信号的系统性偏倚：著名模式生物（Wolbachia/Buchnera）过度代表 | DOI-blocked 评估 + 按属做负采样平衡 + 报告按宿主目分层的性能分解 |
| R0.2 | **U 集非负**：233,708 个"未标注"三元组含大量隐藏正例 | 把 U 当负例训练会低估；当未知处理则会泄漏 | 所有方向显式声明 PU 处理方式；报告 π（正例率）敏感性分析 |
| R0.3 | **分类骨架不一致**：QIIME（SILVA/Greengenes 风格）与 Kraken2（NCBI）属级命名有出入 | 跨模态特征错位 | 以 NCBI taxid 为规范连接键（ete3 `get_name_translator` 做名称→taxid 映射），预处理层统一 |
| R0.4 | **功能标签粒度不均**："other" 141 条、"plant secondary metabolites" 4 条 | 长尾功能无法独立学习 | 层级标签建模（四大类层面聚合评估）+ 对 <10 例功能只报告父类性能 |
| R0.5 | **宿主系统发育≠真实物种树**：NCBI 分类是骨架不是带枝长的树 | 谱系距离语义近似 | ete3 距离作默认；可选接入 TimeTree 枝长做敏感性分析 |
| R0.6 | **丰度≠功能表达**：16S 组成数据不含基因/表达信息 | 一切"功能预测"上限受限 | 明确产品语义为"功能潜力（potential）"；宏基因组分支用分类学+（可选）基因双通道（方向 6 报告 §9） |

---

## 5. 方向总览与推荐优先级

| # | 方向 | 核心思想 | 首要盘活的闲置资产 | 工作量 | 对基线的决定性改进 | 期刊定位 | 推荐度 |
|---|------|----------|--------------------|--------|--------------------|----------|--------|
| 01 | [异构三分图链接预测](01_heterogeneous_graph_link_prediction.md) | 把 (宿主×分类群×功能) 建为异构图，元路径/RGCN 做链接预测 | 三元组结构 + 样本共现 + 功能层级 | 8–12 人周 | 冷启动新属可预测；共现信息进入模型 | Bioinformatics (methods) / BIB | ★★★★★ |
| 02 | [贝叶斯分层谱系模型](02_bayesian_phylogenetic_hierarchical_model.md) | 双谱系部分池化 + 证据加权似然，替换全部手工权重 | 证据分级 + 宿主谱系距离 + 功能层级 | 6–10 人周 | 手工权重的原则性替代 + 后验区间 + 可发表生物学洞见（各功能谱系保守性） | BIB | ★★★★★ |
| 03 | [单类协同过滤/归纳式补全](03_one_class_collaborative_filtering.md) | 把任务重述为 one-class 协同过滤（推荐系统），侧信息处理冷启动 | (属×功能) 17% 密度矩阵 + U 集 | 4–6 人周 | 极轻量、强基线、冷启动主打 | Bioinformatics (application) | ★★★★ |
| 04 | [证据文本对比语义模型](04_contrastive_semantic_annotation.md) | 双塔对比学习对齐 (谱系, 宿主) ↔ 功能文本定义，零样本查新功能 | description + Definition/Expanded explanation 文本 | 8–12 人周 + 1 GPU | 全新交互范式：自然语言查功能；新功能免再训练 | BIB / Bioinformatics | ★★★★ |
| 05 | [nnPU 多标签升级 + 公开基准](05_nnpu_multilabel_benchmark.md) | nnPU 风险 + 类先验估计 + 层级多标签头；顺带发布 236K 基准 | 236K 训练矩阵 + evaluator | 5–8 人周 | 与 pu_model.pkl 直接可比的定量提升 + 基准数据集贡献 | Bioinformatics (application note + benchmark) | ★★★★★ |
| 06 | [样本级功能谱预测](06_sample_level_functional_profile.md) | Aitchison 空间的 样本→功能谱 回归（"昆虫版 MelonnPan/PICRUSt 语义"），跨模态训练 | 3551 样本 + 跨模态配对 | 8–12 人周 | 输出形态从"分类群注释"升级为 FAPROTAX/Tax4Fun 同款样本级谱 | BIB | ★★★★ |
| 07 | [共形预测不确定性层](07_conformal_prediction_layer.md) | 在任意基模型外套 split-conformal，给分布无关的误差控制 | 复用任意方向输出 | 2–4 人周 | 该领域首个带形式化保证的预测集 | Bioinformatics (application note) | ★★★★ |

**组合建议（成文主线）**：若只投一篇主文，推荐 **02（或 01）作为主方法 + 07 作为不确定性模块 + 05 的统一基准作为评估章节**；06 是独立成文的第二篇（应用面广、与主文不抢故事）；04 是差异化最大的高风险高回报线。

---

## 6. 各方向与现有代码的衔接点

所有方向都复用现有预处理链（`preprocess_qiime` / `preprocess_kraken` / `preprocess_samples.py` / `preprocess_kreport.py` → `extract_features.py` 的标准化层），只替换打分/训练核心：

```
QIIME/Kraken 原始文件
   │ preprocess (标准化为 Taxon/Abundance 两列表)
   ▼
NCBI taxid 规范化层（新增，~200 行，各方向共享）
   ├─→ 方向01: 构图模块 → RGCN/元路径打分 → 概率
   ├─→ 方向02: (属, 宿主谱系距离, 证据) 表 → PyMC/numpyro → 后验预测
   ├─→ 方向03: (属×功能) 矩阵 + 侧信息 → wMF/OCCF → 补全分
   ├─→ 方向04: (谱系串, 宿主串) 编码 → 与功能文本嵌入比对 → 相似度
   ├─→ 方向05: 增强特征矩阵 → nnPU 多标签头 → 概率
   ├─→ 方向06: CLR 组成 → Aitchison 回归 → 样本×功能谱
   └─→ 方向07: 任意打分 + 留出校准集 → conformal 预测集
```

CLI 侧新增命令与 samtools 风格一致（如 `predict-graph` / `predict-bayes` / `predict-profile`），每个方向报告内给出拟新增命令签名。
