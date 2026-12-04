#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
CORE="${QUANT_CORE_ENV:-$HOME/venvs/quant_core}"
PYTHON="${QUANT_PYTHON:-$CORE/bin/python}"
HOST="${QUANT_HOST:-127.0.0.1}"
if [[ ! -x "$PYTHON" || ! -x stockserver || ! -f frontend/dist/index.html ]]; then
  echo "Run bash scripts/setup.sh first"; exit 1
fi
# Fail before opening a server if either port is already in use.
"$PYTHON" -c 'import socket
for p in (8000,8081):
    with socket.socket() as s:
        try:s.bind(("127.0.0.1",p))
        except OSError:raise SystemExit(f"Port {p} is busy. Stop the existing service first.")'
"$PYTHON" scripts/generate_demo_data.py
mkdir -p runtime/paper
[[ -f runtime/paper/stock.txt ]] || cp stock.txt runtime/paper/stock.txt
PAPER_PID=""
API_PID=""
cleanup(){
  trap - EXIT INT TERM
  if [[ -n "$API_PID" ]]; then kill -TERM "$API_PID" 2>/dev/null || true; fi
  if [[ -n "$PAPER_PID" ]]; then kill -INT "$PAPER_PID" 2>/dev/null || true; fi
  if [[ -n "$API_PID" ]]; then wait "$API_PID" 2>/dev/null || true; fi
  if [[ -n "$PAPER_PID" ]]; then wait "$PAPER_PID" 2>/dev/null || true; fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
(cd runtime/paper && exec "$ROOT/stockserver" 8081) &
PAPER_PID=$!
"$PYTHON" -m uvicorn webapp.api:app --host "$HOST" --port 8000 &
API_PID=$!
echo "Open http://localhost:8000 (built React + API); local paper server: 8081"
wait -n "$PAPER_PID" "$API_PID"
