# __ID__ — __TITLE__

提案：__PROPOSAL__

## 代码约定

- `src/` 方向代码。只允许 `import lab.common`；禁止 import 其他 `dXX` 方向或改 `isympred/` 产品代码。
- `tests/` 方向自己的测试（`venv/bin/python -m pytest lab/<id>/tests -v`）。
- `results/` 只放小体积证据（metrics.json 等入库文件）；模型、缓存等大文件一律写 `data/lab/`（已被 gitignore）。

## 运行

（启动后补充：训练 / 推理 / 出分的具体命令）

## 出分

（启动后补充：写打分表到 `data/lab/scores/<id>/<protocol>/fold_<k>.tsv.gz`，然后
`venv/bin/python -m lab eval -m <id> -p doi_blocked_v1`）
