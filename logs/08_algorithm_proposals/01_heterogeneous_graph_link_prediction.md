# 方向 01：异构三分图链接预测 —— 把共生菌功能注释重述为 (宿主 × 分类群 × 功能) 网络上的链接预测

**状态**: 提案（未实现）
**目标期刊**: Bioinformatics (Methods), Briefings in Bioinformatics
**预估工作量**: 8–12 人周（其中构图与评估协议 3 周，模型 3–4 周，写作 3 周）
**前置依赖**: ete3 NCBI 库（已装）、PyTorch（训练版需要；元路径版纯 numpy/pandas 即可）

---

## 1. 动机：现有基线在结构上"看不见网络"

record_db.tsv 的每一行本质上是一条 **(宿主 h, 共生菌属 g, 功能 f)** 三元关系。当前两条算法对这 2,168 条三元组的利用方式是：

- **查表预测器**：把它当作查找表。若查询分类群的属不在表里，输出恒为零——尽管该属的近缘属（同一科/目）可能有大量功能记录；
- **PU Bagging**：把它压缩成每行 5 个标量特征（Match_Level_Score、Host_Match_Weight_Max、Evidence_Level_Max、Adjusted_Score_Max、DB_Literature_Count）。**分类群之间的关系被压缩为"是否精确匹配数据库"一个比特**，宿主之间的关系被压缩为"匹配到哪一级"一个序数。

两个模型都看不见三类真实存在的关系结构：

1. **共生菌谱系结构**：Burkholderia（178 条记录）与 Caballeronia 是近缘属，功能先验应当部分共享；
2. **宿主谱系结构**：半翅目（624 条）内部的蚜虫/粉虱/木虱营养共生体系高度同构（Buchnera 59 条、Candidatus Macropleicola 78 条本质上是同一个故事在不同宿主上的重复）；
3. **样本共现结构**：3,551 个样本中分类群的共现模式（如 Wolbachia 与宿主生殖操纵的关联在组成数据上亦有痕迹）。

异构图链接预测是同时编码这三类结构的自然框架，且该范式在微生物-药物互作预测等邻域已有成功先例（矩阵/图补全预测微生物互作，如 INDIGO 一类工作），方法迁移故事顺理成章。

## 2. 核心思想

构建一张**异构信息网络（HIN）**，节点为宿主、分类群、功能三类实体及其分类层级，边包括文献记录边、谱系包含边、功能层级边、样本包含边、共现边。预测任务 = 在条件化于宿主（及其谱系）的情况下，对 (样本中出现的分类群, 功能) 的所有候选对打分并排序。提供两档实现：

- **A 档（无训练，可解释）**：元路径相似度（PathSim 风格），直接作为新特征同时喂给方向 05 的升级模型；
- **B 档（归纳式，可学习）**：关系图卷积网络 RGCN + ComplEx 打分函数，节点特征携带谱系/文本嵌入从而支持冷启动。

两档共享同一张图，A 档是 B 档的消融基线——这个设计本身就能撑起论文的消融章节。

## 3. 数据映射（全部来自现有文件）

| 图元素 | 来源文件 | 来源字段 | 预计规模 |
|--------|----------|----------|----------|
| 宿主种节点 | record_db.tsv | `host` | 544 |
| 宿主科/目节点 | record_db.tsv + ete3 | `host_family` / `host_order`（缺失时用 ete3 `get_rank` 补全） | ~120 / 16 |
| 共生菌属节点 | record_db.tsv | `symbiont_genus` | 270 |
| 共生菌目/门节点 | record_db.tsv | `symbiont_order` / `symbiont_phylum`；查询属超出 DB 时用 ete3 由 taxid 展开谱系串补建 | ~40 / ~15 |
| 功能节点 | function_tag.tsv | `Function Tag` | 48 |
| 功能父节点/大类节点 | function_tag.tsv | `Parent` / `Parent Category` | ~20 / 4 |
| 样本节点 | merged_training_data.tsv | `SRA_ID` | 3,237（可抽样子集构图） |
| **HAS_RECORD 边** (宿主种–共生菌属) | record_db.tsv | 每行一条，边权 = evidence_level 的单调映射 | 2,168 |
| **CONFERS 边** (共生菌属–功能) | record_db.tsv | 每行一条，同上 | 2,168 |
| 谱系包含边 | taxonomy 串 / ete3 | 属→目→门；种→科→目 | ~1,000 |
| 功能层级边 | function_tag.tsv | 功能→Parent→大类 | ~70 |
| **IN_SAMPLE 边** (样本–属) | amplicon/metagenomic 标准化输出 | 丰度 > 阈值或 CLR > 0 的 (样本, 属) 对 | ~10⁵ 量级（抽样子集） |
| **FROM_HOST 边** (样本–宿主种) | prior_labels `Host` 列 | 每 (SRA, Host) 一条 | 3,551 |
| **CO_OCCUR 边** (属–属) | 样本组成矩阵 | ϕ 相关系数或 SparCC 顶部对 | 上限 1–2 万条 |

