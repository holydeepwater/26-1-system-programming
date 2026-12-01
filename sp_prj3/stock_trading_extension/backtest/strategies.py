
import pandas as pd


def buy_and_hold(prices, tickers=None):

    if tickers is None:
        tickers = list(prices.columns)

    if not tickers:
        raise ValueError("No investment assets")

    return pd.Series(
        1.0 / len(tickers),
        index=tickers,
        dtype=float
    )


def equal_weight(prices, tickers=None):

    return buy_and_hold(prices, tickers)


def momentum(prices, lookback=60, top_n=3):

    if lookback <= 0 or top_n <= 0:
        raise ValueError("Invalid strategy parameters")

    if len(prices) < lookback + 1:
        return pd.Series(dtype=float)

    returns = (
        prices.iloc[-1]
        / prices.iloc[-lookback - 1]
        - 1
    )

    returns = returns.dropna()

    selected = returns.nlargest(top_n)

    if selected.empty:
        return pd.Series(dtype=float)

    return pd.Series(
        1.0 / len(selected),
        index=selected.index,
        dtype=float
    )


def balanced_60_40(prices):

    required = ["SPY", "TLT"]

    if not all(
        ticker in prices.columns
        for ticker in required
    ):
        raise ValueError("SPY and TLT are required")

    return pd.Series({
        "SPY": 0.6,
        "TLT": 0.4
    })


def benchmark_spy(prices):

    if "SPY" not in prices.columns:
        raise ValueError("SPY is required")

    return pd.Series({"SPY": 1.0})
