
import numpy as np
import pandas as pd

from strategies import (
    buy_and_hold,
    equal_weight,
    momentum,
    balanced_60_40,
    benchmark_spy
)


def load_prices(path):

    df = pd.read_csv(path)

    df["date"] = pd.to_datetime(df["date"])

    prices = df.pivot(
        index="date",
        columns="ticker",
        values="adj_close"
    )

    prices = prices.sort_index()

    prices = prices.dropna()

    if prices.empty:
        raise ValueError("No valid price data")

    if not np.isfinite(prices.to_numpy()).all():
        raise ValueError("Non-finite prices")

    if (prices <= 0).any().any():
        raise ValueError("Invalid prices")

    return prices


def run_backtest(
    prices,
    strategy,
    initial_cash=100000,
    transaction_cost=0.001,
    lookback=60,
    top_n=3,
    start=None
):

    if initial_cash <= 0:
        raise ValueError("Invalid initial cash")

    if not 0 <= transaction_cost < 1:
        raise ValueError("Invalid transaction cost")

    if lookback <= 0 or top_n <= 0:
        raise ValueError("Invalid strategy parameters")

    prices = prices.sort_index()

    cash = float(initial_cash)

    holdings = pd.Series(
        0.0,
        index=prices.columns
    )

    records = []

    equities = [
        ticker for ticker in prices.columns
        if ticker not in ["SPY", "TLT"]
    ]

    previous_month = None

    for i, date in enumerate(prices.index):

        if start is not None:
            if date < pd.Timestamp(start):
                continue

        current_prices = prices.iloc[i]

        equity = (
            cash
            + (holdings * current_prices).sum()
        )

        month = (date.year, date.month)

        first_day = previous_month is None

        new_month = month != previous_month

        should_rebalance = (
            first_day or new_month
        )

        if strategy in ["buy_hold", "benchmark"]:
            should_rebalance = first_day

        turnover = 0.0
        fee = 0.0

        # Use only prices from previous trading days
        historical = prices.iloc[:i]

        if should_rebalance:

            if strategy == "buy_hold":

                weights = buy_and_hold(
                    historical, equities
                )

            elif strategy == "equal_weight":

                weights = equal_weight(
                    historical, equities
                )

            elif strategy == "momentum":

                weights = momentum(
                    historical[equities],
                    lookback=lookback,
                    top_n=top_n
                )

            elif strategy == "60_40":

                weights = balanced_60_40(
                    historical
                )

            elif strategy == "benchmark":

                weights = benchmark_spy(
                    historical
                )

            else:
                raise ValueError(
                    f"Unknown strategy: {strategy}"
                )

            if not weights.empty:

                weights = weights.reindex(
                    prices.columns,
                    fill_value=0.0
                )

                current_values = (
                    holdings * current_prices
                )

                # Calculate fee-adjusted equity
                # using fixed-point iteration
                investable = equity

                for _ in range(100):

                    targets = weights * investable

                    turnover = (
                        targets - current_values
                    ).abs().sum()

                    fee = (
                        turnover * transaction_cost
                    )

                    updated = equity - fee

                    if abs(updated - investable) < 1e-8:
                        investable = updated
                        break

                    investable = updated

                target_values = (
                    weights * investable
                )

                holdings = (
                    target_values / current_prices
                )

                cash = (
                    investable - target_values.sum()
                )

                equity = (
                    cash
                    + (holdings * current_prices).sum()
                )

        records.append({
            "date": date,
            "strategy": strategy,
            "cash": cash,
            "market_value": (
                holdings * current_prices
            ).sum(),
            "equity": equity,
            "turnover": turnover,
            "transaction_cost": fee
        })

        previous_month = month

    result = pd.DataFrame(records)

    if result.empty:
        raise ValueError("Empty backtest result")

    result["daily_return"] = (
        result["equity"].pct_change()
    )

    result.loc[
        result.index[0], "daily_return"
    ] = (
        result.iloc[0]["equity"]
        / initial_cash - 1
    )

    result["cumulative_return"] = (
        result["equity"] / initial_cash - 1
    )

    return result
