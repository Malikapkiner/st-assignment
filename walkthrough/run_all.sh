#!/usr/bin/env bash
# Runs all steps in order.
#   ./walkthrough/run_all.sh              → waits for [Enter] after each section
#   ./walkthrough/run_all.sh --no-pause   → prints everything without pausing
#   ./walkthrough/run_all.sh 3 5          → only step3 through step5
set -euo pipefail
cd "$(dirname "$0")/.."
PY=.venv/bin/python

FLAGS=()
NUMS=()
for a in "$@"; do
  if [[ "$a" == --* ]]; then FLAGS+=("$a"); else NUMS+=("$a"); fi
done
FROM=${NUMS[0]:-0}
TO=${NUMS[1]:-7}

for i in $(seq "$FROM" "$TO"); do
  script=$(ls walkthrough/step${i}_*.py)
  "$PY" "$script" ${FLAGS[@]+"${FLAGS[@]}"}
done
