# QUANT LAB | AI-Driven Quantitative Research
React/TypeScript UI · Python research API · C paper-trading server

## Quick start (Windows WSL / Linux)
No broker account or paid LLM API required. Requires Git, Node.js 22+, npm, gcc, make, uv. Install prerequisites using your OS package manager; see [uv](https://docs.astral.sh/uv/getting-started/installation/) and [Node](https://nodejs.org/).

```bash
git clone -b stock-extension https://github.com/holydeepwater/26-1-system-programming.git
cd 26-1-system-programming/sp_prj3/stock_trading_extension
bash scripts/setup.sh
bash scripts/start.sh
```
Open http://localhost:8000. Stop with Ctrl+C. Port 8000 serves the built UI and API; 8081 is local paper server. Do not run alongside another server on these ports. The default setup uses synthetic data and requires no Yahoo download. Existing local data and environments are preserved. To install optional AI environments and acquire historical data:
```bash
bash scripts/setup.sh --ai --historical
```
Historical Yahoo data availability is external; end date is exclusive (2026-01-01). No real-time guarantee. Qlib/FinRL use separate Python 3.11 environments in ~/venvs. FinRL loads the official installed StockTradingEnv directly, excluding unrelated broker imports. No RD-Agent.
Dependency ranges are specified; full transitive lockfiles are not yet available.

## Docker (local only)
With Docker Compose installed:
```bash
docker compose up --build
```
Open http://localhost:8000. Named volumes preserve generated/downloaded data, strategies, paper state. `docker compose down` stops without deleting volumes. Do not use `down -v` unless intentionally resetting data. Core Docker image excludes optional Qlib/FinRL environments; use WSL setup for these. Port 8081 is not published. Never expose the full application to the public internet: it has no multi-user authentication and paper account state is shared within the instance.

## Try a strategy
1. Open 전략 보관함 → 전략 가져오기 and select examples/momentum.json.
2. In 전략 설계·백테스트 choose sample (synthetic) or historical (downloaded), set dates, $100,000 capital and 0.1% per-side fees.
3. Click 백테스트 실행; compare return, drawdown, Sharpe, fees and SPY benchmark. Sample SPY is synthetic too.
4. Adjust rules and rerun. Use 자산배분 / 표본 외 검증 with sufficient lookback.
5. AI research: select historical, 2024-01-01 to 2025-12-31, existing equity universe, then LightGBM/Ridge/HRP or Qlib/FinRL. FinRL PPO 2048 steps is a smoke test only.
6. Paper: use 수동 거래, port 8081, register a new local account. All orders are simulated. Do not reuse an existing account unless intended.

## Browser-only portfolio demo
Open [demo/index.html](demo/index.html) locally in a browser, or serve it as a static site. It computes a separate seeded synthetic momentum backtest in JavaScript; it does not call Python, C, Qlib, FinRL, external data or any account API. GitHub Pages publication requires enabling Pages for this repository. The full application is not the static demo.

## Architecture
```text
React UI → Starlette JSON API → indicator / screening / strategy / portfolio engines
                             → isolated Qlib / FinRL Python workers (optional)
                             → socket client → C concurrent paper-trading server
```
Qlib uses Alpha158 definitions without unavailable VWAP features; FinRL uses PPO/SAC via Stable-Baselines3. Historical validation is not proof of future returns. Survivorship bias, slippage, taxes and repeated-testing overfit are not fully modeled.

## Verification
```bash
~/venvs/quant_core/bin/python scripts/smoke_test.py
(cd frontend && npm run build)
```
The smoke test checks synthetic backtest and signal chronology. Setup and Docker builds must be verified on the target machine; optional AI imports alone do not establish successful training.
