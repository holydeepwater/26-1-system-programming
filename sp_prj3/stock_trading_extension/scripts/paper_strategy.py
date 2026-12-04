"""Local C-server paper execution. No broker credentials or real orders."""
import sys
import re
import json
import hashlib
import math
import fcntl
from pathlib import Path
from datetime import datetime
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "strategies"))
from indicators import calculate_indicators
from strategy_builder import validate_strategy, strategy_to_json
from custom_backtest import decision
from latest_market import refresh_history, fetch_quotes, check_quotes, NY
from trading_client import TradingClient
from symbol_registry import symbols as registered_symbols, common_prices

STATE = ROOT / "runtime" / "paper_automation"


def login(client, account):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,31}", account):
        raise ValueError("계좌 ID 형식 오류")
    reply = client.command("login " + account)
    if reply != "[login] success":
        raise RuntimeError(reply)


def read_account(client, symbols):
    balance = client.command("balance")
    m = re.fullmatch(r"Cash: (\d+)\s+Reserved Cash: (\d+)\s+Available Cash: (\d+)", balance)
    if not m:
        raise RuntimeError("예수금 응답 오류: " + balance)
    cash, reserved, available = map(int, m.groups())
    if reserved or available != cash:
        raise ValueError("미체결 매수 주문을 먼저 취소하세요.")
    response = client.command("portfolio")
    if not response.startswith("Account:"):
        raise RuntimeError(response)
    by_id = symbols.set_index("stock_id").ticker.to_dict()
    positions, cost = {}, {}
    pattern = r"Stock (\d+) \| Qty: (\d+)\s+Reserved: (\d+) \| Available: (\d+)\s+Avg Cost: ([\d.]+) \| Price: (\d+)"
    matches = list(re.finditer(pattern, response))
    if len(matches) != len(re.findall(r"Stock \d+ \| Qty:", response)):
        raise ValueError("보유 종목 파싱 실패")
    for match in matches:
        sid, qty, held, free, avg, price = match.groups()
        if int(held) or int(free) != int(qty):
            raise ValueError("미체결 매도 주문을 먼저 취소하세요.")
        ticker = by_id[int(sid)]
        positions[ticker] = int(qty)
        cost[ticker] = float(avg) / 100
    total = re.search(r"Market Value: (\d+)", response)
    if not total or (int(total[1]) > 0 and not positions):
        raise ValueError("보유 종목 응답 불완전")
    return cash, positions, cost


def sync_prices(client, quotes):
    if client.command("market stop") != "[market] stopped":
        raise RuntimeError("시장 시뮬레이션 정지 실패")
    for q in quotes.itertuples(index=False):
        reply = client.command(f"setprice {q.stock_id} {q.price_cents}")
        if not reply.startswith("[setprice] success"):
            raise RuntimeError(reply)


def fingerprint(config):
    return hashlib.sha256(strategy_to_json(config).encode()).hexdigest()


def plan_orders(client, account, config, history, quotes, last_rebalance):
    validate_strategy(config)
    login(client, account)
    df = calculate_indicators(history)
    date = df.date.max()
    tickers = config["universe"]
    quotes = quotes[quotes.ticker.isin(tickers)].copy()
    if set(quotes.ticker)!=set(tickers):
        raise ValueError("전략 종목 시세가 누락되었습니다.")
    check_quotes(quotes, date)
    prices = common_prices(df,tickers,date)
    for sid in quotes.stock_id:
        if not client.command(f"price {int(sid)}").startswith("Stock "):
            raise ValueError("전략 종목을 모의 서버에 먼저 등록하세요.")
    snap = df[(df.date == date) & df.ticker.isin(tickers)].copy()
    cash, positions, raw_basis = read_account(client, registered_symbols())
    if set(positions) - set(tickers):
        raise ValueError("전략에 포함되지 않은 보유 종목이 있습니다. 별도 계좌를 사용하세요.")
    quote = quotes.set_index("ticker").price_cents.to_dict()
    # Convert raw server purchase basis to the signal day's adjusted-price scale.
    ratio = (snap.set_index("ticker").adj_close / snap.set_index("ticker").close).to_dict()
    basis = {t: v*ratio[t] for t,v in raw_basis.items()}
    scheduled = last_rebalance is None or (
        (prices.index > pd.Timestamp(last_rebalance)).sum() >= config["rebalance_days"])
    weights, exits = decision(snap, prices, config, list(positions), basis, scheduled)
    equity = cash + sum(q*quote[t] for t,q in positions.items())
    if equity <= 0:
        raise ValueError("모의 계좌에 자금을 입금하세요.")
    if scheduled:
        target = {t: math.floor(equity*float(weights[t])/quote[t]) for t in tickers}
    else:
        target = {t: 0 if t in exits else positions.get(t,0) for t in tickers}
    orders = []
    for t in tickers:
        delta = target[t] - positions.get(t,0)
        if delta:
            orders.append(dict(ticker=t, stock_id=int(quotes.loc[quotes.ticker==t,"stock_id"].iloc[0]),
                               side="sell" if delta < 0 else "buy", quantity=abs(delta),
                               price_cents=int(quote[t]), reason=exits.get(t,"rebalance")))
    orders.sort(key=lambda x: x["side"] != "sell")
    return dict(signal_date=date.date().isoformat(), scheduled=bool(scheduled),
                orders=orders, cash=cash, positions=positions,
                equity=equity, strategy=fingerprint(config))


