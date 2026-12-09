# d06_profile — 样本级功能谱预测

- **状态**: proposed <!-- proposed | active | parked | killed | promoted -->
- **更新**: 2026-12-09

## 1. 一句话假设

把学习目标上移到样本级：在 Aitchison 空间做组成 → 功能谱回归 `Z = X·(B⁰ + ΔB)`，其中 B⁰ 是 record_db 构造的文献先验层（"文献学习版 FAPROTAX"）、ΔB 是样本级标签上学出的校正层；输出 FAPROTAX/Tax4Fun 同款的样本 × 功能谱。

## 2. 用到的数据

- `data/ml_training/*/processed/standardized/`：属级 CLR 组成矩阵 X（3,517 个可评估样本）
- `record_db.tsv`：构造 B⁰（evidence 加权计数，行归一化）
- `prior_labels/labels260331.tab`：样本级多标签 y（平均每样本 1.25 个功能标签）
- `function_tag.tsv`：ΔB 的树结构正则（同 Parent 平滑）

## 3. 成功判据（动手前写死）

- 样本级回补（`doi_blocked_v1` 的样本级视图）：大类（Defense/Nutrition/Physiology/Other）层面 AUROC ≥ 0.65 为底线；优于纯 B⁰（无学习）对照
- 48 功能层面报告为细分结果（平均 1.25 标签/样本，不支持 48 类细评估为主结果）
- 跨模态（Amplicon→Metagenome）迁移保持率如实报告

## 4. 止损判据（动手前写死）

- 大类层面样本级 AUROC < 0.65 → 降级为"样本级聚合视图"工具特性，不独立成文（提案 §8.1）
- 属维数爆炸（>1,000 属 vs 3,517 样本）→ 预过滤出现 ≥3 样本的属（提案 §8.6）
- 语义红线：样本平均仅 1.25 个标签，训练必须用 PU 加权（未标注 ≠ 负例）；硬负例即违反方向语义（提案 §4.3）

## 5. 判据对应的记分表指标

样本级 AUROC/AUPRC（本方向的主指标；打分表写 `Taxon = *` 行级结构）、分大类分解。

## 6. 最新结果

_尚未运行。_

## 7. 决策日志

- 2026-12-09: 建卡，状态 proposed。提案：logs/08_algorithm_proposals/06_sample_level_functional_profile.md
