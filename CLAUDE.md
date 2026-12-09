# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

**iSymPred** (Insect Symbiont Predictor) is a bioinformatics CLI tool that predicts insect symbiont functions from 16S amplicon or metagenomic data. Similar to FAPROTAX but with enhanced host context awareness.

## Working Conventions

**自动执行许可**：除非涉及以下重大修改，否则不需要询问许可，应直接执行：
- 删除核心文件（如 `cli.py`、`predictors/*.py`、`database/*.py` 等源码核心文件）
- 删除或修改一级/二级目录结构
- 删除 `assets/`、`data/` 等重要数据目录
- 涉及 `rm -rf`、`git reset --hard`、`git push --force` 等高风险操作

**需要询问的情形**：如果不确定，先执行后报告结果。

## Common Commands

```bash
# Install in development mode
pip install -e .

# Run tests
pytest tests/ -v

# Run a single test
pytest tests/test_name.py::test_function_name -v

# Format code
black isympred/

# Check style
flake8 isympred/ --max-line-length=100
```

## CLI Commands

```bash
# Database building
isympred build-db               # Build internal database from assets/

# Data preprocessing (ML training pipeline)
isympred preprocess-qiime       # Preprocess QIIME2 taxonomy files (amplicon)
isympred preprocess-kraken     # Preprocess Kraken2 kreport files (metagenomic)
isympred extract-features      # Extract features using RecordPredictor
isympred merge-labels          # Merge feature matrices and assign PU labels

# Prediction
isympred predict-16s           # Predict from 16S amplicon data
isympred predict-meta          # Predict from metagenomic data
isympred train-pu              # Train PU Learning model
isympred predict-pu            # Make predictions with trained model
```

## CLI Design Conventions

参考 **samtools** 风格：简洁、紧凑、信息密度高。

### Command Naming
- **简洁优先**：子命令使用单个单词或双单词组合
  - `isympred view`, `isympred sort`, `isympred index`
  - 避免冗长如 `isympred view-sequences-from-file`
- **缩写适度**：常用词可缩写（如 `qiime` 本身已是缩写）
  - `features` → `feat`（可选）
  - `kraken` / `qiime` 保留全称
- **互斥组**：功能相近的命令使用子命令分组
  - `isympred preprocess qiime` / `isympred preprocess kraken`
  - 或扁平结构：`isympred preprocess-qiime` / `isympred preprocess-kraken`

### Option Style (samtools 风格)
参考 `samtools view -bS -o out.bam in.sam`：

- **短选项优先**：单字母标志，简洁输入
  - `-i` (input), `-o` (output), `-t` (threads)
  - `-d` (db-path), `-l` (labels), `-r` (rank)
- **长选项备选**：完整单词，易读脚本
  - `--input`, `--output`, `--threads`
  - `--db-path`, `--labels`, `--min-rank`
- **组合短选项**：多个单字母选项可合并
  - `-i in/ -o out/ -t 8` 可写作 `in/ -o out/ -t8`
- **默认值明确**：帮助信息中标注 `(默认: 4)`

```bash
# samtools 风格示例
isympred preprocess-qiime -i raw/ -o std/ -t8
isympred preprocess-kraken -i raw/ -o std/ -t4 -r S --min-reads 1
isympred extract-feat -i std/ -o feat/ -d db.tsv -l labels.tsv
```

### Output Format
- **简洁高效**：去除多余装饰线
- **进度指示**：使用计数而非动画
- **摘要清晰**：Tab 分隔对齐

```
preprocess-qiime -i raw/ -o std/ -t8
540 files processed, 0 errors
Total taxa: 9,450,454  Avg: 17,500.8/sample  Reads: 3.6G
Output: std/

preprocess-kraken -i raw/ -o std/ -t4 -r S
540 files processed, 0 errors
Total taxa: 9,450,454  Avg: 17,500.8/sample  Reads: 3.6G
Output: std/
```

