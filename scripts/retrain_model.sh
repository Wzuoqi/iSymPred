#!/bin/bash
# =============================================================================
# PU Learning 模型重训练脚本
# =============================================================================
# 使用方法:
#   bash scripts/retrain_model.sh           # 完整流程
#   bash scripts/retrain_model.sh --quick   # 快速测试 (n=30)
#   bash scripts/retrain_model.sh --help    # 显示帮助
#
# 前置条件:
#   1. 原始样本文件已放入 data/ml_training/raw_samples/
#   2. 先验标注文件已更新 data/ml_training/prior_labels/key_symbionts.tsv
# =============================================================================

set -e  # 遇到错误立即退出

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# 默认参数
N_ESTIMATORS=100
JOBS=8
SEED=42

# 解析命令行参数
while [[ $# -gt 0 ]]; do
    case $1 in
        --quick)
            N_ESTIMATORS=30
            echo -e "${YELLOW}快速模式: n_estimators=30${NC}"
            shift
            ;;
        --n-estimators)
            N_ESTIMATORS="$2"
            shift 2
            ;;
        --jobs)
            JOBS="$2"
            shift 2
            ;;
        --seed)
            SEED="$2"
            shift 2
            ;;
        --help)
            echo "使用方法: bash scripts/retrain_model.sh [选项]"
            echo ""
            echo "选项:"
            echo "  --quick           快速测试模式 (n_estimators=30)"
            echo "  --n-estimators N  设置 Bagging 迭代次数 (默认: 100)"
            echo "  --jobs N          设置并行进程数 (默认: 8)"
            echo "  --seed N          设置随机种子 (默认: 42)"
            echo "  --help            显示此帮助信息"
            exit 0
            ;;
        *)
            echo -e "${RED}未知参数: $1${NC}"
            exit 1
            ;;
    esac
done

# 项目根目录
PROJECT_DIR="/data/home/wangzuoqi/01_project/05_iSymPred/iSymPred"
cd "$PROJECT_DIR"

echo ""
echo -e "${BLUE}==========================================${NC}"
echo -e "${BLUE}   PU Learning 模型重训练${NC}"
echo -e "${BLUE}==========================================${NC}"
echo ""
echo "配置:"
echo "  - n_estimators: $N_ESTIMATORS"
echo "  - 并行进程数: $JOBS"
echo "  - 随机种子: $SEED"
echo ""

# 检查输入文件
echo -e "${YELLOW}[检查] 验证输入文件...${NC}"
RAW_COUNT=$(ls data/ml_training/raw_samples/*.qiime.taxonomy.tsv 2>/dev/null | wc -l)
if [ "$RAW_COUNT" -eq 0 ]; then
    echo -e "${RED}错误: 未找到原始样本文件${NC}"
    echo "请将 .qiime.taxonomy.tsv 文件放入 data/ml_training/raw_samples/"
    exit 1
fi
echo "  - 原始样本文件: $RAW_COUNT 个"

if [ ! -f "data/ml_training/prior_labels/key_symbionts.tsv" ]; then
    echo -e "${RED}错误: 未找到先验标注文件${NC}"
    echo "请创建 data/ml_training/prior_labels/key_symbionts.tsv"
    exit 1
fi
LABEL_COUNT=$(wc -l < data/ml_training/prior_labels/key_symbionts.tsv)
echo "  - 先验标注记录: $((LABEL_COUNT - 1)) 条"
echo ""

# Step 1: 预处理
echo -e "${GREEN}[Step 1/5] 预处理样本...${NC}"
python isympred/ml/preprocess_samples.py \
    --input-dir data/ml_training/raw_samples/ \
    --output-dir data/ml_training/processed/standardized/ \
    --jobs "$JOBS"
echo -e "${GREEN}  ✓ 预处理完成${NC}"
echo ""

# Step 2: 特征提取
echo -e "${GREEN}[Step 2/5] 特征提取...${NC}"
python isympred/ml/extract_features.py \
    --input-dir data/ml_training/processed/standardized/ \
    --output-dir data/ml_training/processed/features/ \
    --db isympred/database/symbiont_record/record_db.tsv \
    --prior-labels data/ml_training/prior_labels/key_symbionts.tsv
echo -e "${GREEN}  ✓ 特征提取完成${NC}"
echo ""

# Step 3: 合并与打标签
echo -e "${GREEN}[Step 3/5] 合并与打标签...${NC}"
python isympred/ml/merge_and_label.py \
    --features-dir data/ml_training/processed/features/ \
    --prior-labels data/ml_training/prior_labels/key_symbionts.tsv \
    --output data/ml_training/processed/merged_training_data.tsv
echo -e "${GREEN}  ✓ 合并完成${NC}"
echo ""

# 显示数据统计
echo -e "${YELLOW}[统计] 训练数据:${NC}"
TOTAL=$(wc -l < data/ml_training/processed/merged_training_data.tsv)
P_COUNT=$(awk -F'\t' 'NR>1 && $4==1' data/ml_training/processed/merged_training_data.tsv | wc -l)
U_COUNT=$(awk -F'\t' 'NR>1 && $4==0' data/ml_training/processed/merged_training_data.tsv | wc -l)
echo "  - 总样本数: $((TOTAL - 1))"
echo "  - Positive (P): $P_COUNT"
echo "  - Unlabeled (U): $U_COUNT"
echo ""

# Step 4: 模型训练
echo -e "${GREEN}[Step 4/5] 模型训练 (n_estimators=$N_ESTIMATORS)...${NC}"
python -m isympred.ml.trainer \
    --input data/ml_training/processed/merged_training_data.tsv \
    --output data/ml_training/models/ \
    --n-estimators "$N_ESTIMATORS" \
    --seed "$SEED"
echo -e "${GREEN}  ✓ 训练完成${NC}"
echo ""

# Step 5: 生成可视化
echo -e "${GREEN}[Step 5/5] 生成可视化...${NC}"
python -m isympred.ml.visualization \
    --model-dir data/ml_training/models/ \
    --output-dir data/ml_training/models/plots/
echo -e "${GREEN}  ✓ 可视化完成${NC}"
echo ""

# 完成
echo -e "${BLUE}==========================================${NC}"
echo -e "${GREEN}训练完成！${NC}"
echo -e "${BLUE}==========================================${NC}"
echo ""
echo "输出文件:"
echo "  - 模型: data/ml_training/models/pu_model.pkl"
echo "  - 元数据: data/ml_training/models/model_metadata.json"
echo "  - 训练报告: data/ml_training/models/training_report.txt"
echo "  - 可视化: data/ml_training/models/plots/"
echo ""
echo "查看训练报告:"
echo "  cat data/ml_training/models/training_report.txt"
echo ""
