# 00_references_and_repos — 各方向参考文献与代码库汇总（投稿支撑）

**核实日期**: 2026-10-18（联网检索 + 仓库直接访问双重核实）
**用途**: 为 7 个算法方向提案提供"已发表算法 + 可复用代码"的依据层。投稿时每个方向的主张都能落到：①领域工具对标 ②方法学源头文献 ③同范式生物期刊先例 ④现成代码库。

**标注约定**：
- ✅ = 本日联网核实（仓库可达 / 出处可查，含 star 数与许可）
- ⚠️ = 经典文献（高置信，但未逐条联网复核卷期页码；**投稿前用 DOI/CrossRef 复核一遍**）

---

## 方向 01：异构三分图链接预测

### 方法学源头

| 文献 | 出处 | 在提案中的作用 | 状态 |
|------|------|----------------|------|
| Himmelstein & Baranzini, *Heterogeneous Network Edge Prediction: A Data Integration Approach to Prioritize Disease-Associated Genes* | PLOS Comput Biol 11(9):e1004259 (2015), doi:10.1371/journal.pcbi.1004259 | 度加权路径计数（DWPC）= A 档元路径特征的直接方法学来源 | ✅ |
| Himmelstein et al., *Systematic integration of biomedical knowledge prioritizes drugs for repurposing*（rephetio） | eLife 6:e26726 (2017)，~970 引用 | **DWPC 特征 + 分类器做异构网络边预测**——与 A 档"元路径计数喂模型"完全同构的最强先例 | ✅ |
| Sun et al., *PathSim: Meta Path-Based Top-K Similarity Search in Heterogeneous Information Networks* | KDD 2011 | 元路径相似度框架 | ⚠️ |
| Schlichtkrull et al., *Modeling Relational Data with Graph Convolutional Networks*（RGCN） | ESWC 2017 | B 档编码器 | ⚠️ |
| Trouillon et al., *ComplEx*（知识图谱补全打分函数） | ICML 2016 | B 档打分头 | ⚠️ |

### 同范式生物期刊先例（证明审稿接受度）

| 工作 | 出处 | 状态 |
|------|------|------|
| EGATMDA：图注意力集成预测微生物-药物关联（Long et al.） | Bioinformatics 36(Suppl_2):i779 (2020) | ✅ |
| MDGNN：异构 GNN 微生物-药物关联（Pi et al.） | Front Microbiol (2022) | ✅ |
| MetaMDA：微生-代谢-药物多度网络随机游走 | 代码库可查 | ✅(repo) |
| INDIGO：化学基因组学预测药物互作 + 实验协议 | Chandrasekaran, 协议文 PMID:30519950 (2019) | ✅ |

### 可复用代码库

