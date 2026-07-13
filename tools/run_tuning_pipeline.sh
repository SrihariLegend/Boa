#!/bin/bash
# Boa Automated Tuning Pipeline (22 Core Edition)

set -e

# Always run from the project root
cd "$(dirname "$0")/.."

# Restrict to 22 cores explicitly for Rayon multi-threading
export RAYON_NUM_THREADS=22

echo "=== Boa Texel Tuning Pipeline (22 Cores) ==="

# 1. Compile engine
echo "1. Building engine..."
cargo build --release

# 2. Check for dataset
if [ ! -f "dataset.epd" ]; then
    echo "2. ERROR: dataset.epd not found in the root directory!"
    echo "   Please place your 100k dataset file here named 'dataset.epd'."
    exit 1
else
    echo "2. Dataset found (dataset.epd). Skipping generation."
fi

# 3. Split into Train (80%) and Val (20%)
if [ ! -f "train.epd" ] || [ ! -f "val.epd" ]; then
    echo "3. Splitting dataset into train.epd and val.epd..."
    TOTAL_LINES=$(wc -l < dataset.epd)
    TRAIN_LINES=$((TOTAL_LINES * 80 / 100))
    VAL_LINES=$((TOTAL_LINES - TRAIN_LINES))

    head -n $TRAIN_LINES dataset.epd > train.epd
    tail -n $VAL_LINES dataset.epd > val.epd
else
    echo "3. Train/Val splits already exist. Re-using them."
    TRAIN_LINES=$(wc -l < train.epd)
    VAL_LINES=$(wc -l < val.epd)
fi

echo "   Train set: $TRAIN_LINES positions"
echo "   Val set:   $VAL_LINES positions"

# 4. Run SPSA Tuner (multi-threaded via Rust)
echo "4. Running SPSA Tuner on PAWN parameters using 22 cores..."
python3 -u tools/tune_eval.py train.epd val.epd PAWN

echo "Pipeline complete! Check params_best.json for tuned parameters."
