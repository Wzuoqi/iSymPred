# 方向 05：nnPU 多标签升级 + 社区基准 —— 在现有 236K 训练矩阵上做原则性的 PU 学习现代化

**状态**: 提案（未实现）
**目标期刊**: Bioinformatics（Application Note / Benchmark 型短文优先，方法长文备选）
**预估工作量**: 5–8 人周（**对现有代码库改动最小、复用率最高的方向**）
**前置依赖**: 无新依赖（sklearn + 现有 venv 即可跑 nnPU 的线性/GBDT 实现；可选 LightGBM）

---

## 1. 动机：PU Bagging 是 2014 年的技术，而它面对的三个结构性问题都有更优解

现有 `ml/pu_learning.py` 实现的是 Mordelet–Vert 式 PU Bagging（RF 基学习器 ×100，采样比 1.0，事后校准）。它在三个维度上留有已知的、文献中已有成熟答案的缺口：

1. **风险估计有偏**：Bagging PU 的聚合分没有无偏性保证。nnPU（non-negative PU risk estimator, Kiryo et al., ICML 2017）给出逐样本可加的非负风险，在正例极稀疏（本仓库正例率 1.1%）时显著更稳；
2. **类先验 π 被隐式固定**：Bagging 的采样比 1.0 隐含 π ≈ |P|/(|P|+|U|) 的粗糙假设。π 可估（PE 估计器 / 基于 ROC 的估计器 / 从 prior_labels 分层直接统计），且**逐功能不同**（"detoxification enzymes" 885 条先验 vs "fertility" 430 条，真实流行率差异巨大）；
3. **标签结构被展平**：236,308 行把 (样本, 分类群, 功能) 展平成独立二分类行，48 个功能间的层级（function_tag.tsv 两级树）与共现（cellulose/xylan hydrolysis 几乎绑定）完全丢失。多标签联合建模 + 层级一致性正则既省参数又正则化。

同时，这个方向有一个**几乎是免费的论文资产**：236,308 行 × 15 列的 (样本×分类群×功能) 矩阵本身就是该领域第一个 PU 基准数据集——配合 evaluator.py 现成的 PU 指标族（recall_at_positive / precision_at_k / average_precision_at_positive）与 DOI-blocked 协议发布，Benchmark 贡献即可成文。

## 2. 核心思想

三层升级，每层独立消融：

- **U1 估计器升级**：PU Bagging → nnPU 风险（GBDT/MLP 头均可），逐功能 π；
- **U2 多标签头**：从"行级二分类"改为"每 (样本, 分类群) 一行、48 功能输出"的多任务结构，共享骨干 + 层级一致性损失（子功能概率 ≤ 父功能概率的软约束）；
- **U3 特征去循环**：现 13 维中 5 维派生自 record_predictor 打分（Match_Level_Score / Host_Match_Weight_Max / Evidence_Level_Max / Adjusted_Score_Max / DB_Literature_Count）。新增"非循环特征组"：宿主谱系距离核统计量、属的 DB 覆盖度、功能先验频率、共现统计（可从方向 01 A 档元路径 / 方向 03 wMF 补全分引入）——并在"纯手工特征 / 纯新特征 / 全量"三档间消融，**量化特征循环的影响**（这本身是审稿人最想看的分析之一）。

## 3. 数据映射（与现有管线零距离）

| 模型组件 | 来源文件 | 字段 | 说明 |
|----------|----------|------|------|
| 训练行 | data/ml_training/combined/merged_training_data.tsv | 236,308 行 | P 2,599 / U 233,708 |
| 现有 13 特征 | 同上列 7–14 | CLR_Abundance … Rank_By_Abundance | U3 消融的"手工档" |
| 层级结构 | function_tag.tsv | Parent / Parent Category | U2 的一致性损失 |
| π 估计的锚 | prior_labels/labels260331.tab | 每功能先验频次 + 3,551 样本的分层 | 分功能 π_f |
| 宿主谱系特征 | ete3 + Host 列 | 查询宿主到 DB 各记录宿主的距离分布（min/mean/到 top-5 的均值） | U3 新特征（~6 维） |
| 共现/补全特征 | 方向 01 A 档 或 方向 03 M1 | 元路径计数 / wMF 补全分 | U3 新特征（可选 5+1 维） |
| 泄漏控制 | processed/doi_exclusion_map.pkl | 已有机制扩展 | DOI-blocked 训练 |
| 评估 | evaluator.py + calibration.py | 现成指标 + 现成校准器对比 | — |

