# 方向 04：证据文本对比语义模型 —— 用双塔对齐"谱系上下文"与"功能文本定义"，实现零样本功能查询

**状态**: 提案（未实现）
**目标期刊**: Briefings in Bioinformatics（首选）；Bioinformatics（若走工具化故事）
**预估工作量**: 8–12 人周 + 1 张消费级 GPU（LoRA 微调，<16GB 即可）
**前置依赖**: 一个小型 PLM（PubMedBERT / bge-small / e5-small，任选其一，均 <500MB）

---

## 1. 动力：仓库里最丰富的两段文本从未被任何模型读过

盘点被闲置的语义资产：

1. `function_tag.tsv` 为**48 个功能各准备了两段高质量文本**：`Definition`（一句机制定义）与 `Expanded explanation`（3–5 句展开，含典型物种/酶/通路）。例如 "temparature adaptation" 的展开文本明确提到冰核蛋白、抗冻蛋白、细胞膜稳定——这些词与文献 `description` 里的机制描述高度重叠；
2. `record_db.tsv` 的 `description` 是 2,168 条**人工撰写的机制摘要**（"Proteus vulgaris Ld01 produces toxic hydrogen cyanide (HCN)…"），天然是 (宿主, 属, 功能) 三元组的文本见证；
3. 但当前所有模型——查表、PU、乃至方向 01–03——对功能的表示都是 **48 维 one-hot**。两个功能要么相同要么无关，"cellulose hydrolysis" 与 "xylan hydrolysis"（在层级上同父、在机制上共享半纤维素酶系）在 one-hot 空间中的距离与任意无关对完全一样。

文本语义嵌入能同时解决两件事：

- **标签结构**：功能间相似度由定义文本决定，为稀有功能提供软标签（4 例的 "plant secondary metabolites" 与 141 例的 "detoxification enzymes" 文本相近 → 可借力）；
- **零样本扩展**：用户可以用**自然语言自定义功能**（"which taxa in my sample might confer cold tolerance?"），无需重新标注/训练——这是现有任何微生物组功能注释工具（FAPROTAX 固定 trait 表、Tax4Fun 固定 KO 库）都没有的交互范式。

## 2. 核心思想

双塔对比模型：

- **查询塔** Q(t, h)：编码查询的谱系上下文 = 分类群谱系串（d__; p__; …; g__; s__，即 preprocess 层的标准化输出）+ 宿主谱系串（ete3 展开）。**注意：查询塔不看 description**（预测时不存在，见风险 1）；
- **候选塔** C(f)：编码功能 f 的 `Definition + Expanded explanation` 拼接文本；
- 训练目标：InfoNCE 对比损失，正样本对 = record_db 的 2,168 条 (查询, 功能定义) 对；批内负样本 + 难负样本（同大类下的错误功能）；
- 推理：`score(t, f) = cos(Q(t,h), C(f))`，对 48 个功能（或用户自定义查询文本）排序。

**副产品通道（强加分项）**：交叉编码器重排器，输入 (record 描述文本, 功能定义)，用于**文献扩充管线**——把 2,168 条记录的 DOI 对应摘要批量编码，自动提名 record_db 之外的新 (属, 功能) 候选记录供人工确认。这把模型从"预测器"升级为"数据库生长引擎"，直接回应 iSymPred 长期最大的瓶颈（记录增长靠人工）。

## 3. 数据映射

| 模型组件 | 来源文件 | 字段 | 规模 |
|----------|----------|------|------|
| 正样本对 | record_db.tsv | (taxonomy 串 + host → query; Definition+Expanded explanation → candidate) | 2,168 对 |
| 难负样本 | record_db × function_tag | 同 Parent Category 的错误功能 | 每正例采样 3–7 个 |
| 功能侧文本 | function_tag.tsv | `Definition`, `Expanded explanation` | 48 × 2 段 |
| 查询侧谱系串 | preprocess 输出 + ete3 | 标准化 taxonomy + 宿主谱系 | 全部查询路径 |
| 数据增强 | ete3 同义词 + 谱系层随机 dropout | 查询塔输入扰动（随机遮掉种/科级） | 2,168 × ~10 增强副本 |
| 文献扩充语料 | record_db `evidence` (DOI) → PubMed 摘要抓取 | 交叉编码器训练对（description 为正、随机摘要为负） | ~2,000 摘要 |
| 评估锚点 | prior_labels 样本级回补 + DOI-blocked | 统一协议 | 3,551 样本 |

**泄漏声明（关键）**：DOI-blocked 评估时，测试 DOI 的记录**不得**进入对比训练对——这一点与其它方向不同，其它方向只须剔除标签，本方向必须连训练对本身都剔除，否则描述文本与定义文本的词汇重叠会直接泄漏（风险 1 详述）。

## 4. 方法规约

### 4.1 编码器选型（消融必做）

