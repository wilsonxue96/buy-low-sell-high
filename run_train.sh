#!/bin/bash
# Training wrapper script with log rotation (max 50 logs) and auto-debug

set -e

LOG_DIR="./log"
MAX_LOGS=50
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
LOG_FILE="$LOG_DIR/log_${TIMESTAMP}.txt"

mkdir -p "$LOG_DIR"

# Rotate old logs: keep only MAX_LOGS newest
log_count=$(ls -1 "$LOG_DIR"/log_*.txt 2>/dev/null | wc -l)
if [ "$log_count" -ge "$MAX_LOGS" ]; then
    # Delete oldest logs
    ls -1t "$LOG_DIR"/log_*.txt | tail -n +$((MAX_LOGS)) | xargs rm -f
fi

echo "=== Training run: $TIMESTAMP ==="
echo "Log file: $LOG_FILE"
echo ""

# Run training and capture output
conda activate trading && cd "$(dirname "$0")" && \
    python -m cli.train compare --gpu --report 2>&1 | tee "$LOG_FILE"

EXIT_CODE=$PIPESTATUS[0]
echo ""
echo "=== Exit code: $EXIT_CODE ==="

exit $EXIT_CODE
