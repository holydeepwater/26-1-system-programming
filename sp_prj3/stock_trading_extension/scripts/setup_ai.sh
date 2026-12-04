#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
uv python install 3.11
for kind in qlib finrl; do
  env="$HOME/venvs/quant_$kind"
  if [[ ! -x "$env/bin/python" ]]; then uv venv --python 3.11 "$env"; fi
  uv pip install --python "$env/bin/python" -r "requirements-$kind.txt"
  if [[ "$kind" == finrl ]]; then
    # Avoid unrelated FinRL broker integrations; use its installed official environment file.
    uv pip install --python "$env/bin/python" --no-deps 'finrl==0.3.7'
    "$env/bin/python" -c 'from strategies.framework_worker import load_finrl_environment; from stable_baselines3 import PPO,SAC; print(load_finrl_environment().__name__, "OK")'
  else
    "$env/bin/python" -c 'import qlib,lightgbm; from qlib.contrib.data.loader import Alpha158DL; print("Qlib OK")'
  fi
done
