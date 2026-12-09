# d01_graph — 异构三分图链接预测

- **状态**: proposed <!-- proposed | active | parked | killed | promoted -->
- **更新**: 2026-12-09

## 1. 一句话假设

把 record_db 每行视为 (宿主, 共生菌属, 功能) 三元关系，构建异构信息网络后用元路径（A 档）/ RGCN+ComplEx（B 档）做链接预测，能利用查表与 PU 都看不见的三类结构：共生菌谱系、宿主谱系、样本共现。

## 2. 用到的数据

- `isympred/database/symbiont_record/record_db.tsv`：HAS_RECORD / CONFERS 边（2,168 条，边权 = 证据等级映射）
- `isympred/database/symbiont_record/function_tag.tsv`：功能层级边
- `data/ml_training/*/processed/standardized/`：IN_SAMPLE / CO_OCCUR 边
- `data/ml_training/prior_labels/labels260331.tab`：FROM_HOST 边
- ete3 NCBI：taxid 规范化层（方向唯一需新建的共享基建）

## 3. 成功判据（动手前写死）

- `doi_blocked_v1` 下行级 AP（mAP）优于三条基线（record_predictor / 概率版 / pu_retrained）
- B 档相对 A 档元路径的增益 ≥ +2 mAP（提案 §8 风险 1）
- ete3 名称翻译成功率 ≥ 90%（提案 §8 风险 5）
- 冷启动协议（taxon_coldstart_v1，待建）为主要卖点场景

## 4. 止损判据（动手前写死）

- B 档增益 < A 档 + 2 mAP → 论文主线降级为"A 档元路径特征 + 其他方向组合"，B 档不单独成文（提案 §8.1）
- 元路径（A 档）在冷启动协议增益 < 0.05 mAP → 本方向关闭（09_final_decision §5 同判据）
- ete3 翻译成功率 < 90% 且人工补表成本过高 → 暂停（parked）

## 5. 判据对应的记分表指标

行级 AP（5 折均值）、样本级 AUROC/AUPRC；冷启动协议建成后在记分板补该列。

## 6. 最新结果

_尚未运行。_

## 7. 决策日志

- 2026-12-09: 建卡，状态 proposed。提案：logs/08_algorithm_proposals/01_heterogeneous_graph_link_prediction.md
