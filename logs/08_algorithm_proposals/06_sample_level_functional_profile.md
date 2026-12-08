# 方向 06：样本级功能谱预测 —— 在 Aitchison 空间做"组成 → 功能谱"回归，输出 FAPROTAX/Tax4Fun 同款样本级结果

**状态**: 提案（未实现）
**目标期刊**: Briefings in Bioinformatics（首选）
**预估工作量**: 8–12 人周
**前置依赖**: 无新依赖（numpy/pandas/sklearn；CLR 已在现管线实现）

---

## 1. 动机：iSymPred 输出的颗粒度与微生物组用户的工作流不匹配

现状盘点：

- **输出形态**：record_predictor 与 PU 管线的输出都是**分类群级注释**（"这个属可能有什么功能"）。而 FAPROTAX / Tax4Fun2 / PICRUSt2 十年来的用户习惯是**样本级功能谱**（一个样本 × 功能强度的表，直接进 PCoA、PERMANOVA、组间差异分析）；
- **聚合是事后拼凑**：现有样本级分数 = 分类群分数 × 丰度的启发式求和，从未被当作学习目标对待。3,551 个带先验标注的样本（prior_labels：该样本被文献证实存在哪些功能）是现成的**样本级弱标签**，但训练目标却定义在 (样本×分类群×功能) 行上，样本级结构信息被稀释了 72 倍（236,308 行 / 3,237 样本）；
- **跨模态资产闲置**：Amplicon 4,983 条 / Metagenome 1,135 条先验标注共享同一功能标签空间，天然构成跨平台训练/验证对，从未被利用；
- **成分数据正统性**：管线已经做了 CLR 变换（`CLR_Abundance`），说明作者有成分数据意识，但下游模型（RF）并不尊重 Aitchison 几何的线性结构。

把学习目标上移到样本级、把建模放回 Aitchison 空间，输出即插即用的样本 × 功能谱——这一步把 iSymPred 从"注释器"升级为" profiling 工具"，进入 FAPROTAX/Tax4Fun 的直接对话圈。

## 2. 核心思想

对样本 s（p 维属级 CLR 向量 x_s）预测功能谱 y_s ∈ R^{48}：

```
Z = X · B + E        X: n×p CLR 组成矩阵, B: p×48 系数矩阵（先验结构 + 数据学习）, E: logistic-normal 噪声
```

B 的两层来源是本方向的**领域差异化核心**：

- **先验层 B⁰**：由 record_db 直接构造（属 g 对功能 f 的证据加权计数），**这是 FAPROTAX 做人工规则表、我们做文献学习版规则表**的对应物；
- **校正层 ΔB**：在 prior_labels 的样本级标签上学习（多标签 AUROC 目标或 logistic-normal 似然），并施加 **B 的行稀疏 + 功能图结构正则**（同一 Parent 下的功能共享先验行支撑）。

推断输出三类视图：① 样本 × 功能强度谱（连续，可 PCoA）；② 样本 × 功能存在概率（二元，对 prior_labels 直接评估）；③ 每功能的"贡献属"分解（B 列的 top 属——对应现在的输出形态，向后兼容）。

## 3. 数据映射

| 模型组件 | 来源文件 | 字段/派生 | 规模 |
|----------|----------|-----------|------|
| X（组成矩阵） | amplicon/metagenomic 的 preprocess 标准化输出 | 属级（taxid 规范化后）CLR | 3,237 样本 × ~200–800 属（跨数据集合并后取并集，稀疏存储） |
| B⁰（先验系数） | record_db.tsv | groupby (symbiont_genus, function) 的 evidence_level 加权计数，行归一化 | 270 × 48 |
| y（样本级标签） | prior_labels/labels260331.tab | (SRA ID, Functtion Tag) 多标签二值化 | 3,551 样本 × 48（平均每样本 ~1.7 个功能标签） |
| 功能图正则 | function_tag.tsv | Parent/Category 邻接 | 48 节点两级树 |
| 跨模态掩码 | 同上 `Data Type` 列 | Amplicon/Metagenome 标记 | 4,983 / 1,135 |
| 组学佐证（可选二期） | record_db `genome_id`（L4/L5 共 315 条） | 关联基因组的功能基因（CAZy/BGC）作为 B⁰ 的高置信修正 | 见 §9 |

**注意**：样本平均仅 1.7 个标签 ⟹ y 是"文献证实的存在"而非完整真值——这正是 PU 语义在样本级的再现，训练采用加权似然（正标签权重 1、未标权重小，见 §4.3）。

## 4. 方法定义

### 4.1 主模型：结构化 Aitchison 回归