### Module Structure for CLI
```
isympred/
└── cli.py              # Click 命令入口，薄封装
    └── ml/
        ├── preprocess_qiime.py   # 预处理逻辑
        ├── preprocess_kraken.py  # 预处理逻辑
        ├── extract_features.py   # 特征提取
        ├── merge_labels.py      # 合并标注
        ├── pu_learning.py       # PU 学习
        └── ...
```

命名规范：`preprocess_qiime.py`（模块）→ `preprocess-qiime`（CLI）
函数导出：`preprocess_qiime_samples()` 作为入口

## Architecture

```
cli.py (Click commands)
    └── predictors/ (s16_predictor.py, meta_predictor.py, record_predictor.py)
            └── database/ (query.py for database lookups)
            └── ml/ (PU Learning: pu_learning.py, trainer.py, predictor.py)
    └── utils/ (io.py, taxonomy.py, host_query.py)
```

## Key Modules

- **predictors/record_predictor.py** - Main 16S predictor with host-aware matching
- **database/query.py** - Database lookup with 3-tier matching (exact → genus-level → general)
- **ml/pu_learning.py** - PU (Positive-Unlabeled) bagging implementation for ML predictions

## Data Locations

数据按再生性分两层（详见 `data/README.md`，git 只追踪 raw/ 下人工源头文件）：

- **Raw 源头数据**（只进不改）：`data/raw/`（record 主表、labels、NCBI taxdump、amplicon/metagenomic 原始样本 + MANIFEST）
- **Build 派生产物**（可整体重建）：`data/build/`（ml 中间产物与模型、lab 的 splits/cache/scores/models）
- **内置数据库**：`isympred/database/symbiont_record/record_db.tsv`（由 `data/raw/record/raw_symbiont_record.tsv` 格式化而来）
- **宿主分类库**：`isympred/database/host_taxonomy/insect_taxonomy.db`（由 taxdump 构建；运行时预测走 ete3 NCBITaxa）
- **Test data**: `tests/data/`
- **Temp output**: `tmp/`（不入 git）

## Reference Library (外部素材库)

仓库外层 `../reference/`（`/data/home/wangzuoqi/01_project/05_iSymPred/reference/`）是项目的**参考素材库**（同类软件源码、文献、笔记），不进 git、不参与构建测试，但**做算法设计、工具对比、文献调研时必须主动查阅**：

- **先读 `../reference/INDEX.md`**（素材登记表），按"位置"列深入具体素材；规则详见 `../reference/README.md`
- **只读不拷**：借鉴算法思路可以，不得 import 或复制第三方代码进仓库（Tax4Fun = GPL v3；FAPROTAX = 类 BSD-3 自定义条款）
- **新增素材必须登记** `INDEX.md`；不改第三方源码本身，笔记写在素材目录内的 `<素材名>_notes.md`

## 16S Matching Logic

Priority: exact match (Genus+Species+Host) → genus-level (Genus+Host) → general (Genus+Host="General")

## ML Training Pipeline

### Data Flow

```
Raw Data
    │
    ├── QIIME2 ──► preprocess-qiime ──────┐
    │                                      │
    └── Kraken2 ──► preprocess-kraken ─────┤
                                             ▼
                                  Standardized TSV (Taxon | Abundance)
                                             │
                                             ▼
                                  extract-features (RecordPredictor)
                                             │
                                             ▼
                                  Feature Matrix (Taxon | Function | 8 features...)
                                             │
                                             ▼
                                  merge-labels (+ prior labels)
                                             │
                                             ▼
                                  Merged Training Data (P/U labels)
                                             │
                                             ▼
                                  train-pu (PU Bagging)
```

### Standardized Format
Both `preprocess-qiime` and `preprocess-kraken` produce the same output format:

```tsv
Taxon                                            Abundance
d__Bacteria;p__Pseudomonadota;c__...;g__Genus;s__Species  12345
```

### Key Features of Preprocessing
- **preprocess-qiime**: Extracts abundance from `Feature ID;size=N`, standardizes taxonomy strings
- **preprocess-kraken**: Parses kreport format, uses `reads_nz` to avoid double-counting, builds full lineage from rank codes