**可行性核对**：以上每一列都已存在于仓库中，无需任何新的外部数据；唯一的新基础设施是"NCBI taxid 规范化层"（QIIME/Silva 名称 → taxid），ete3 `get_name_translator()` 现成可用。

## 4. 方法规约

### 4.1 打分对象

给定样本 s（宿主 h(s)，分类群集合 T(s)），对每个候选功能 f 与每个 t ∈ T(s)，输出

```
Score(t, f | h(s)) = σ( φ(emb(t), emb(f), emb(h(s))) )
```

样本级功能分 = 对 t ∈ T(s) 做丰度加权聚合（聚合函数在 §5.6）。

### 4.2 A 档：元路径相似度（零训练基线，同时是可解释特征）

定义对称约束下的元路径（宿主记 H，分类群记 G，功能记 F，目记 O，样本记 S）：

| 元路径 | 语义 | 长度 |
|--------|------|------|
| H–G–F | 该 (宿主, 属) 直接记录过该功能 | 2 |
| H–G–G'–F | 近缘属（共现/同科）记录过该功能 | 3 |
| H–O–H'–G–F | 同目其他宿主的该属记录过该功能 | 4 |
| G–S–G'–F | 与该属**共现**的属记录过该功能 | 4 |
| F–P–F'–…–G | 同父类功能间的证据传递 | 3 |

PathSim 式打分：`score(t,f|h) = Σ_{p∈Paths} w_e(p) / len(p)`，其中 `w_e` 为边权（evidence_level 映射为 [0.5, 1.5]，与现手工权重同域便于对比）。

**A 档单独的价值**：这 5 条元路径计数直接构成 5 维新特征，可插入方向 05 的特征矩阵（消融实验里量化"网络特征 vs 手工特征"的贡献），也是审稿人要的"深度模型每个组件都有必要吗"的证据。

### 4.3 B 档：RGCN + ComplEx

- 嵌入维度 d = 64（2,168 条监督边下 128 维以上必然过拟合，报告 §8 风险 1 给出依据）；
- 编码器：2 层 RGCN，关系类型 = {HAS_RECORD, CONFERS, 属于目, 属于科, 属于父功能, IN_SAMPLE, CO_OCCUR, FROM_HOST}；
- 打分函数：ComplEx `Re(⟨e_t, e_f, e_h⟩)`（三分条件化用 ComplEx 的三阶形式；宿主节点嵌入由其谱系路径上的节点嵌入均值初始化）；
- **冷启动节点特征**（归纳能力的关键）：
  - 分类群节点初始特征 = 其 NCBI 谱系上 (kingdom…genus) 各级 taxid 嵌入的拼接（查表嵌入，16 维/级）；
  - 功能节点初始特征 = function_tag.tsv `Definition` + `Expanded explanation` 的现成 PLM（如 bge-small / e5-small，不训练、仅编码）池化向量；
  - 宿主节点初始特征 = ete3 谱系串编码，同分类群；