| 仓库 | 说明 | 状态 |
|------|------|------|
| [pyg-team/pytorch_geometric](https://github.com/pyg-team/pytorch_geometric) | PyG，~24.1k★，MIT；`RGCNConv` 现成 | ✅ |
| [hetio/hetmatpy](https://github.com/hetio/hetmatpy) | 异构网络矩阵存储/DWPC 计算（rephetio 的正式工具链，前身为 hetmech） | ✅ |
| [uctoronto/EGATMDA](https://github.com/uctoronto/EGATMDA) / [Pijiangsheng/MDGNN](https://github.com/Pijiangsheng/MDGNN) / [wqlyt17/MetaMDA](https://github.com/wqlyt17/MetaMDA) | 参考实现（数据构造、负采样、CV 切分写法可直接借鉴） | ✅ |
| [borenstein-lab/drug_microbiome](https://github.com/borenstein-lab/drug_microbiome) | 数据驱动预测药物对菌群影响（矩阵小、生物期刊接受的体量参照） | ✅ |

---

## 方向 02：贝叶斯分层谱系模型

### 方法学源头

| 文献 | 出处 | 在提案中的作用 | 状态 |
|------|------|----------------|------|
| Hadfield, *MCMCglmm* | J Stat Softw 33(2) (2010) | 系统发育混合模型（animal model / 谱系协方差 `ginverse`）的标杆实现 | ✅(仓库) ⚠️(卷期) |
| de Villemereuil, Schielzeth, Nakagawa & Morrissey, *General Methods for Evolutionary Quantitative Genetic Inference from Generalized Mixed Models* | Genetics 203(3):1565-1578 (2016), PMID:27591750 | **非高斯（Poisson/Binomial）观测 + 谱系随机效应**的框架——本方向 P1 观测模型的直接方法学依据 | ✅ |
| Salakhutdinov & Mnih, *Bayesian Probabilistic Matrix Factorization using MCMC* | ICML 2008 | 贝叶斯矩阵分解先验结构 | ⚠️ |
| Goplan, Hofman & Blei, *Scalable Recommendation with Hierarchical Poisson Factorization* | ICML 2015 | Poisson 似然的分解模型 | ⚠️ |

### 可复用代码库

| 仓库 | 说明 | 状态 |
|------|------|------|
| [jarrodhadfield/MCMCglmm](https://github.com/jarrodhadfield/MCMCglmm)（CRAN 镜像 [cran/MCMCglmm](https://github.com/cran/MCMCglmm)） | 含谱系混合模型 vignette（`phylogeny` 教程文档随包分发） | ✅ |
| [pyro-ppl/numpyro](https://github.com/pyro-ppl/numpyro) | ~2.8k★，Apache-2.0；NUTS/SVI，JAX 后端（Phan et al., JMLR 2019 ⚠️） | ✅ |
| [pymc-devs/pymc](https://github.com/pymc-devs/pymc) | 备选推断引擎（pymc-examples 含系统发育回归案例） | ⚠️ |

---

## 方向 03：单类协同过滤 / 归纳式补全

### 方法学源头

| 文献 | 出处 | 作用 | 状态 |
|------|------|------|------|
| Hu, Koren & Volinsky, *Collaborative Filtering for Implicit Feedback Datasets* | ICDM 2008 | wMF（置信度加权的隐式反馈分解）——M1 的直接来源，implicit 库默认实现 | ⚠️ |
| Pan et al., *One-Class Collaborative Filtering* | WWW 2008 | OCCF 问题定义与负采样策略 | ⚠️ |

### 同范式生物期刊先例

| 工作 | 出处 | 状态 |
|------|------|------|
| Borenstein 组，*A data-driven approach for predicting the impact of drugs on the human microbiome* | 代码 [borenstein-lab/drug_microbiome](https://github.com/borenstein-lab/drug_microbiome) | ✅(repo) |
| INDIGO 协议 | PMID:30519950 | ✅ |
| He et al., 对抗正则自编码器 GNN 预测微生物-疾病关联（PU 设定） | Brief Bioinform 25(6):bbae584 (2024) | ✅ |
| Fast graph convolutional models incorporating matrix completion | Sci Rep (2025), [nature.com/articles/s41598-025-30284-y](https://www.nature.com/articles/s41598-025-30284-y) | ✅ |

### 可复用代码库

| 仓库 | 说明 | 状态 |
|------|------|------|
| [benfred/implicit](https://github.com/benfred/implicit) | ~3.8k★，MIT；ALS/BPR/Logistic-MF 全部现成，GPU 可选——**M1 可直接调用而非自实现** | ✅ |
| [tensorly/tensorly](https://github.com/tensorly/tensorly) | ~1.7k★；CP/Tucker 分解（M3 用），Kossaifi et al. JMLR 2019 | ✅ |

---

## 方向 04：证据文本对比语义模型

### 方法学源头与最强锚点

| 文献 | 出处 | 作用 | 状态 |
|------|------|------|------|
| Kulmanov et al., *DeepGO-SE: protein function prediction as approximate semantic search* | Nature Machine Intelligence (2024), [nature.com/articles/s42256-024-00795-w](https://www.nature.com/articles/s42256-024-00795-w) | **"功能预测 = 语义搜索"的顶刊背书**——方向 04 主张句式的直接先例 | ✅ |
| Kulmanov & Hoehndorf, *DeepGOZero*（本体公理化零样本功能预测） | Bioinformatics (2022)，代码 [bio-ontology-research-group/deepgozero](https://github.com/bio-ontology-research-group/deepgozero) | 零样本功能预测对照路线（公理 vs 文本语义） | ✅ |
| FunBind：统一多模态零样本蛋白功能预测 | Bioinformatics 42(6):btag356 (2026) | 最新多模态零样本先例 | ✅ |
| MZSGO：PLM+LLM 语义融合的零样本 GO 注释 | PMC13138841 (2026) | 同期工作，佐证热度 | ✅ |
| Gao, Yao & Chen, *SimCSE* | EMNLP 2021，~6000 引用 | 对比学习句嵌入的标准训练配方（官方码 [princeton-nlp/SimCSE](https://github.com/princeton-nlp/SimCSE)） | ✅ |
| Reimers & Gurevych, *Sentence-BERT* | EMNLP 2019 | 双塔编码架构 | ⚠️ |
| Gu et al., PubMedBERT（领域预训练） | ACM TCHAS (2020)；HF 模型 `microsoft/BiomedNLP-PubMedBERT-base-uncased-abstract-fulltext` | 编码器选型（HF 页面本次超时，投稿前复核路径） | ⚠️ |

### 可复用代码库

| 仓库 | 说明 | 状态 |
|------|------|------|
| [huggingface/sentence-transformers](https://github.com/UKPLab/sentence-transformers)（原 UKPLab，已并入 huggingface org） | ~19.2k★，Apache-2.0；`SentenceTransformer` + CrossEncoder + InfoNCE 训练循环全部现成 | ✅ |
| [princeton-nlp/SimCSE](https://github.com/princeton-nlp/SimCSE) | 对比训练参考实现 | ✅ |

---

## 方向 05：nnPU 多标签升级 + 基准

### 方法学源头

| 文献 | 出处 | 作用 | 状态 |
|------|------|------|------|
| Kiryo, Niu, du Plessis & Sugiyama, *Positive-Unlabeled Learning with Non-Negative Risk Estimator*（nnPU） | ICML 2017，~870 引用；arXiv:1703.00593 | U1 的核心估计器；**官方代码 [kiryor/nnPUlearning](https://github.com/kiryor/nnPUlearning)（Chainer）+ PyTorch 复现 [cimeister/pu-learning](https://github.com/cimeister/pu-learning)** | ✅ |
| Elkan & Noto, *Learning classifiers from only positive and unlabeled data* | KDD 2008 | 类先验 π 语义（现有 pu_learning.py 已引） | ⚠️ |
| Mordelet & Vert, *A bagging SVM to learn from positive and unlabeled examples* | Pattern Recognit Lett (2014) | 现行 PU Bagging 出处（已引） | ⚠️ |
| Bekker & Davis, *Learning from positive and unlabeled data: a survey* | Machine Learning (2020) | PU 综述 | ⚠️ |
| *Leveraging permutation testing to assess confidence in PU learning on high-dimensional biological datasets* | BMC Bioinformatics (2024), doi:10.1186/s12859-024-05834-2 | PU 在高维生物数据上的可靠性评估先例 | ✅ |

### 同范式生物期刊先例

| 工作 | 出处 | 状态 |
|------|------|------|
| Peng et al., 图注意力自编码器 + PU + DNN 预测微生物-疾病关联 | Brief Bioinform（卷期投稿前复核） | ⚠️ |
| He et al. 2024（同方向 03 所列） | Brief Bioinform 25(6):bbae584 | ✅ |

### 可复用代码库

| 仓库 | 说明 | 状态 |
|------|------|------|
| [kiryor/nnPUlearning](https://github.com/kiryor/nnPUlearning) / [cimeister/pu-learning](https://github.com/cimeister/pu-learning) | nnPU/uPU 官方与 PyTorch 实现 | ✅ |
| [microsoft/LightGBM](https://github.com/microsoft/LightGBM)（Ke et al., NeurIPS 2017 ⚠️） | GBDT 头 | 常识级 |

---

## 方向 06：样本级功能谱预测

### 领域工具对标（全部为必引基线）

| 文献/工具 | 出处 | 代码 | 状态 |
|-----------|------|------|------|
| MelonnPan：从扩增子/宏基因组序列预测代谢组谱（Mallick et al.） | **Nature Biotechnology** (2019)；[项目页](https://huttenhower.sph.harvard.edu/melonnpan) | [biobakery/melonnpan](https://github.com/biobakery/melonnpan)（elastic-net） | ✅ |
| MMINP：微生物组→代谢物预测（MelonnPan 改进版生态） | R 包 | [YuLab-SMU/Supplemental-MMINP](https://github.com/YuLab-SMU/Supplemental-MMINP) | ✅(repo) |
| PICRUSt2：16S→宏基因组功能预测（Douglas et al.） | Nat Biotechnol 38:685-688 (2020), PMC7365738 | [picrust/picrust2](https://github.com/picrust/picrust2) | ✅(论文) |
| Tax4Fun2（Wemheuer et al.） | Front Microbiol (2020) | [bwemheu/Tax4Fun2](https://github.com/bwemheu/Tax4Fun2) | ✅(repo) |
| FAPROTAX：分类群→生态功能的文献规则表（Louca, Parfrey & Doebeli） | Science 353:1272-1277 (2016), doi:10.1126/science.aaf4507 | [官方发布页（Louca Lab）](https://pages.uoregon.edu/slouca/LoucaLab/archive/FAPROTAX/lib/php/index.php)；封装 [quadram-institute-bioscience/faprotax-tools](https://github.com/quadram-institute-bioscience/faprotax-tools) | ✅ |

### 方法学源头

| 文献 | 出处 | 作用 | 状态 |
|------|------|------|------|
| Aitchison, *A new approach to null correlations of proportions* | JRSS-C (1982) | 成分数据几何 | ⚠️ |
| Gloor, Macklaim & Fernandes, *Microbiome datasets are compositional...* | Front Microbiol (2017) | CLR 实践 | ⚠️ |

---

## 方向 07：共形预测不确定性层

### 方法学源头

| 文献 | 出处 | 作用 | 状态 |
|------|------|------|------|
| Vovk, Gammerman & Shafer, *Algorithmic Learning in a Random World* | Springer (2005) | 共形预测奠基 | ⚠️ |
| Tibshirani, Barber, Candès & Ramdas, *Conformal prediction under covariate shift* | NeurIPS 2019 | **加权共形**（§4.3）直接来源 | ⚠️ |
| Bates, Candès, Janson & Wang, *Testing for outliers with conformal p-values* | Ann Stat (2023，卷期复核) | 共形 p 值 + FDR | ⚠️ |
| Angelopoulos & Bates, *A Gentle Introduction to Conformal Prediction* | arXiv:2107.07511 (2021) | 教科书式入门（审稿友好引用） | ⚠️ |

### 生物期刊先例（证明"共形 + 生信"已被接受）

| 文献 | 出处 | 状态 |
|------|------|------|
| Cortés-Ciriano & Subramanian, *Concepts and Applications of Conformal Prediction in Drug Discovery* | [arXiv:1908.03569](https://arxiv.org/abs/1908.03569) / RSC 章节 (2019) | ✅ |
| Alvarsson et al., *Predicting With Confidence: Using Conformal Prediction in Drug Discovery* | J Pharm Sci (2021)，176+ 引用 | ✅ |
| Papangelou et al., *Reliable machine learning models in genomic medicine using conformal prediction* | Front Bioinform (2025) | ✅ |
| Taquet et al., *MAPIE: an open-source library for distribution-free uncertainty quantification* | (2022) | ✅ |

### 可复用代码库

| 仓库 | 说明 | 状态 |
|------|------|------|
| [scikit-learn-contrib/MAPIE](https://github.com/scikit-learn-contrib/MAPIE) | sklearn 兼容的共形区间/预测集库（注意：多分类预测集成熟，二分类需自行包装——见其 issue #216）；文档 [mapie.readthedocs.io](https://mapie.readthedocs.io) | ✅ |

---

## 共享基础设施（跨方向）

| 组件 | 仓库 | 状态 |
|------|------|------|
| PyG（GNN，方向 01） | pyg-team/pytorch_geometric，24.1k★，MIT | ✅ |
| numpyro（方向 02） | pyro-ppl/numpyro，2.8k★，Apache-2.0 | ✅ |
| implicit（方向 03） | benfred/implicit，3.8k★，MIT | ✅ |
| sentence-transformers（方向 04） | huggingface/sentence-transformers，19.2k★，Apache-2.0 | ✅ |
| nnPU 官方码（方向 05） | kiryor/nnPUlearning | ✅ |
| MAPIE（方向 07） | scikit-learn-contrib/MAPIE | ✅ |
| ete3（宿主谱系，全方向） | 已在仓库 venv 使用 | ✅ |

---

## 投稿引用策略（每篇主文的三层引用结构）

1. **领域工具对标层**（Introduction）：FAPROTAX / PICRUSt2 / Tax4Fun2 / MelonnPan —— 建立"样本级功能注释存在空缺（昆虫共生、宿主上下文）"的问题合法性；
2. **方法学源头层**（Methods）：各方向的 ✅/⚠️ 经典文献 —— 证明每个技术组件有出处，非自创黑箱；
3. **同范式先例层**（Related Work / Discussion）：EGATMDA（Bioinformatics）、DeepGO-SE（Nat Mach Intell）、nnPU+生物数据（BMC Bioinformatics）、共形+药物发现（J Pharm Sci）等 —— 证明"该方法家族已被目标期刊级别接受"。

**红线**：⚠️ 条目投稿前统一过一遍 CrossRef（DOI 复核卷期页码）；正文引用以 DOI 解析链接为准，避免 GitHub 链接作正文引文（放 Data Availability / Code Availability）。
