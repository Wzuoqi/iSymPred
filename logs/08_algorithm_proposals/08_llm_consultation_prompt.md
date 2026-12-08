# 08_llm_consultation_prompt — LLM 咨询提示词工具包（用于优化 iSymPred 算法框架）

**创建日期**: 2026-10-18
**用途**: 将 iSymPred 的数据资产、现有算法、约束与评估协议浓缩为可复制的提示词，在不同 LLM（或同一 LLM 换不同专家人设）中收集多样化的算法优化意见，再汇总比对。
**安全性说明**: 提示词只含**汇总统计量与字段结构**，不含任何原始数据行/序列/样本 ID，可安全粘贴到外部模型服务。

---

## 〇、精简版提示词（日常使用，直接复制此代码块）

```text
我在开发一个生物信息学工具 iSymPred，目标期刊是 Bioinformatics / Briefings in Bioinformatics。

【目标】
从昆虫共生微生物组的 16S 扩增子或宏基因组（分类学组成）数据，预测共生菌为宿主提供的
功能（48 个功能标签：氨基酸供给、农药解毒、纤维素水解、抗天敌、维生素补给等）。
特点是宿主上下文感知——同一菌属在不同宿主类群上的功能先验不同（FAPROTAX/Tax4Fun2
这类工具完全不看宿主）。

【数据资产】
1. 文献记录库：2,168 条 (宿主, 共生菌属, 功能) 记录，每条含证据等级(2–5)、DOI、
   机制描述文本；覆盖 544 个宿主种、270 个菌属、48 个功能、16 个昆虫目。
2. 功能层级表：48 个功能组成两级树 + 4 大类，每个功能有一段文本定义。
3. 样本级标注：6,118 条 (SRA样本, 菌, 功能) 文献证实标签，3,551 个样本，153 个宿主。
4. 测序数据：2,977 个 QIIME2 扩增子样本 + 541 个 Kraken2 宏基因组样本（属级丰度表）。
5. 训练矩阵：236,308 行 (样本×菌×功能)，正例 2,599，其余 233,708 为"未证实"
   （不是负例，里面藏着没被文献报道过的正例）。

【现有方法】加权查表打分（手工设定权重）+ PU Bagging 随机森林。

【请帮我】基于以上数据设计或优化预测算法：提出几个可行方向，每个说明思路、
怎么用这些数据、主要风险、可参考的已发表方法。文献请给真实可检索的，
不确定的请标注。
```

> 精简版适用场景：快速咨询、头脑风暴、多模型横向撒网。若某个回答值得深挖，
> 再换用下方完整版及变体做针对性追问。

---

## 一、使用说明

### 1.1 推荐工作流

```
第 1 步  主提示词（§二）→ 贴给模型 A/B/C…，各自保存完整回答（不要摘要转述）
第 2 步  变体 A 红队模式（§三）→ 贴给 1–2 个强推理模型，专门攻击第 1 步产出的方案
第 3 步  变体 B 深挖模板（§四）→ 选出 1–2 个幸存方向，填占位符后追问实现细节
第 4 步  汇总对比模板（§六）→ 跨模型登记，只保留 ≥2 个模型独立提出/认可的点
```

### 1.2 获取多样化回答的关键技巧：换人设

同一提示词下，把主提示词第一段的"专家身份"替换成不同视角，回答差异会显著大于换模型本身。可轮换的人设：

| 人设 | 倾向的方案类型 |
|------|----------------|
| 微生物组 ML 方法研究者（默认） | 稳健的统计学习 + 基准 |
| 推荐系统/工业界 ML 工程师 | 大规模隐式反馈、排序、系统设计 |
| 贝叶斯统计学家 | 生成式模型、不确定度、部分池化 |
| 图学习研究者 | 网络/知识图谱、归纳泛化 |
| 计算生态学家 | 系统发育、成分数据、群落组装 |
| 挑剔的 Bioinformatics 审稿人 | 只找漏洞，不给方案（配合变体 A） |
| 昆虫共生生物学家的合作者 | 生物学合理性、可解释性、湿实验衔接 |

