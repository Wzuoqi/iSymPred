# d05_nnpu — nnPU 多标签升级 + 社区基准

- **状态**: proposed <!-- proposed | active | parked | killed | promoted -->
- **更新**: 2026-12-09

## 1. 一句话假设

PU Bagging 的三个结构性缺口各有成熟解：U1 nnPU 非负风险替代有偏 Bagging 聚合、U2 层级多标签头替代展平二分类、U3 特征去循环（剔除派生自查表分数的特征，量化"特征循环"的代价）；顺带把训练矩阵发布为该领域第一个 PU 基准。

## 2. 用到的数据

- `data/ml_training/combined/merged_training_data.tsv`：236K 行训练矩阵（P 2,599 / U 233,708）
- `function_tag.tsv`：层级一致性损失与共现结构
- `prior_labels`：逐功能 π 估计的锚点
- ete3：宿主谱系距离特征（U3 去循环特征组）

## 3. 成功判据（动手前写死）

- `doi_blocked_v1` 主表：nnPU × 多标签 × 特征档优于 `pu_retrained` 基线与朴素监督对照
- U3 消融：B 档（去循环）vs A 档在冷启动协议的差距 = 特征循环的定量化（预期主发现）
- π 三法（分层频率 / PE / 锚点）并报分歧度，主表用 mAP（对 π 不敏感）

## 4. 止损判据（动手前写死）

- nnPU 风险曲线不单调 / 训练发散 → 停（提案 §8.1）
- 全面不敌 `pu_retrained` 基线 → 本方向归入基准数据集贡献，不做方法主张
- 切分单位必须是研究块（SRA/DOI 簇）；按行切分即伪重复泄漏（提案 §8.3）
- 事实修正：提案写"13 维特征"，实际数值特征为 **8 维**（2026-12-09 核实 `FEATURE_COLUMNS`），U3 的 B 档设计以此为准

## 5. 判据对应的记分表指标

行级 AP、样本级 AUROC/AUPRC；π 敏感性扫描单独成图（不入记分板主表）。

## 6. 最新结果

_尚未运行。_

## 7. 决策日志

- 2026-12-09: 建卡，状态 proposed。提案：logs/08_algorithm_proposals/05_nnpu_multilabel_benchmark.md
