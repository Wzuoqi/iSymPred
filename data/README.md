# data/ — 数据目录（raw / build 分层）

本目录按**再生性**分为两层，数据更新时只动 `raw/`，`build/` 可随时整体删除重建：

```
data/
├── raw/                          # 源头数据：只进不改（append-only），核心文件进 git
│   ├── record/                   # 人工整理的共生体功能记录主表（一切 record_db 的源头）
│   │   └── raw_symbiont_record.tsv
│   ├── labels/                   # 人工先验标注：样本→宿主/功能/DOI（PU 学习正例来源）
│   │   └── labels260331.tab
│   ├── taxonomy/ncbi/            # NCBI taxdump（nodes.dmp / names.dmp / taxdump.tar.gz）
│   ├── amplicon/                 # 16S 扩增子原始样本（QIIME2 taxonomy，2977 个）
│   │   ├── samples/{SRA_ID}.qiime.taxonomy.tsv
│   │   ├── MANIFEST.tsv          # 样本溯源清单（见下）
│   │   └── README.md             # 输入格式说明
│   └── metagenomic/              # 宏基因组原始样本（Kraken2 kreport，540 个）
│       ├── samples/{SRA_ID}.kreport
│       ├── MANIFEST.tsv
│       └── README.md
├── build/                        # 派生产物：全部可再生，可整体 rm -rf
│   ├── db/                       # stub 命令（build-db / predict-meta）的目标目录，暂空
│   ├── ml/
│   │   ├── amplicon/             # standardized/ → features/ → merged_training_data.tsv
│   │   ├── metagenomic/          # 同上
│   │   ├── combined/             # 跨 modality 合并训练表（供 train-pu）
│   │   ├── experiments/          # 实验产物（doi_excluded、merged_data_excluded.tsv、doi_exclusion_map.pkl）
│   │   └── models/               # 训练产物（pu_model.pkl 等）
│   └── lab/                      # lab 框架：splits/（考卷）、cache/（特征缓存）、scores/（打分表）、models/
└── （tmp/ 为临时目录，不属本分层）
```

## git 追踪策略

默认整个 `data/` 不进 git，**仅人工源头文件白名单追踪**（见 `.gitignore`）：
`raw/record/raw_symbiont_record.tsv`、`raw/labels/*.tab`、两份 `MANIFEST.tsv`。
大文件（taxdump ~527M、样本文件 3500+、全部 build/）保持排除。

## MANIFEST.tsv（样本溯源清单）

每个 modality 一份，列：`sample_id, filename, doi, source, notes`。

- `doi`：样本所属研究的 DOI（已标注样本由 labels260331.tab 回填；未标注留空待补）
- `source`：NCBI study accession（SRP/ERP/DRP），待补
- **约定：新增样本必须先放 `samples/` 再补 MANIFEST 行，缺一不可。**
  这是未来防泄漏切分（`lab splits`）可用样本级 DOI 溯源的基础——当前 lab 只能从
  record_db/labels 推 DOI，未标注样本没有任何溯源，靠 manifest 补上这个缺口。

## 数据更新 SOP

### A. 新增样本（不影响 record_db）

1. 原始文件放入 `raw/{amplicon,metagenomic}/samples/`，并在同目录 `MANIFEST.tsv` 追加一行（含 DOI/study）
2. 若有新的人工标注，编辑 `raw/labels/`（labels 文件进 git，改动有历史可审计）
3. 重跑流水线（见下"训练流水线"）
4. **考卷出新版不覆盖旧版**：`python -m lab splits -p doi_blocked_v2`（协议版本号递增），然后 `lab eval` / `lab scoreboard` 对照旧基线

### B. 记录主表更新（影响 record_db）

1. 编辑 `raw/record/raw_symbiont_record.tsv`（git 追踪，提交时写明变更内容）
2. 重新格式化入库：
   ```bash
   venv/bin/python isympred/database/format_database_record.py \
       -i data/raw/record/raw_symbiont_record.tsv \
       -o isympred/database/symbiont_record/record_db.tsv
   ```
   （record_db.tsv / function_tag.tsv 在包内随 git 提交）
3. 重建 splits（输入哈希变了，旧考卷作废）：`lab splits` 出新协议版本 → eval/scoreboard 对照

## 训练流水线（新旧路径对照已更新）

```bash
# ========== amplicon（QIIME2）==========
venv/bin/python -m isympred.ml.preprocess_samples \
    -i data/raw/amplicon/samples/ \
    -o data/build/ml/amplicon/standardized/
venv/bin/python -m isympred.ml.extract_features \
    -i data/build/ml/amplicon/standardized/ \
    -o data/build/ml/amplicon/features/ \
    -d isympred/database/symbiont_record/record_db.tsv \
    -p data/raw/labels/labels260331.tab
venv/bin/python -m isympred.ml.merge_and_label \
    -f data/build/ml/amplicon/features/ \
    -p data/raw/labels/labels260331.tab \
    -o data/build/ml/amplicon/merged_training_data.tsv

# ========== metagenomic（Kraken2 kreport）==========
venv/bin/python -m isympred.ml.preprocess_kreport \
    -i data/raw/metagenomic/samples/ \
    -o data/build/ml/metagenomic/standardized/
#   （extract_features / merge_and_label 同上，路径替换为 metagenomic/）

# ========== 跨 modality 合并 + 训练 ==========
isympred train-pu \
    -i data/build/ml/combined/merged_training_data.tsv \
    -o data/build/ml/models/
```

## 先验标注（labels）文件格式

```tsv
SRA_ID	Taxon	Function_Tag	Evidence_Source	Host_Species
SRR123456	Buchnera aphidicola	amino_acid_provision	PMID:12345678	Acyrthosiphon pisum
```

- `SRA_ID` 样本编号（= samples/ 文件名 stem）；`Taxon` 共生菌；`Function_Tag` 功能标签；
  `Evidence_Source` 证据来源；`Host_Species` 宿主物种
- `merge_and_label.py` 按列名模糊匹配（含 `doi` 列即可参与 DOI 排除/切分聚类）