| 选项 | 参数量 | 理由 |
|------|--------|------|
| bge-small / e5-small (通用句向量) | ~33M | 零样本起点好，生物词覆盖一般 |
| PubMedBERT-base | 110M | 生物医学词汇匹配最好，`Definition` 里的酶/通路词直接受益 |
| 两者拼接（简单平均） | — | 若单模型不稳，双编码器集成是 1 天工作量的兜底 |

微调方式：LoRA (r=8) 或仅训投影头（PLM 冻结）——**默认从冻结 + 投影头开始**，2,168 对的正样本量撑不起全参数微调（风险 2）。

### 4.2 损失

```
L = −log exp(cos(q, c⁺)/τ) / Σ_f exp(cos(q, c_f)/τ)     τ=0.05
批构造：每批 64 正对 + 每正对 3 个同大类难负
```

功能侧在训练中**全部 48 个定义常驻批内**（负样本池就是整个功能表），这天然是 48-way softmax，比随机负采样更贴合推理时的全表排序。

### 4.3 查询塔输入格式（把谱系当作"语言"）

```
[taxa] d__Bacteria ; p__Pseudomonadota ; o__Enterobacterales ; g__Proteus ; s__Proteus vulgaris
[host] Coleoptera > Chrysomelidae > Leptinotarsa decemlineata
```

谱系串不做 tokenization 黑魔法，直接用 PLM 的分词器；增强策略：随机遮掉 [0, 2] 个中间层级（模拟属级/科级查询），随机用 ete3 同义词替换宿主名。

### 4.4 交叉编码重排器（文献扩充通道）

```
输入对: (PubMed 摘要句, 功能定义文本) → 二分类 "该摘要是否为该功能提供证据"
训练: record_db.description 为正（按功能配对），跨功能错配为负
应用: 新摘要 → 对 48 功能打分 → 超阈值的 (属提取 by NER/正则, 功能) 提名进人工审核队列
```

命名实体提取用现有 ete3 名称表做最长匹配 + 少量正则，不引入新 NER 依赖。

## 5. 算法流程

1. 文本预处理：function_tag.tsv 两段文本清洗拼接；record 谱系串标准化（复用 `_clean_taxonomy_name`）；
2. 训练双塔（冻结 PLM + 2 层投影头，AdamW，约 30 分钟/epoch × 20 epoch，单 GPU）；
3. 离线缓存 48 个功能的候选嵌入（一张 48×d 矩阵，推理时零文本前向）；
4. 推理：查询样本 → 每个分类群生成查询嵌入（批量）→ 与缓存矩阵点积 → CLR 加权聚合到样本级；
5. **零样本接口**：`isympred query-function --text "cold tolerance" -i profile.tsv` → 用查询文本替换功能侧嵌入，返回排序分类群；
6. 文献扩充通道：`isympred mine-literature --pmid-file ...` → 提名表（含证据句与置信度）；
7. 常规 CLI：`isympred predict-semantic -i profile.tsv -o out.tsv --host "..."`。

## 6. 评估方案

| 协议 | 本方向读出 |
|------|------------|
| DOI-blocked（**含训练对剔除**） | mAP / recall@positive（evaluator 现成） |
| **零样本泛化（主打）** | 留出 8 个功能（分层抽样，含 ≥1 个稀有功能）完全不进训练 → 用定义文本检索恢复其记录 → 报告留出功能的 mAP。这是"文本定义承载了可迁移信息"的直接证据 |
| 样本级回补 | 3,551 样本，与四基线同表 |
| 嵌入质量分析 | 功能嵌入的 t-SNE vs function_tag 层级着色（ARI 定量）；谱系塔的最近邻检索案例表 |
| 消融 | 冻结 vs LoRA；宿主串有无；难负有无 |

## 7. 相关工作定位

- 文本对比学习（SimCSE/InfoNCE 一脉）与生物医学句向量（Sentence-BERT-PubMed 系）是方法引用；
- 零样本机制上最接近的范式是 CLIP 式"模态对齐检索"——在微生物组功能注释领域**据我们所知尚无先例**（写作时需再做一次文献确认），主张点即"检索式功能注释"；
- 与 FAPROTAX 的对比实验设计：FAPROTAX 的 trait 表是人工英文规则，本方向是学习出来的语义空间——可以在同一批 prior_labels 样本上比样本级回补性能（注意 FAPROTAX 缺昆虫特异性 trait，预计大幅落后，这个差距正是宿主语境价值的直接证据）；
- 与方向 01 的衔接：功能文本嵌入即方向 01 的功能节点初始特征——两方向共享编码器工件。

## 8. 风险点与缓解

