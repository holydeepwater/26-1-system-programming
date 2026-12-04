#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
AI=0
HISTORY=0
for arg in "$@"; do
  case "$arg" in
    --ai) AI=1 ;;
    --historical) HISTORY=1 ;;
    *) echo "Usage: bash scripts/setup.sh [--ai] [--historical]"; exit 2 ;;
  esac
done
for cmd in uv node npm make gcc; do
  command -v "$cmd" >/dev/null || { echo "Missing command: $cmd (see README.md)"; exit 1; }
done
CORE="${QUANT_CORE_ENV:-$HOME/venvs/quant_core}"
uv python install 3.11
if [[ ! -x "$CORE/bin/python" ]]; then uv venv --python 3.11 "$CORE"; fi
uv pip install --python "$CORE/bin/python" -r requirements-core.txt
make stockserver
if [[ -f frontend/package-lock.json ]]; then
  (cd frontend && npm ci && npm run build)
else
  (cd frontend && npm install && npm run build)
fi
"$CORE/bin/python" scripts/generate_demo_data.py
if [[ "$HISTORY" == 1 && ! -f data/processed/market_data.csv ]]; then
  "$CORE/bin/python" scripts/download_market_data.py --start 2020-01-01 --end 2026-01-01
fi
if [[ "$AI" == 1 ]]; then bash scripts/setup_ai.sh; fi
"$CORE/bin/python" scripts/smoke_test.py
echo "Ready: bash scripts/start.sh"
