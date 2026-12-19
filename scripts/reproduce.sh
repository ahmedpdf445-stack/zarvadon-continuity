#!/usr/bin/env bash
# One command. Rebuilds every number quoted in the README.
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -m zarvadon_continuity reproduce --out evidence "$@"