- 损失：正边 = 记录边；负边 = **PU 感知负采样**——以概率 q 从 U 集采"可能为正"的软负边（label smoothing 处理，详见风险 2），其余均匀负采样；加权重平衡正负 1:10；
- 自监督预训练（缓解小数据）：对 IN_SAMPLE / CO_OCCUR / 谱系包含边做 masked-edge reconstruction（遮 20%），10–20 epoch，再上 CONFERS 监督。

### 4.4 训练配置（现实约束下）

- 图规模：节点 < 5,000（样本节点抽样 1,500 个），边 < 15 万 → 单卡 16GB 或纯 CPU 数小时级；
- 超参搜索预算：嵌入维度 {32, 64}、层数 {1, 2, 3}、学习率 {1e-3, 3e-4}，网格 ≤ 24 组，全部在 DOI-blocked 内层验证集上选。

## 5. 算法流程

1. **taxid 规范化**：preprocess 输出 → ete3 名称翻译 → 属级 taxid 表（一次性脚本，产出 `tmp/graph/taxon_map.tsv`）；
2. **构图**：按 §3 表逐行建边，产出边表 `edges.tsv`（src, dst, rel, weight）——纯 pandas，无图数据库依赖；
3. **A 档**：稀疏矩阵上的路径计数（scipy.sparse），产出每个 (属, 功能, 宿主目) 的元路径特征；
4. **B 档**：PyTorch Geometric `RGCNConv` + ComplEx head，预训练 → 微调；
5. **推理**：查询样本 → 属集合 ∪ 宿主谱系节点 → 对 48 个功能逐一打分 → 输出 top-k 功能 + 每功能 top 贡献属（注意力权重或元路径回溯，即"为什么"解释）；
6. **聚合**：样本级分 = Σ_t CLR_t · Score(t,f|h)，CLR 已在现有管线中计算（`CLR_Abundance` 列）；
7. **CLI**：拟新增 `isympred predict-graph -i profile.tsv -m models/graph/ -o out.tsv --host "..."`，输出列与现 record_predictor 对齐以便同表对比。

## 6. 评估方案（遵循总览 §3 统一协议）

| 协议 | 本方向特有读出 |
|------|----------------|
| DOI-blocked | 主表：对留出文献的 (属, 功能) 恢复，mAP@48 与 recall@positive（evaluator 现成） |
| Leave-one-host-order-out | 元路径 H–O–H'–G–F 的边际贡献分解 |
| **Taxon cold-start（主打）** | 屏蔽 20% 属（分层抽样保证每科至少留 1 属），对比查表基线（其期望得分为 0）|
| 样本级回补 | 3551 样本 (SRA, 功能) 恢复，与 pu_model.pkl 同表 |

基线：查表 / 概率版 / PU Bagging / **A 档元路径**（关键消融：B 档相对 A 档的增益是否值得上深度模型）。

## 7. 相关工作定位（诚实版）

- FAPROTAX / Tax4Fun2 / PICRUSt2 均为**无宿主上下文**的分类群-功能映射，iSymPred 的差异化（宿主条件化）不变；本方向把差异化从"手工权重"升级为"结构学习"；
- 微生物互作预测中的矩阵/图补全（如 INDIGO 类药物-菌群工作、microbe-drug 协同过滤系列）证明 10³–10⁴ 级互作边上图模型可用，直接可引；
- HIN/PathSim（Sun et al., KDD 2011）、RGCN（Schlichtkrull et al., 2017）、ComplEx（Trouillon et al., 2016）为标准引用。写作时须**明确声明本图上边的绝对量小于经典 KG 基准**，并以归纳特征 + 预训练回应。

## 8. 风险点与缓解

