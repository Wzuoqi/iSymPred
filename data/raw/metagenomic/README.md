# raw/metagenomic — 宏基因组原始样本

- **来源**：Kraken2 taxonomy 报告
- **文件**：`samples/{SRA_ID}.kreport`（每个样本一个）
- **溯源**：同目录 `MANIFEST.tsv`（新增样本必须补行，约定见 `data/README.md`）
- 仓库根历史下载清单已迁至本目录：`tar_samples.txt`

## 输入文件格式

Kraken2 kreport 格式；`preprocess_kreport` 解析 kreport、用 `reads_nz` 列避免双计，
并由 rank code（d/p/c/o/f/g/s）重建完整谱系，默认 `--min-rank S --min-reads 1`。

## 处理流程

见 `data/README.md` 的"训练流水线"一节：preprocess_kreport → extract_features →
merge_and_label，输出至 `data/build/ml/metagenomic/`。