```
ŷ_s = σ(X_s · (B⁰ ⊙ M + ΔB))
M: 先验掩码（DB 覆盖格为 1）
损失 = Σ_s Σ_f w_{sf} · BCE(ŷ_{sf}, y_{sf}) + λ1‖ΔB‖_{2,1} + λ2 · Σ_{(f,f')∈tree} ‖ΔB_{·f} − ΔB_{·f'}‖²
```

- λ1 行稀疏：校正集中在少数属上（可解释）；
- λ2 树正则：同父功能的校正向量平滑（cellulose/xylan 联动）；
- 优化：坐标下降/近端梯度，CPU 分钟级。

### 4.2 对照模型（审稿人必问）

| 对照 | 目的 |
|------|------|
| 纯 B⁰（不学习）| 即"数据驱动的 FAPROTAX 语义替身"，量化学习层的增益 |
| 纯 ΔB（无先验，L2 正则的多标签回归） | 量化文献先验的增益 |
| sPLS-DA / random-forest 多标签（忽略 Aitchison） | 量化 CLR 空间线性结构的增益 |
| MelonnPan 式 elastic-net（跨模态元组版） | 与最近邻方法学直接对话 |

### 4.3 样本级 PU 加权

```
w_{sf} = 1                y=1（文献证实）
       = π_f/(1−π_f)·ρ   y=0（未证实；ρ∈[0,0.3]，π_f 复用方向 05 的估计）
```

即未标注格提供弱负信号而非硬负——与方法论总纲一致，且与方向 05 的 π 工件互通。

### 4.4 跨模态协议

- 属级空间统一到 NCBI taxid（总览 R0.3）；
- 三种设置：混训 + 模态指示特征 / 分模态训练互测（train Amplicon → test Metagenome）/ 域对抗（DANN 式，若前两档差距大再上，避免过度工程）。

## 5. 算法流程

1. preprocess 两模态 → 属级 taxid 表 → 合并 CLR 矩阵（新增 `merge-profiles` 命令）；
2. B⁰ 构造脚本（10 行 pandas）；
3. 近端梯度训练（新模块 `ml/profile_regression.py` ~400 行）；
4. 推理 CLI：`isympred predict-profile -i profile.tsv -o profile_out/ --host "..."`，输出 `function_abundance.tsv`（样本×功能强度）、`function_presence.tsv`（概率）、`taxon_contribution.tsv`（分解视图）；
5. 下游适配：输出直接兼容 QIIME2/phyloseq 的样本×特征长表格式（一列转换脚本）。

## 6. 评估方案

| 协议 | 本方向读出 |
|------|------------|
| 样本级回补（主打） | 3,551 样本 48 功能多标签 AUROC/AUPRC（micro + 按大类 macro）；对照 FAPROTAX 同跑一批（其缺昆虫 trait，预期差异即卖点） |
| DOI-blocked | 先验层 B⁰ 构造时剔除测试 DOI 记录 |
| 跨模态 | Amplicon→Metagenome 迁移性能保持率（预期下降幅度是"平台效应 vs 功能信号"的定量化） |
| 生态学合理性 | 功能谱的样本间 Bray-Curtis 结构 vs 组成的 Procrustes/Mantel（功能谱不应完全由组成决定——宿主条件项的贡献恰是 iSymPred 差异化） |
| 消融 | §4.2 全表 |

## 7. 相关工作定位

