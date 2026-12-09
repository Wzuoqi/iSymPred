# raw/amplicon — 16S 扩增子原始样本

- **来源**：QIIME2 物种注释输出
- **文件**：`samples/{SRA_ID}.qiime.taxonomy.tsv`（每个样本一个）
- **溯源**：同目录 `MANIFEST.tsv`（新增样本必须补行，约定见 `data/README.md`）

## 输入文件格式

标准 QIIME taxonomy 格式：

```tsv
Taxon	Abundance
d__Bacteria;p__Proteobacteria;...;g__Buchnera;s__Buchnera aphidicola	15000
```

或包含 Feature ID 的格式（`preprocess_samples` 会从 `Feature ID;size=N` 提取丰度）：

```tsv
Feature ID                  Taxon                                           Confidence
SRR10725966_10;size=656     d__Bacteria; p__Proteobacteria; ...             0.949
```

## 处理流程

见 `data/README.md` 的"训练流水线"一节：preprocess_samples → extract_features →
merge_and_label，输出至 `data/build/ml/amplicon/`。