## 4. 方法定义

### 4.1 nnPU 风险（U1）

```
R_nnPU(f) = π · E_P[ℓ(f(x), +1)] + max(0, E_U[ℓ(f(x), −1)] − π · E_P[ℓ(f(x), −1)])
```

- ℓ 取 ramp/logistic 损失；π_f 逐功能设定；
- 头部模型两档：LightGBM（单输出 ×48，工程快）与共享骨干 MLP（多标签，配合 U2）；nnPU 损失与 GBDT 的结合用 PU-GBDT 的梯度改造（风险对样本权重的影响写进样本权重即可：正例权重 π、U 例权重 1，截断项体现在梯度裁剪）——**无需自研优化器**；
- 对照组：现行 PU Bagging（`pu_model.pkl` 原样参赛）+ 简单两视图（P vs U 当负例的朴素监督）。

### 4.2 类先验 π_f 的三种估计（论文的小型方法点）

1. **分层频率法**：π_f = 该功能先验标注样本占比的按宿主目分层中位数（最保守）；
2. **PE / ROC 法**（Elkan–Noto 语义）：训练一个 P vs U 分类器，用其分数分布的比值密度估计 π；
3. **锚点法**：以 L5 证据记录为"可靠正例"子集校准。
报告三法的分歧度作为 π 不确定性的证据，主结果取中位配置。

### 4.3 多标签层级一致性（U2）

```
L = Σ_f BCE(ŷ_f, y_f) + λ_tree · Σ_{f' ∈ children(p)} max(0, ŷ_{f'} − ŷ_p)
```

λ_tree ∈ {0, 0.1, 1} 消融。推断时父节点概率作为子功能的后验上限做一次 isotonic 式裁剪（复用 calibration.py 的基础设施）。

### 4.4 特征三档（U3）

| 档 | 特征集 | 目的 |
|----|--------|------|
| A（手工） | 现 13 维 | 复现基线 |
| B（去循环） | 13 维中剔除 5 个派生打分 + 新增谱系/覆盖度/频率 ~10 维 | 检验泛化：B vs A 在 cold-start 协议的差距 = 循环代价 |
| C（全量） | A + B + 方向 01/03 特征 | 主打配置 |

## 5. 算法流程（完全复用现有 CLI 骨架）

1. 特征工程脚本：在 `extract_features.py` 输出之上追加 B/C 档列（新增 `--feature-set {A,B,C}` 开关）；
2. 训练：`isympred train-pu` 增加 `--pu-method {bagging,nnpu}` 与 `--multilabel` 开关，nnpu 走新模块 `ml/nnpu.py`（~300 行）；
3. π 估计离线脚本 + 工件 `models/pi_estimates.json`；
4. 评估：evaluator.py 加 sample-level 聚合指标与功能分层报告（~100 行）；
5. 基准发布包：`data/ml_training/benchmark_v1/`（DOI-blocked 的 5 折切分文件 + 特征三档 + 评测脚本），随论文开源。

## 6. 评估方案

| 协议 | 本方向读出 |
|------|------------|
| DOI-blocked 5 折 | 主表：nnPU×多标签×特征档 vs pu_model.pkl vs 朴素监督 vs 查表/概率版（五个基线全量同表） |
| Leave-one-host-order-out | π 分层是否改善了小宿主目上的校准 |
| Taxon cold-start | B 档 vs A 档差距（特征循环的定量化——预期主发现之一） |
| 样本级回补 | 3,551 样本端到端 |

**校准对比**：与现有 calibrator.pkl 的可靠性曲线同图——nnPU 的概率语义（后验 odds 的 π 校正）比事后 Platt/isotonic 更可解释，预期是图 3。

## 7. 相关工作定位

- PU 学习脉络（Elkan & Noto 2008；Mordelet & Vert 2014；Kiryo et al. 2017 nnPU；Bekker & Davis 2020 综述）完整可引，且**微生物组功能注释场景据我们所知尚未有 nnPU 应用**（写作时再核一次）——主张落在"PU 是文献驱动注释的正确统计框架 + 首个基准"；
- 多标签层级学习在 GO 注注预测中有成熟传统（可引 CAFA 系列的层级方法），迁移到昆虫共生功能层级是自然的领域化；
- 与方向 02/03 的关系：02 是生成式的"免负例"路线，03 是格级补全路线，本方向是行级判别路线——三者构成 PU 处理方式的完整光谱，本方向报告可引用另两方向作为非正式对照。

