# d04_semantic — 证据文本对比语义模型

- **状态**: proposed <!-- proposed | active | parked | killed | promoted -->
- **更新**: 2026-12-09

## 1. 一句话假设

双塔对比学习对齐 (分类群谱系串 + 宿主谱系串) ↔ 功能文本定义（`Definition` + `Expanded explanation`），文本承载可迁移的机制信息；推理 = 余弦排序，并支持自然语言零样本功能查询。

## 2. 用到的数据

- `record_db.tsv`：2,168 条 (谱系+宿主 → description) 正样本对；`evidence` (DOI) 用于文献扩充通道
- `function_tag.tsv`：48 功能 × 2 段文本定义（候选塔输入）
- ete3：宿主谱系串展开
- `prior_labels`：评估锚点

## 3. 成功判据（动手前写死）

- `doi_blocked_v1`（含训练对剔除——本方向特有，见 §4 红线）行级 AP 优于基线
- 零样本协议：留出 8 个功能（含 ≥1 稀有功能）完全不进训练，用定义文本检索恢复其记录（提案 §6 主打）
- sanity check：打乱功能-定义配对重训后性能塌缩到随机（提案 §8.1）
- 第 1–2 周先跑零训练冻结 PLM 上限——若零训练已可用则收益/风险比极高

## 4. 止损判据（动手前写死）

- mAP 仍不敌 d03 的 wMF → 降级为 d01 的特征工程（文本嵌入作节点特征），不单独成文（提案 §8.2）
- **文本泄漏红线**：测试 DOI 的 `description` 及其派生嵌入不得进入任何训练特征/训练对（提案 §3 泄漏声明——其他方向只须剔除标签，本方向须连训练对一起剔除）

## 5. 判据对应的记分表指标

行级 AP、样本级 AUROC/AUPRC；零样本协议建成后单列报告。

## 6. 最新结果

_尚未运行。_

## 7. 决策日志

- 2026-12-09: 建卡，状态 proposed。提案：logs/08_algorithm_proposals/04_contrastive_semantic_annotation.md
