"""
Feature Builder for ML Training

Batch processing of SRA samples using record_predictor to generate feature matrices.

Usage:
    python -m isympred.ml.feature_builder \
        --input-dir data/raw/amplicon/samples/ \
        --output-dir data/build/ml/amplicon/features/ \
        --db isympred/database/symbiont_record/record_db.tsv
"""

# TODO: Implement batch feature extraction
# - load_samples(input_dir)
# - process_sample(sample_path, db_path)
# - merge_features(feature_dir, prior_labels)
