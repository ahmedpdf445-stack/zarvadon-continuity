#!/usr/bin/env bash
# A short scripted session. Every line of output below is produced live.
set -euo pipefail
cd "$(dirname "$0")/.."

step() { printf '\n\033[1m$ %s\033[0m\n' "$*"; }

step "python3 -m unittest discover -s tests -q"
python3 -m unittest discover -s tests -q 2>&1 | tail -3

step "python3 -m zarvadon_continuity audit --inventory fixtures/inventory.example.json"
python3 -m zarvadon_continuity audit --inventory fixtures/inventory.example.json 2>&1 | sed -n '1,14p'

step "python3 -m zarvadon_continuity reproduce --out evidence"
python3 -m zarvadon_continuity reproduce --out evidence 2>&1 | sed -n '1,10p'

step "sed -n '1,14p' evidence/DRILL.md"
sed -n '1,14p' evidence/DRILL.md
