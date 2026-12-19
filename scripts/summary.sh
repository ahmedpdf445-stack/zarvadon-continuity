#!/usr/bin/env bash
# The three numbers, read from the last reproduce run.
set -euo pipefail
cd "$(dirname "$0")/.."
[ -f evidence/summary.json ] || { echo "run: make reproduce"; exit 1; }
python3 - <<'PY'
import json
s = json.load(open("evidence/summary.json"))
for phase in ("before", "plan_only", "after"):
    row = s[phase]
    print(f"{phase:10s} collateral critical lost: {row['collateral_critical_lost']:2d}   "
          f"scenarios with zero collateral: {row['scenarios_with_no_critical_loss']}/{row['scenarios']}   "
          f"mean steps: {row['mean_recovery_steps']}")
PY