### 1.3 使用红线

- 提醒模型**禁止编造文献**：主提示词已内置引用规范条款；收到回答后，引用一律到 CrossRef/Google Scholar 复核再入库。
- 模型回答中的"数据事实"若与本提示词冲突，**以本提示词为准**（数字均为仓库实测）。

---

## 二、主提示词（复制此代码块全文）

```text
你是一位资深的生物信息学算法研究者，长期在 Bioinformatics、Briefings in Bioinformatics
等期刊发表微生物组机器学习方法论文，并维护过被社区广泛使用的微生物组命令行工具。
请基于我下面提供的完整项目事实，为 iSymPred 设计新的（或显著升级的）算法框架。
不要客气，直接给最强方案；如果我的某个设计本身就是错的，请直接指出。

═══════════════════════════════════════════
【项目背景】
iSymPred：从昆虫共生微生物组的 16S 扩增子或宏基因组分类学组成数据，预测"共生菌为宿主
提供的功能"（48 个功能标签，如氨基酸供给、农药解毒、纤维素水解、抗天敌、维生素补给等）。
核心差异化：(1) 宿主上下文感知——同一菌属在不同宿主类群上功能先验不同（区别于
FAPROTAX/Tax4Fun2/PICRUSt2 完全不看宿主）；(2) 文献证据分级（5 级）；
(3) 输出是"文献证据强度"而非基因丰度。产品形态为 samtools 风格 CLI 工具。

【数据资产（全部为仓库实测统计）】
A. 文献记录库 record_db.tsv（n=2,168 行）：
   字段：taxonomy(Greengenes 风格谱系串), host, function, symbiont_phylum/order/genus,
         host_order, host_family, description(人工撰写的机制自由文本),
         evidence(DOI), genome_id(多数为空，仅高证据级有), journal, evidence_level(2–5)
   统计：544 个宿主种 | 270 个共生菌属 | 48 个功能 | 16 个宿主目
         证据级分布 L2:1281 / L3:572 / L4:132 / L5:183
   关键视角：按(属,功能)聚合去重后是 270×48 的矩阵，填充率约 17%；
             加入宿主维度(544 宿主)后骤降至 <0.03%。
   高频属：Burkholderia(178), Wolbachia(157), Bacillus(104), Serratia(89), Pseudomonas(79)
   宿主目分布：Hemiptera 624, Coleoptera 519, Lepidoptera 372, Diptera 330,
              Hymenoptera 190, Blattodea 84, 其余 10 个目合计 <60

B. 功能层级表 function_tag.tsv（48 个功能）：
   两级树：功能 → Parent（如 stress resistance / nutrient provision / plant biomass
   digestion）→ 四大类 Defense / Nutrition / Physiology / Other。
   每个功能带两段高质量文本：Definition（一句机制定义）+ Expanded explanation
   （3–5 句展开，含典型物种/酶/通路）。长尾严重："other" 141 条记录，
   "plant secondary metabolites" 仅 4 条。

C. 样本级先验标注 labels260331.tab（n=6,118 行）：
   字段：Data Type(Amplicon/Metagenome), SRA ID, Host, Symbiont,
         Functtion Tag(逗号分隔多值), Record ID(回链 A 表), DOI
   统计：3,551 个唯一样本 | 153 个宿主 | 236 个菌 | Amplicon 4,983 / Metagenome 1,135
   语义：每个 (SRA, 菌, 功能) 是"文献证实存在于该样本"的正标签（样本级弱标签）。

D. 测序样本原始数据：2,977 个 QIIME2 taxonomy 文件（扩增子）+ 541 个 Kraken2
   kreport（宏基因组），已标准化为 (Taxon, Abundance) 两列表，可做 CLR 变换。

E. 训练矩阵 merged_training_data.tsv（n=236,308 行，3,237 个唯一样本）：
   粒度：(SRA_ID × Taxon × Function) 一行一二元组
   标签：P=2,599 / U=233,708（正例率 1.1%；U=被测过但无文献记录，非负例）
   13 维特征：CLR_Abundance, Match_Level_Score, Host_Match_Weight_Max,
             Evidence_Level_Max, Adjusted_Score_Max, DB_Literature_Count,
             Shannon_Index, Rank_By_Abundance 等（后五维派生自下面算法1的打分）

F. 基础设施：ete3 NCBI Taxonomy（宿主/微生物谱系距离可查）；Python 3.10 venv；
   以 CPU 为主，可临时使用 1 张 <16GB GPU；评估代码已有 recall@positive /
   precision@k / average_precision；DOI 级训练-测试排除机制已实现。

【现有算法与其已知局限（你要超越的基线）】
算法1 记录查表预测器：对输入分类群与宿主做数据库匹配，分数 =
  匹配权重(种1.0/属0.6) × 宿主权重(种1.5/属1.3/科1.2/目1.1/通用1.0)
  × 证据权重(L5:1.5/L4:1.3/L3:1.15/L2:1.0) × log文献计数缩放
  × min(置信,宿主,证据)瓶颈因子。
  局限：全部权重手工设定且无数据支撑；属级匹配之外无任何泛化（DB 外的属得分为0）；
       无不确定度；"为什么是1.3"无法回答审稿人。
算法1' 概率版：把宿主一步换成谱系指数衰减 P_host = e^(-α·D_LCA)（全局单参数）。
  局限：仍是点估计启发式，不同功能的宿主特异性理应不同；无共生菌侧谱系机制。
算法2 PU Bagging（Mordelet-Vert 式）：RF×100 对 E 表 13 维特征做正-无标注学习+校准。
  局限：5/13 特征派生自算法1的分数（特征循环）；行级二分类忽略 48 个功能间的
       层级与共现（cellulose/xylan hydrolysis 几乎绑定）；PU Bagging 为 2014 年技术，
       类先验 π 被隐式固定且不逐功能区分。

【硬约束】
- 监督信号总量小（2,168 条三元组），任何方案必须正视这一点；
- U 集永远不能当负例用（含隐藏正例）；
- QIIME(SILVA 风格) 与 Kraken2(NCBI) 命名体系不一致，跨模态需 taxid 规范化；
- "功能预测"语义上限是"功能潜力"（丰度≠表达活性），措辞需保守；
- 一切评估必须通过下面的泄漏控制协议；
- 最终要落成 CLI 子命令，推理延迟可接受（单样本 <10s 量级）。

【统一评估协议（任何提议必须能通过）】
1. DOI-blocked：以文献为单位切分，训练时同时剔除测试 DOI 的样本行与记录行；
2. Leave-one-host-order-out：16 个宿主目轮换留出；
3. Taxon cold-start：整体屏蔽若干菌属（保留其在 NCBI 树上的位置）；
4. 样本级回补：从组成恢复 3,551 个样本被文献证实的功能集合。
基线固定为：算法1 / 算法1' / 算法2。

【我们已经考虑过的 7 个方向（不要重复提出；欢迎批判、组合或给出显著超越方案）】
1) 异构三分图(宿主×菌×功能)链接预测：元路径/DWPC 特征 + RGCN 归纳嵌入，冷启动主打；
2) 贝叶斯分层谱系模型：双谱系(宿主树+菌树)部分池化 GP 先验 + 证据加权似然 +
   功能层级收缩，Poisson 点过程观测，输出后验区间与"各功能谱系保守性"；
3) 单类协同过滤/归纳式矩阵补全：270×48 矩阵 wMF(ALS) + 谱系侧信息 + U 集弱负信号；
4) 证据文本对比语义模型：双塔(谱系+宿主串 ↔ 功能定义文本)对比学习，
   零样本支持自然语言查功能；副产品为文献挖掘扩库；
5) nnPU 风险 + 逐功能类先验估计 + 层级多标签头 + 特征去循环消融 + 发布基准；
6) 样本级功能谱：Aitchison 空间组成→功能谱回归（文献先验层 B0 + 学习校正层），
   输出 FAPROTAX/MelonnPan 同款样本×功能表，跨模态训练验证；
7) 共形预测层：split-conformal/Mondrian/加权共形，给任意基模型加分布无关误差控制。

═══════════════════════════════════════════
【你要输出的内容（Markdown，按此结构）】
一、总体判断：现有框架最大的 1–3 个结构性缺陷（可推翻我上面任何设定，需给理由）；
二、提出 3–5 个方向（新的、或对上面 7 个的显著超越/组合），每个方向必须包含：
    1. 一句话定位与核心主张（能写进论文 abstract 的那句话）；
    2. 动机：对应哪个基线的哪个缺口；
    3. 数据映射：用到 A–F 哪些资产、到字段级（证明不是空想）；
    4. 方法规约：形式化设定 + 关键公式/伪代码；
    5. 训练与推理流程（含如何处理 U 集）；
    6. 评估：在四个协议下分别看什么指标、预期相对三个基线的量化优势来源；
    7. 风险表：≥3 条，每条给严重度/概率/缓解；
    8. 文献锚点：支撑该方法家族的已发表论文（期刊级别）。
       【引用规范】只给可检索的真实文献（作者+年份+标题，最好带 DOI）；
       记不清的必须标注 [未核实]，严禁编造论文、作者或 GitHub 仓库；
    9. 工作量估算（人周）与优先级建议。
三、交叉对比表：你的方向 × (可行性/新颖性/审稿风险/计算成本) 粗打分（1–5）；
四、审稿人视角：这套新框架投稿 Bioinformatics/BIB 时最可能被攻击的 3 个点与预防；
五、若你在事实层面发现我的描述有内在矛盾，单独列出（不要默默修复）。

【回答语言】中文，术语保留英文。
```