| # | 风险 | 严重度 | 概率 | 缓解 |
|---|------|--------|------|------|
| 1 | **2,168 条监督边对 GNN 太少，过拟合** | 高 | 中-高 | 嵌入维度压到 64 以下；masked-edge 预训练；早停于 DOI-blocked 内层验证；报告训练/验证曲线作为证据。若 B 档增益 < A 档 +2 mAP，论文主线降级为"A 档元路径特征 + 方向 05"的组合（仍有完整故事） |
| 2 | **负边其实是隐藏正例（U 集污染）** | 高 | 高 | PU 感知负采样：q·(1- Score) 加权的软标签而非硬负；对比纯随机负采样的退化实验；引 nnPU 文献说明风险 |
| 3 | **共现边的环境混淆**（同一批次/同一宿主的分类群天然共现，非功能相关） | 中 | 高 | 共现边只作预训练不作监督信号；ϕ 相关用样本内宿主分层部分化（within-host-order centering）；消融中去掉 CO_OCCUR 边 |
| 4 | **宿主条件化让图过度稀疏**（544 宿主 × 48 功能大量空格是"真未知"还是"假阴性"无法区分） | 高 | 高 | 明确建模目标为 **P(f \| g, host-clade) 的排序** 而非绝对概率；宿主节点折叠到目级（16 级）作为主配置，种级作为敏感性分析 |
| 5 | **ete3 名称翻译失败的长尾分类群**（SILVA 的未培养属 `_uncultured` 系列） | 中 | 中 | 翻译失败回退到字符串前缀匹配现有 `_clean_taxonomy_name`；统计并报告翻译成功率，低于 90% 需人工补表 |
| 6 | **评估循环**：图边与测试标签同源 | 高 | 高 | 严格执行 DOI-blocked（训练图中剔除测试 DOI 的记录边），代码层面在构图阶段过滤而非事后过滤 |
| 7 | 审稿人质疑"为什么不直接用矩阵补全" | 中 | 中 | 方向 03 作为对照基线纳入主表（成本极低，见该报告） |

## 9. 预期产出与论文故事线

- **主张**："Symbiont-to-function annotation is link prediction on a host-conditioned heterogeneous graph"；
- **图 1**：三分网络可视化（宿主目-属-功能三层，边按证据等级着色）——这张图同时是数据库贡献的展示位；
- **表 1**：四协议 × 五方法主表；**图 3**：冷启动属的案例研究（如屏蔽 Caballeronia 后由 Burkholderia 谱系邻居恢复其降解功能）；
- **软件**：`predict-graph` 命令 + 图模型工件入库 `data/ml_training/models/graph/`。

## 10. 实施路线图

| 周 | 里程碑 |
|----|--------|
| 1–2 | taxid 规范化层 + 边表构建 + 翻译成功率报告 |
| 3 | A 档元路径特征 + 四协议切分脚本（全方向复用） |
| 4–6 | B 档（预训练 + PU 感知负采样 + 调参） |
| 7–8 | 全量评估 + 消融 + 案例研究 |
| 9–12 | 写作与投稿（Bioinformatics Methods 或 BIB）

---

## 11. 已核实的参考文献与代码库（2026-10-18 联网核实）

**方法学源头**：Himmelstein & Baranzini 2015（PLOS Comput Biol 11(9):e1004259，DWPC 度加权路径计数 = A 档元路径特征的直接来源）；Himmelstein et al. 2017（eLife 6:e26726，rephetio：**DWPC 特征 + 分类器做异构网络边预测**，与 A 档设计完全同构，~970 引用）；Sun et al. 2011（KDD，PathSim）；Schlichtkrull et al. 2017（RGCN）；Trouillon et al. 2016（ICML，ComplEx）。

**同范式生物期刊先例**：EGATMDA（Long et al., Bioinformatics 36(Suppl_2):i779, 2020）；MDGNN 异构 GNN（Pi et al., Front Microbiol 2022）；MetaMDA；INDIGO 协议（PMID:30519950）。

**可直接复用**：[pyg-team/pytorch_geometric](https://github.com/pyg-team/pytorch_geometric)（~24.1k★，MIT，`RGCNConv` 现成）；[hetio/hetmatpy](https://github.com/hetio/hetmatpy)（异构网络 DWPC 矩阵计算，rephetio 正式工具链）；[uctoronto/EGATMDA](https://github.com/uctoronto/EGATMDA) / [Pijiangsheng/MDGNN](https://github.com/Pijiangsheng/MDGNN)（数据构造与负采样写法可借鉴）。

完整清单与核实状态见 [00_references_and_repos.md](00_references_and_repos.md)。
