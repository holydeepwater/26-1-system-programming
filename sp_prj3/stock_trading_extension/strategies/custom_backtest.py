"""Custom strategy simulation on the existing portfolio execution primitives."""
import sys
from pathlib import Path
from copy import deepcopy
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "portfolio"))
from optimizer import optimize_portfolio
from walk_forward import rebalance, calculate_metrics, run_benchmark
from strategy_builder import (
    validate_strategy, select_candidates, evaluate_exit_conditions,
    evaluate_price_exit, allocation_budget
)


def target_weights(prices, config, candidates):
    w = pd.Series(0.0, index=prices.columns)
    if not candidates:
        return w
    budget = allocation_budget(config, len(candidates))["investable_weight"]
    if config["allocation_method"] == "equal_weight" or len(candidates) == 1:
        w.loc[candidates] = budget / len(candidates)
    else:
        window = prices[candidates].tail(config["optimization_lookback"])
        if len(window) < config["optimization_lookback"]:
            raise ValueError("Insufficient optimization history")
        cap = min(1., max(1 / len(candidates), config["max_weight"] / budget))
        optimized = optimize_portfolio(window, method=config["allocation_method"],
                                      risk_free_rate=config["risk_free_rate"],
                                      max_weight=cap)
        w.loc[candidates] = pd.Series(optimized) * budget
    return w


def decision(snapshot, prices, config, held, basis, scheduled):
    """Signals use completed bars; basis uses the same price units as prices."""
    exits = {}
    rows = snapshot.set_index("ticker")
    flags = evaluate_exit_conditions(snapshot, config)
    for ticker in held:
        if ticker not in rows.index:
            raise ValueError(f"Missing signal data: {ticker}")
        reason = evaluate_price_exit(float(rows.loc[ticker, "adj_close"]),
                                     basis[ticker], config)
        if reason:
            exits[ticker] = reason
    for ticker in snapshot.loc[flags, "ticker"]:
        if ticker in held:
            exits.setdefault(ticker, "indicator")
    if not scheduled:
        return None, exits
    blocked = set(exits) | set(snapshot.loc[flags, "ticker"])
    eligible = snapshot[~snapshot["ticker"].isin(blocked)]
    candidates = select_candidates(eligible, config, prices.index[-1])["ticker"].tolist()
    return target_weights(prices, config, candidates), exits


def run_custom_backtest(df, config, start, end, initial_cash=100000., fee_rate=.001):
    validate_strategy(config)
    if not np.isfinite(initial_cash) or initial_cash <= 0 or not 0 <= fee_rate < 1:
        raise ValueError("Invalid capital or fee")
    if pd.Timestamp(start) > pd.Timestamp(end):
        raise ValueError("Invalid dates")
    df = df.copy()
    df["date"] = pd.to_datetime(df["date"])
    tickers = config["universe"]
    all_prices = df[df.ticker.isin(tickers + ["SPY"])].pivot(index="date", columns="ticker", values="adj_close").sort_index()
    if not set(tickers).issubset(all_prices.columns) or "SPY" not in all_prices:
        raise ValueError("Missing strategy or SPY data")
    selected = list(dict.fromkeys(tickers + ["SPY"]))
    common = all_prices[selected].loc[:pd.Timestamp(end)]
    # Permit different listing dates, but require a complete common calendar.
    first_valid = [common[t].first_valid_index() for t in selected]
    if any(d is None for d in first_valid):
        raise ValueError("선택 기간에 데이터가 없는 종목이 있습니다.")
    common = common.loc[max(first_valid):]
    # Fail rather than silently skip a missing trading day.
    if common.isna().any().any():
        raise ValueError("Incomplete common trading calendar")
    prices = common[tickers]
    if not np.isfinite(common.to_numpy()).all() or (common <= 0).any().any():
        raise ValueError("Invalid prices")
    dates = prices.index
    first = dates.searchsorted(pd.Timestamp(start))
    if first < 1 or len(dates) - first < 2:
        raise ValueError("공통 데이터 시작일 이후로 검증 시작일을 조정하세요. 직전 신호일과 최소 2거래일이 필요합니다.")
    snapshots = {d: g.reset_index(drop=True) for d, g in
                 df[df.ticker.isin(tickers)].groupby("date")}
    shares = np.zeros(len(tickers))
    basis = {}
    cash = float(initial_cash)
    history = [dict(date=dates[first-1], equity=cash, cash=cash, market_value=0.,
                    turnover=0., transaction_cost=0., rebalanced=False)]
    trades, weights_log = [], []
    for i in range(first, len(dates)):
        date, signal = dates[i], dates[i-1]
        px = prices.iloc[i].to_numpy(float)
        scheduled = (i - first) % config["rebalance_days"] == 0
        old = shares.copy()
        before = cash + float(old @ px)
        held = [t for j,t in enumerate(tickers) if old[j] > 1e-10]
        weights, exits = decision(snapshots[signal], prices.iloc[:i],
                                  config, held, basis, scheduled)
        cost, turnover = 0., 0.
        if scheduled:
            shares, cash, cost, turnover = rebalance(old, cash, px,
                                                   weights.to_numpy(float), fee_rate)
            for t, w in weights.items():
                weights_log.append(dict(date=date, signal_date=signal, ticker=t, target_weight=w))
        else:
            shares = old.copy()
            for j,t in enumerate(tickers):
                if t in exits:
                    gross = shares[j] * px[j]
                    cost += gross * fee_rate
                    cash += gross * (1 - fee_rate)
                    turnover += gross / before
                    shares[j] = 0.
        for j,t in enumerate(tickers):
            delta = shares[j] - old[j]
            if abs(delta) > 1e-10:
                trades.append(dict(date=date, signal_date=signal, ticker=t,
                                   side="BUY" if delta > 0 else "SELL",
                                   quantity=abs(delta), price=px[j],
                                   fee=abs(delta)*px[j]*fee_rate,
                                   reason=exits.get(t, "rebalance")))
            if shares[j] <= 1e-10:
                basis.pop(t, None)
            elif delta > 1e-10:
                basis[t] = (old[j]*basis.get(t, px[j]) + delta*px[j]) / shares[j]
        market_value = float(shares @ px)
        history.append(dict(date=date, equity=cash+market_value, cash=cash,
                            market_value=market_value, turnover=turnover,
                            transaction_cost=cost, rebalanced=scheduled))
    h = pd.DataFrame(history)
    h["daily_return"] = h.equity.pct_change().fillna(0.)
    h["cumulative_return"] = h.equity / initial_cash - 1
    h["drawdown"] = h.equity / h.equity.cummax() - 1
    b = run_benchmark(common["SPY"], dates[first], initial_cash,
                      config["risk_free_rate"], fee_rate)
    return dict(summary=calculate_metrics(h, config["risk_free_rate"]), history=h,
                benchmark=b, trades=pd.DataFrame(trades, columns=[
                    "date","signal_date","ticker","side","quantity","price","fee","reason"]),
                weights=pd.DataFrame(weights_log))