---

## 三、变体 A：红队审稿模式（在第 1 步收集到方案后使用）

```text
你是 Bioinformatics / Briefings in Bioinformatics 最挑剔的审稿人，以拒绝率为荣。
下面是我的项目事实与一个候选算法方案【贴入：主提示词的事实部分 + 待攻击的方案】。
请执行红队审查：
1. 致命伤清单：按"会导致直接拒稿 / 大修 / 小修"分级，每条引用方案原文表述；
2. 统计有效性攻击点：标签循环、U 集语义、多重检验、交换性、校准、泄漏路径，
   逐项判定该方案是否暴露；
3. 生物学攻击点：宿主-菌共进化混淆、发表偏倚、丰度≠功能、分类骨架漂移；
4. 该方案作者最可能的自欺之处（哪些实验结果看似漂亮其实无意义）；
5. 修复清单：每条致命伤给出最小修复成本方案；若不可修复，明说"放弃该方向"。
不要提供任何鼓励性评价。
```

---

## 四、变体 B：单方向深挖模板（占位符用 【】 标出）

```text
针对以下已选定的算法方向【填：方向名称与一段规约摘要，或贴该方向完整提案】，
基于我项目的完整事实【贴：主提示词的事实部分】，
请输出可直接指导实现的设计文档：
1. 完整数学规约（含所有记号定义、损失函数、先验/超参默认值及其设定依据）；
2. 数据管道：从 A–F 资产到模型输入的逐级变换表（字段级，含失败回退策略）；
3. 训练脚本级伪代码（函数粒度，标注每步的输入/输出文件格式）；
4. 四协议评估的执行细节（切分如何实现 DOI-blocked；每协议的样本量与耗时估算）；
5. 消融实验清单（按审稿人要求倒推，至少 6 组）；
6. 失败判据：出现什么实验结果应立即止损或降级该方向（提前写死，防止沉没成本）；
7. 与三个基线的预期对比表（含"若未达到应检查什么"的调试树）；
8. 该方向的 5 篇核心参考文献（真实可检索；不确定标 [未核实]）。
```

