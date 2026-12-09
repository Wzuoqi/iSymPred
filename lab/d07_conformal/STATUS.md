# d07_conformal — 共形预测不确定性层

- **状态**: proposed <!-- proposed | active | parked | killed | promoted -->
- **更新**: 2026-12-09

## 1. 一句话假设

给任意基模型外套 split conformal：以文献证实标签为唯一校准锚点（U 集不进校准），输出预测集 / FDR 控制列表，提供分布无关的边际覆盖保证——U 集语义问题被形式化绕开，与基模型解耦、切换零成本。

## 2. 用到的数据

- 任意基模型分数：`pu_retrained` / `record_predictor` / 未来 d02 后验 / d03 补全分
- `prior_labels/labels260331.tab`：校准标签（只用文献证实正标签）
- `function_tag.tsv` `Parent Category` + `Data Type`：Mondrian 分层键（4×2 = 8 单元）
- ete3：宿主目（加权共形的协变量）

## 3. 成功判据（动手前写死）

- 覆盖–效率曲线贴住名义 1−ε（对角线）——共形正确性的实证
- Mondrian 各单元（<150 样本向上合并到大类级）覆盖各自成立
- 加权共形在小宿主目上修复标准版的欠覆盖（leave-one-host-order-out，协议待建）
- FDR 版可用于"每样本报哪些功能"的决策

## 4. 止损判据（动手前写死）

- DOI 块切分下实际覆盖远低于名义、加权共形仍不修复 → 本方向并入其他方向（d02/d05）作不确定性章节（提案 §8.4——归属灵活是其特性）
- ε=0.1 时平均预测集 > 20 功能 → 效率不可用，转向 FDR 形式（提案 §8.3）
- 语义红线：校准只用文献证实正标签，U 集天然不进校准（提案 §3）

## 5. 判据对应的记分表指标

覆盖率与集合大小曲线（本方向专有，metrics.json 待扩展）；基模型横切复用记分板各行。

## 6. 最新结果

_尚未运行。_

## 7. 决策日志

- 2026-12-09: 建卡，状态 proposed。提案：logs/08_algorithm_proposals/07_conformal_prediction_layer.md