def regime_analysis(result, df):
    """Classify each return using the previous completed 60-day SPY return."""
    spy = df[df.ticker == "SPY"].sort_values("date").set_index("date")["adj_close"]
    trend = spy.pct_change(60, fill_method=None).shift(1)
    h = result["history"].iloc[1:].copy()
    h["trend"] = h.date.map(trend)
    h["regime"] = np.select([h.trend > .05, h.trend < -.05, h.trend.notna()],
                            ["상승", "하락", "횡보"], default="데이터 부족")
    h["benchmark_return"] = h.date.map(result["benchmark"]["history"].set_index("date")["daily_return"])
    rows = []
    for regime, g in h.groupby("regime"):
        r, b = g.daily_return, g.benchmark_return
        rows.append(dict(regime=regime, days=len(g),
                         strategy_return=(1+r).prod()-1, benchmark_return=(1+b).prod()-1,
                         mean_daily_return=r.mean(), win_rate=(r>0).mean()))
    return pd.DataFrame(rows)


def parameter_search(df, config, start, split, end, values, field,
                     initial_cash=100000., fee_rate=.001):
    """Select solely on training Sharpe; test the winner once after the split."""
    if not pd.Timestamp(start) < pd.Timestamp(split) < pd.Timestamp(end):
        raise ValueError("Invalid training/test split")
    if not 1 <= len(values) <= 30:
        raise ValueError("Choose 1–30 parameter values")
    rows, configs = [], []
    train_end = pd.Timestamp(split) - pd.Timedelta(days=1)
    for value in values:
        c = deepcopy(config)
        if field.startswith("entry:"):
            c["entry_conditions"][int(field.split(":")[1])]["value"] = float(value)
        elif field in ("rebalance_days", "max_positions"):
            if float(value) != int(value):
                raise ValueError("Integer parameter required")
            c[field] = int(value)
        elif field in ("stop_loss", "take_profit", "max_weight", "cash_reserve"):
            c[field] = float(value)
        else:
            raise ValueError("Unsupported parameter")
        try:
            r = run_custom_backtest(df,c,start,train_end,initial_cash,fee_rate)
            rows.append(dict(value=value, **r["summary"], error=""))
        except (ValueError, RuntimeError) as exc:
            rows.append(dict(value=value, sharpe_ratio=np.nan, error=str(exc)))
        configs.append(c)
    table = pd.DataFrame(rows)
    valid = table[np.isfinite(table.sharpe_ratio)]
    if valid.empty:
        raise ValueError("No valid training results")
    winner = configs[valid.sharpe_ratio.idxmax()]
    test = run_custom_backtest(df,winner,split,end,initial_cash,fee_rate)
    return table, winner, test