---

## 五、变体 C：英文精简版（用于英文表现更好的模型）

```text
You are a bioinformatics methods researcher publishing in Bioinformatics / Briefings
in Bioinformatics. Critique and extend the algorithm framework of iSymPred.

TASK: predict 48 host-benefit functions of insect symbiont communities from 16S
amplicon or metagenomic taxonomic profiles, conditioned on host context.

DATA (measured): (A) 2,168 curated literature records [host(544 species),
symbiont genus(270), function(48), evidence_level 2-5, DOI, mechanism text];
genus x function matrix ~17% dense; host-conditioned sparsity <0.03%.
(B) 2-level function hierarchy (4 parent categories) + textual definitions.
(C) 6,118 sample-level prior labels: 3,551 SRA samples, 153 hosts, 236 taxa,
amplicon 4,983 / metagenome 1,135. (D) 2,977 QIIME2 + 541 Kraken2 profiles.
(E) 236,308 (sample x taxon x function) rows, 2,599 positives / 233,708 unlabeled
(NOT negatives), 13 features. (F) ete3 NCBI taxonomy; CPU-first, one <16GB GPU.

BASELINES to beat: (1) hand-tuned weighted database lookup (genus match 0.6,
host weight 1.5-1.0, evidence weight 1.5-0.8, min-bottleneck);
(1') phylogenetic decay exp(-alpha x D_LCA); (2) PU-bagging random forest.

CONSTRAINTS: tiny supervision (2,168 triples); unlabeled set is not negative;
SILVA/NCBI backbone mismatch; evaluation must pass DOI-blocked, leave-one-host-
order-out, taxon cold-start, and sample-level recovery protocols; CLI tool.

ALREADY CONSIDERED (do not repeat; critique/combine/exceed): heterogeneous
tripartite-graph link prediction; Bayesian dual-phylogeny hierarchical model;
one-class collaborative filtering; contrastive lineage-to-function-text
semantic retrieval; nnPU multi-label with per-function class priors; sample-level
Aitchison functional profiling; split-conformal uncertainty layer.

DELIVER (markdown): (i) 3 biggest structural flaws of the current framework;
(ii) 3-5 new or clearly superior directions, each with motivation, field-level
data mapping, formal setup, handling of the unlabeled set, evaluation under the
four protocols, risk table (>=3 risks with mitigations), real literature anchors
(mark uncertain refs as [UNVERIFIED]; never fabricate), effort estimate;
(iii) scoring matrix (feasibility/novelty/review-risk/cost, 1-5);
(iv) top-3 reviewer attack points and preemptive fixes.
Answer in English.
```