- **MelonnPan**（Mallick et al., Nature Biotechnology 2019，从扩增子/宏基因组序列预测代谢组谱；代码 [biobakery/melonnpan](https://github.com/biobakery/melonnpan)）是最近的方法学对应物——本方向把目标变量从代谢物换成"宿主受益功能"，且引入文献先验层 B⁰ 与宿主上下文，三点差异化清晰；
- FAPROTAX / Tax4Fun2 / PICRUSt2 是工具对标（输出形态一致、机制不同：人工规则 / 拷贝数映射 / 祖先状态重建）——特别是与 PICRUSt2 的哲学对照可以写进讨论："PICRUSt2 用系统发育平滑基因含量，我们用文献+系统发育平滑宿主功能受益"；
- BugBase 同为表型推断工具，可引。

## 8. 风险点与缓解

| # | 风险 | 严重度 | 概率 | 缓解 |
|---|------|--------|------|------|
| 1 | **样本级标签太稀太偏**（平均 1.7 标签/样本，且集中于研究热点的宿主） | 高 | 高 | ①PU 加权（§4.3）②大类层面（4 标签）先建立主结果，48 功能层面报告为细分③按宿主目分层报告；若大类层面 AUROC < 0.65 则方向降级为"样本级聚合视图"工具特性而非独立论文 |
| 2 | **组成共线性**（属间高度相关，ΔB 不可辨识） | 中 | 高 | 行稀疏 + 弹性网；ΔB 的解释只报告支撑集稳定性（bootstrap 重采样下行的入选频率），不解释单系数符号 |
| 3 | **"功能强度"的语义质疑**（丰度加权 ≠ 功能通量） | 高 | 中 | 措辞限定"functional potential profile"；与 FAPROTAX 的丰度加权语义对齐（它们同样被质疑过且被社区接受）；宏基因组二期用基因证据锚定强度（§9） |
| 4 | 跨模态平台效应吞掉功能信号 | 中 | 中 | 分模态互测先行量化；模态指示特征；如实报告——即使迁移下降明显，"amplicon-only 工具"的定位仍然成立（3,237 中 amplicon 样本占多数） |
| 5 | 与现有分类群级输出的关系混乱（两套分数不一致） | 中 | 中 | 架构上同一 B 矩阵出两级视图（§2 的三类输出），保证样本级聚合 = 分类群贡献分解之和——数学上强制一致 |
| 6 | 属级并集维数爆炸（两模态合并后 >1,000 属，样本仅 3,237） | 中 | 中 | 预过滤（出现在 ≥3 样本的属）+ 稀疏存储；p 降至 ~300–500 |
| 7 | 审稿人要求真实队列验证（湿实验） | 低 | 中 | 定位为计算方法文；附录给出 2–3 个公开数据集的"文献回补"案例研究作为替代性验证 |

## 9. 可选二期：宏基因组基因锚定

record_db 的 `genome_id` 覆盖 L4/L5 共 315 条记录。二期可：抓取对应基因组 → CAZy 注释（对应 biomass digestion 家族）、BGC antiSMASH（对应 antimicrobial/chemical biosynthesis）、KEGG 同源（对应维生素/氨基酸合成）→ 用基因存在/拷贝数修正 B⁰ 的高置信区。**不依赖湿实验**即可把"分类学潜力"升级为"基因组证据"。工作量 +6–10 人周，风险（基因组可得性、注释管线维护成本）独立评估，且与 record_db 的 genome_id 字段现状（多数为空）一致——只作增强，不入主线承诺。

## 10. 预期产出与论文故事线

- **主张**：昆虫共生微生物组需要样本级功能 profiling，其正确底座是"文献先验 + Aitchison 回归 + PU 标签"；
- **核心图 1**：方法总览（B⁰ 文献层 → ΔB 校正层 → 三视图输出）；
- **核心图 2**：样本级回补 ROC 大类分解 + FAPROTAX 对照；
- **核心图 3**：跨模态迁移矩阵（Amp/Meta × 训练/测试）；
- **案例研究**：挑 2 个宿主系统（如半翅目营养共生、鞘翅目解毒）展示功能谱的组间分离；
- **软件**：`predict-profile` 输出三视图 + phyloseq 适配脚本。

## 11. 实施路线图

| 周 | 里程碑 |
|----|--------|
| 1–2 | 属级合并 CLR 矩阵 + B⁰ 构造 + 纯 B⁰ 基线评估（先看无学习上限） |
| 3–4 | 近端梯度 + 树正则 + PU 加权 |
| 5–6 | 对照组全套 + 消融 |
| 7–8 | 跨模态协议 + FAPROTAX 对照 |
| 9–10 | 案例研究 + phyloseq 适配 |
| 11–12 | 写作（BIB 主投）

---

## 12. 已核实的参考文献与代码库（2026-10-18 联网核实）

**领域工具对标（必引基线，全部有代码）**：MelonnPan（Mallick et al., **Nature Biotechnology 2019**，[biobakery/melonnpan](https://github.com/biobakery/melonnpan)）；MMINP（[YuLab-SMU/Supplemental-MMINP](https://github.com/YuLab-SMU/Supplemental-MMINP)）；PICRUSt2（Douglas et al., Nat Biotechnol 38:685, 2020, PMC7365738）；Tax4Fun2（[bwemheu/Tax4Fun2](https://github.com/bwemheu/Tax4Fun2)）；FAPROTAX（Louca, Parfrey & Doebeli, Science 353:1272-1277, 2016, doi:10.1126/science.aaf4507；[官方发布页](https://pages.uoregon.edu/slouca/LoucaLab/archive/FAPROTAX/lib/php/index.php)，封装 [quadram-institute-bioscience/faprotax-tools](https://github.com/quadram-institute-bioscience/faprotax-tools)）。

**成分数据方法**：Aitchison 1982（JRSS-C）；Gloor et al. 2017（Front Microbiol，CLR 实践）。

完整清单与核实状态见 [00_references_and_repos.md](00_references_and_repos.md)。
