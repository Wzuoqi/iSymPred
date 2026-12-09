# d02_bayes — 贝叶斯分层谱系模型

- **状态**: proposed <!-- proposed | active | parked | killed | promoted -->
- **更新**: 2026-12-09

## 1. 一句话假设

把 record_db 视为对 (宿主, 属, 功能) 三维空间的非均匀点过程观测：`log λ = α_f + u_f(g) + v_f(h)`，双谱系核部分池化 + 功能层级收缩 + 证据加权似然，用学习到的后验替换全部手工权重；未报道格子的零不进似然（PU 语义内建）。

## 2. 用到的数据

- `record_db.tsv`：2,168 个事件 (host, genus, function, evidence_level → 似然权重)
- ete3：544 宿主 × 270 属的谱系距离矩阵（核函数输入）
- `function_tag.tsv`：功能截距向大类收缩的层级结构
- `prior_labels` + 标准化样本表：仅用于评估（样本级回补）

## 3. 成功判据（动手前写死）

- `doi_blocked_v1` 下行级 AP 与样本级指标优于三条基线；概率版预测器（`e^(-α·D_LCA)` 单参数）构成本模型的嵌套退化形，嵌套比较应显示完整模型更优
- 4 链 NUTS 收敛：R̂ < 1.05（提案 §4.5）
- 90% 后验区间对留出记录的覆盖率落在 85–92%（提案 §6 校准专测）
- 产出 48 功能 × (宿主保守性, 共生菌保守性) 后验表（可发表的生物学洞见）

## 4. 止损判据（动手前写死）

- SVI/NUTS 两周内无法达到 R̂ < 1.05 → 降级为带谱系协方差的 GLMM（提案 §8.3）
- exposure offset 后热门属（Wolbachia/Burkholderia）偏倚仍未控制 → 重新评估 λ 语义（提案 §8.1）
- null 置换（打乱功能标签重拟合）下保守性参数不塌缩 → 撤销保守性结论（提案 §8.6）
- 稀有功能（<10 例）只在大类层面报告，不单独解读（提案 §8.4）

## 5. 判据对应的记分表指标

行级 AP、样本级 AUROC/AUPRC；区间覆盖率为本方向专有指标（打分表可用 score_lo/score_hi 列承载，metrics.json 待扩展 coverage 指标）。

## 6. 最新结果

_尚未运行。_

## 7. 决策日志

- 2026-12-09: 建卡，状态 proposed。提案：logs/08_algorithm_proposals/02_bayesian_phylogenetic_hierarchical_model.md