---

## 六、跨模型回答汇总对比模板

对每个被咨询模型建一行（建议存 `tmp/llm_consultation_log.md`，不要进 `logs/` 正式目录，待结论沉淀后再入档）：

| 模型/人设 | 日期 | 提出的新方向 | 与 7 个已有方向的关系 | 独有的洞见 | 引用可信度抽查结果 | 采纳动作 |
|-----------|------|--------------|------------------------|------------|---------------------|----------|
| 例：模型X / 推荐系统工程師 | | 偏好排序目标 + 课程学习 | 超越方向03 | "把 48 功能排序而非打分，避开校准问题" | 4/5 真实 | 并入方向03 设计 |

**沉淀规则**：
1. 只有两个及以上模型独立提出（或红队与咨询双通道确认）的观点才修改现有 8 份提案文档；
2. 每次据此修订提案文档时，在对应方向报告头部追加一行"修订记录：日期 + 来源（模型/人设）+ 要点"；
3. 引用进入正式文档前必须过 CrossRef 核实（沿用 `00_references_and_repos.md` 的 ✅/⚠️ 标注制）。

---

## 七、本工具包与既有文档的关系

- 事实底座来自 [README.md](README.md) §2 数据资产清单（实测统计）与各方向报告；
- 已考虑的 7 个方向摘自 01–07 号报告的"核心思想"段；
- 收集到的高质量回答按 §六规则沉淀回各方向报告，形成闭环。