def state_path(port, account):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,31}", account):
        raise ValueError("계좌 ID 형식 오류")
    STATE.mkdir(parents=True, exist_ok=True)
    return STATE / f"{int(port)}_{account}.json"


def read_state(port, account):
    p = state_path(port, account)
    return json.loads(p.read_text()) if p.exists() else {}


def preview(port, account, config, history, quotes):
    state = read_state(port, account)
    if state.get("status") == "pending":
        raise RuntimeError("이전 주문 결과가 불명확합니다. 거래 이력을 확인하세요.")
    if state.get("strategy") not in (None, fingerprint(config)):
        raise ValueError("이 계좌는 다른 전략에 연결되어 있습니다. 새 모의 계좌를 사용하세요.")
    with TradingClient(port=int(port)) as client:
        return plan_orders(client, account, config, history, quotes, state.get("last_rebalance"))


def execute(port, account, config, history, quotes, approved=None):
    path = state_path(port, account)
    # A durable pending marker blocks retries after an ambiguous network failure.
    def write(obj):
        tmp = path.with_suffix(".tmp")
        with tmp.open("w", encoding="utf-8") as f:
            json.dump(obj,f,ensure_ascii=False)
            f.flush()
            import os
            os.fsync(f.fileno())
        tmp.replace(path)
    with path.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        state = read_state(port, account)
        if state.get("status") == "pending":
            raise RuntimeError("이전 주문 결과 불명확: 자동 재시도 금지")
        if state.get("strategy") not in (None, fingerprint(config)):
            raise ValueError("다른 전략에 연결된 계좌입니다.")
        with TradingClient(port=int(port)) as client:
            plan = plan_orders(client, account, config, history, quotes, state.get("last_rebalance"))
            if state.get("last_signal") == plan["signal_date"]:
                return {"status":"skipped","message":"해당 신호일은 이미 처리했습니다.","orders":[]}
            if approved is not None and plan != approved:
                raise ValueError("계좌 또는 주문안이 변경되었습니다. 다시 확인하세요.")
            record = dict(state, status="pending", strategy=plan["strategy"],
                          last_signal=plan["signal_date"], orders=plan["orders"], replies=[])
            write(record)
            try:
                quotes = quotes[quotes.ticker.isin(config["universe"])].copy()
                check_quotes(quotes, plan["signal_date"])
                sync_prices(client,quotes)
                for order in plan["orders"]:
                    side, sid, qty = order["side"],order["stock_id"],order["quantity"]
                    check_quotes(quotes, plan["signal_date"])
                    if client.command("market status") != "Market: STOPPED":
                        raise RuntimeError("시장 시뮬레이션이 다시 시작되었습니다.")
                    if client.command(f"price {sid}") != f"Stock {sid} | Price: {order['price_cents']}":
                        raise RuntimeError("서버 가격 변경: 주문 중단")
                    reply = client.command(f"{side} {sid} {qty}")
                    record["replies"].append(dict(order=order,reply=reply))
                    write(record)
                    if not reply.startswith(f"[{side}] success"):
                        raise RuntimeError("주문 일부 실패: " + reply)
                record["status"] = "completed"
                if plan["scheduled"]:
                    record["last_rebalance"] = plan["signal_date"]
                write(record)
            except Exception:
                # No blind retry, because earlier orders may already have filled.
                raise
            return record