| # | 风险 | 严重度 | 概率 | 缓解 |
|---|------|--------|------|------|
| 1 | **词汇泄漏**：`description`（文献摘要改写）与 `Expanded explanation`（人工定义）由同一批人/同一语料风格撰写，即便剔除测试 DOI，训练对的文本重叠仍可能让模型学到"文风"而非"机制" | 高 | 中-高 | ①查询塔不含任何 description 文本（结构上保证）；②零样本协议（留出整个功能）是文风泄漏的杀手锏——留出功能与其文本近邻无训练对可言；③控制实验：打乱功能-定义配对重训，性能应塌缩到随机——作为论文的 sanity check 图 |
| 2 | **2,168 正对太少，对比学习欠拟合/过拟合** | 高 | 高 | 冻结 PLM + 轻头；谱系 dropout 增强 ×10；小模型（33M）；早停于 DOI-blocked 验证。若 mAP 仍不敌方向 03 的 wMF，本方向降级为"方向 01 的特征工程"（文本嵌入作节点特征），不单独成文 |
| 3 | **"零样本功能查询"的生物学效力存疑**（文本相似的机制未必真实共享） | 中 | 高 | 零样本评估只报告"留出功能"的恢复性能，不夸大任意自然语言查询；论文措辞限定为"定义在检索空间内的新功能" |
| 4 | **PLM 依赖增加安装负担**（与 samtools 风格轻量 CLI 的项目气质冲突） | 低 | 高 | 嵌入全部离线缓存随包分发（48×d 矩阵 + 谱系塔仅推理时用小模型，可选 --no-semantic 降级开关）；GPU 仅训练期需要，推理 CPU 毫秒级 |
| 5 | **宿主名/分类群名的分词碎片化**（拉丁双名被切成噪声 token） | 中 | 中 | 输入格式加 `[taxa]/[host]` 标记前缀；预分词保留下划线连接；消融验证格式增益 |
| 6 | **文献扩充通道的假阳性提名淹没人工审核** | 中 | 高 | 提名表按重排器置信排序 + 每 DOI 限额；一期只内部使用不进正式 DB，人工确认率作为论文附属指标（预计 20–40% 可用） |
| 7 | 审稿人要求与 GPT 类生成式基线比较 | 中 | 中 | 补一个零样本 LLM prompting 基线（固定提示词逐 (属, 功能) 对打分，抽样 500 对）——成本 1 天，预期对比结果：微调小模型在一致性/成本上占优，写入讨论 |

## 9. 预期产出与论文故事线

- **主张**：功能注释可以是一次检索——谱系上下文与功能定义在共享语义空间中比对；
- **核心图 1**：功能嵌入 t-SNE（按四大类着色，ARI 数字标注）；
- **核心图 2**：零样本留出功能检索的案例（查询 "cold tolerance" 文本 → 返回 Cardinium/多样菌属，与 record_db 中 temparature adaptation 记录吻合）；
- **核心表**：五基线 + 本方向在四协议下的主表；FAPROTAX 对照；
- **软件**：`predict-semantic` + `query-function` + `mine-literature` 三命令；
- **体系位置**：与方向 01/03 共享功能嵌入工件，可作为 BIB 长文的方法纵深，或独立 Application Note。

## 10. 实施路线图

| 周 | 里程碑 |
|----|--------|
| 1–2 | 文本清洗 + 冻结 PLM 基线（零训练零样本）先测上限——若零训练已可用则收益/风险比极高 |
| 3–5 | 对比微调 + 增强 + 难负 |
| 6–7 | 零样本协议 + 消融 + sanity check |
| 8–9 | 交叉编码重排器 + 文献提名管线（内部试跑一批 DOI） |
| 10–12 | 写作（BIB 主投）

---

## 11. 已核实的参考文献与代码库（2026-10-18 联网核实）

**最强锚点**：Kulmanov et al. 2024（Nat Mach Intell，**DeepGO-SE："protein function prediction as approximate semantic search"**——方向 04 主张句式的顶刊背书，与本方向"功能注释即语义检索"同构）；Kulmanov & Hoehndorf 2022（Bioinformatics，DeepGOZero 本体公理化零样本对照，[bio-ontology-research-group/deepgozero](https://github.com/bio-ontology-research-group/deepgozero)）；FunBind（Bioinformatics 42(6):btag356, 2026，多模态零样本功能预测最新先例）。

**训练配方**：Gao et al. 2021（EMNLP，SimCSE，~6000 引用，[princeton-nlp/SimCSE](https://github.com/princeton-nlp/SimCSE)）；Reimers & Gurevych 2019（EMNLP，Sentence-BERT 双塔）；Gu et al. 2020（PubMedBERT，ACM TCHAS；HF 模型卡路径投稿前复核）。

**可直接复用**：[huggingface/sentence-transformers](https://github.com/UKPLab/sentence-transformers)（~19.2k★，Apache-2.0，双塔编码 + InfoNCE 微调 + CrossEncoder 全部现成——本方向 ~70% 训练代码可由该库直接组装）。

完整清单与核实状态见 [00_references_and_repos.md](00_references_and_repos.md)。