## 8. 风险点与缓解

| # | 风险 | 严重度 | 概率 | 缓解 |
|---|------|--------|------|------|
| 1 | **nnPU 在 GBDT 上的实现细节易错**（截断项的梯度语义） | 中 | 中 | 先做 MLP 版验证风险曲线单调性；GBDT 版与 PU-GBDT 已发表实现（如 upu/gbpu 系列开源参考）对拍；报告训练风险曲线作为收敛证据 |
| 2 | **π 估计偏差直接扭曲输出概率** | 高 | 高 | 三法并报 + π 敏感性扫描（π ±50% 时 recall-precision 曲线）；分类任务主指标（mAP）对 π 的敏感度远低于绝对概率——主表用 mAP，概率校准单独成图 |
| 3 | **样本级伪重复**：同一 SRA 的 48 功能 × 多分类群行非独立，交叉验证按行切分会泄漏 | 高 | 高 | 切分单位必须是 SRA（现有 evaluator 已按样本组织，确认切分键）；论文明确声明 |
| 4 | **"只是换了个估计器"的新颖性质疑** | 高 | 中 | 三层叙事缺一不可：nnPU（估计器）+ 层级多标签（结构）+ 特征循环定量化（分析）+ 基准（社区资产）；特征循环分析（B 档 vs A 档）是其他论文都没有的领域洞见，放在 abstract |
| 5 | 多标签头与现有一行一输出的 merge_and_label 管线结构冲突，工程侵入性大 | 中 | 中 | 保持展平行格式不变，多标签在训练器内部 reshape（48 功能列 pivot），预测输出回写成行格式——管线无感 |
| 6 | **基准发布的数据许可**（SRA 衍生特征 + 文献 DOI） | 低 | 中 | 基准只发布派生特征与切分（不含原始序列）；DOI/记录 ID 属元数据，可公开；发布前过一遍许可检查 |
| 7 | LightGBM/多标签的类别极不平衡（单功能正例 <50） | 中 | 高 | 稀有功能只在大类层面评估（R0.4 协议）；大类层面的多标签头（4 输出）作为补充配置 |

## 9. 预期产出与论文故事线

- **主张**：文献驱动的共生菌功能注释本质是 PU 多标签问题；给出该问题的首个基准与现代解法；
- **核心表 1**：五方法 × 四协议主表；
- **核心图 2**：特征循环分析（A/B/C 三档在 cold-start 协议的性能带）；
- **核心图 3**：校准对比（calibrator vs nnPU 概率语义）；
- **资产**：benchmark_v1 数据包 + `train-pu --pu-method nnpu`；
- **篇幅**：Bioinformatics Application Note（基准+方法精要）或 8 页方法文。

## 10. 实施路线图

| 周 | 里程碑 |
|----|--------|
| 1 | π 三法估计 + nnpu.py MLP 版风险收敛验证 |
| 2 | GBDT 版 + train-pu 开关整合 |
| 3 | 多标签头 + 层级一致性损失 |
| 4 | B/C 档特征工程 + 三档消融 |
| 5 | 四协议全量评估 + 校准图 |
| 6 | benchmark_v1 打包 |
| 7–8 | 写作与投稿 |

---

## 11. 已核实的参考文献与代码库（2026-10-18 联网核实）

**方法学源头**：Kiryo, Niu, du Plessis & Sugiyama 2017（ICML，nnPU，~870 引用，arXiv:1703.00593；**官方代码 [kiryor/nnPUlearning](https://github.com/kiryor/nnPUlearning)（Chainer）+ PyTorch 复现 [cimeister/pu-learning](https://github.com/cimeister/pu-learning)**）；Elkan & Noto 2008（KDD，π 语义）；Bekker & Davis 2020（Mach Learn，PU 综述）。

**生物数据 PU 先例**：*Leveraging permutation testing to assess confidence in PU learning on high-dimensional biological datasets*（BMC Bioinformatics 2024, doi:10.1186/s12859-024-05834-2）；Peng et al. 微生物-疾病 GAE+PU+DNN（Brief Bioinform，卷期投稿前复核）；He et al. 2024（Brief Bioinform 25(6):bbae584）。

完整清单与核实状态见 [00_references_and_repos.md](00_references_and_repos.md)。
