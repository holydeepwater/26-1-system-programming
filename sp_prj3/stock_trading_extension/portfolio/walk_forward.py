
import numpy as np
import pandas as pd

from optimizer import optimize_portfolio


METHODS = [
    "equal_weight",
    "minimum_variance",
    "maximum_sharpe",
    "risk_parity"
]


def rebalance(
    shares,
    cash,
    prices,
    weights,
    fee_rate
):

    current_values = shares * prices

    equity = cash + current_values.sum()

    if equity <= 0:
        raise ValueError("Non-positive equity")

    # Calculate target equity after transaction costs.
    # E_after + fee * traded_value = E_before

    lower = 0.0
    upper = equity

    for _ in range(60):

        middle = (lower + upper) / 2

        target_values = middle * weights

        traded_value = np.abs(
            target_values - current_values
        ).sum()

        fee = traded_value * fee_rate

        if middle + fee > equity:
            upper = middle
        else:
            lower = middle

    net_equity = (lower + upper) / 2

    target_values = net_equity * weights

    traded_value = np.abs(
        target_values - current_values
    ).sum()

    cost = traded_value * fee_rate

    new_shares = target_values / prices

    new_cash = (
        equity
        - target_values.sum()
        - cost
    )

    return (
        new_shares,
        new_cash,
        cost,
        traded_value / equity
    )


def run_validation(
    prices,
    method,
    mode="walk_forward",
    lookback=252,
    rebalance_days=21,
    initial_cash=100000,
    risk_free_rate=0.02,
    max_weight=0.3,
    fee_rate=0.001,
    test_start=None
):

    if mode not in [
        "out_of_sample",
        "walk_forward"
    ]:
        raise ValueError("Invalid validation mode")

    if lookback < 3 or rebalance_days < 1:
        raise ValueError("Invalid window size")

    if not 0 <= fee_rate < 1:
        raise ValueError("Invalid fee rate")

    if initial_cash <= 0:
        raise ValueError("Invalid initial cash")

    prices = prices.sort_index()

    if prices.index.has_duplicates:
        raise ValueError("Duplicate dates")

    values = prices.to_numpy(dtype=float)

    if (
        not np.isfinite(values).all()
        or (values <= 0).any()
    ):
        raise ValueError("Invalid prices")

    tickers = list(prices.columns)

    if test_start is None:

        first_test = lookback

    else:

        first_test = prices.index.searchsorted(
            pd.Timestamp(test_start)
        )

    if first_test < lookback:
        raise ValueError("Insufficient training data")

    if first_test >= len(prices):
        raise ValueError("No test data")

    shares = np.zeros(len(tickers))

    cash = float(initial_cash)

    history = [{
        "date": prices.index[first_test - 1],
        "equity": initial_cash,
        "cash": initial_cash,
        "market_value": 0.0,
        "transaction_cost": 0.0,
        "turnover": 0.0,
        "rebalanced": False
    }]

    weight_history = []

    for i in range(first_test, len(prices)):

        current_prices = values[i]

        should_rebalance = (
            i == first_test
            or (
                mode == "walk_forward"
                and (i - first_test)
                % rebalance_days == 0
            )
        )

        cost = 0.0
        turnover = 0.0

        if should_rebalance:

            # Only use data available before execution.
            training = prices.iloc[
                i - lookback:i
            ]

            weights = optimize_portfolio(
                training,
                method=method,
                risk_free_rate=risk_free_rate,
                max_weight=max_weight
            )

            w = np.array([
                weights[t]
                for t in tickers
            ])

            shares, cash, cost, turnover = (
                rebalance(
                    shares,
                    cash,
                    current_prices,
                    w,
                    fee_rate
                )
            )

            for ticker, weight in weights.items():

                weight_history.append({
                    "date": prices.index[i],
                    "signal_date": prices.index[i - 1],
                    "training_start": training.index[0],
                    "training_end": training.index[-1],
                    "ticker": ticker,
                    "target_weight": weight
                })

        market_value = float(
            shares @ current_prices
        )

        equity = cash + market_value

        history.append({
            "date": prices.index[i],
            "equity": equity,
            "cash": cash,
            "market_value": market_value,
            "transaction_cost": cost,
            "turnover": turnover,
            "rebalanced": should_rebalance
        })

    history = pd.DataFrame(history)

    history["daily_return"] = (
        history["equity"]
        .pct_change()
        .fillna(0.0)
    )

    history["cumulative_return"] = (
        history["equity"] / initial_cash - 1
    )

    history["drawdown"] = (
        history["equity"]
        / history["equity"].cummax()
        - 1
    )

    weights_df = pd.DataFrame(
        weight_history
    )

    summary = calculate_metrics(
        history,
        risk_free_rate
    )

    return {
        "summary": summary,
        "history": history,
        "weights": weights_df
    }


def calculate_metrics(
    history,
    risk_free_rate=0.02
):

    equity = history["equity"]

    returns = (
        equity.pct_change().dropna()
    )

    days = len(returns)

    if days < 2:
        raise ValueError("Insufficient test data")

    initial = equity.iloc[0]
    final = equity.iloc[-1]

    total_return = final / initial - 1

    cagr = (
        (final / initial)
        ** (252 / days)
        - 1
    )

    volatility = (
        returns.std() * np.sqrt(252)
    )

    annual_return = returns.mean() * 252

    sharpe = (
        (annual_return - risk_free_rate)
        / volatility
        if volatility > 1e-12
        else np.nan
    )

    drawdown = (
        equity / equity.cummax() - 1
    )

    return {
        "initial_cash": initial,
        "final_equity": final,
        "total_return": total_return,
        "cagr": cagr,
        "annualized_volatility": volatility,
        "sharpe_ratio": sharpe,
        "max_drawdown": drawdown.min(),
        "total_transaction_cost":
            history["transaction_cost"].sum(),
        "annualized_turnover":
            history["turnover"].sum() * 252 / days,
        "rebalance_count":
            int(history["rebalanced"].sum()),
        "trading_days": days
    }


def run_benchmark(
    prices,
    start_date,
    initial_cash=100000,
    risk_free_rate=0.02,
    fee_rate=0.001
):

    prices = prices.sort_index()

    first = prices.index.get_loc(
        pd.Timestamp(start_date)
    )

    if first < 1:
        raise ValueError(
            "Benchmark requires an initial date"
        )

    # Include initial cash before first execution.
    prices = prices.iloc[first - 1:]

    first_price = float(prices.iloc[1])

    amount = initial_cash / (1 + fee_rate)

    shares = amount / first_price

    cost = amount * fee_rate

    history = pd.DataFrame({
        "date": prices.index,
        "equity": prices.to_numpy() * shares,
        "transaction_cost": 0.0,
        "turnover": 0.0,
        "rebalanced": False
    })

    history.loc[0, "equity"] = initial_cash
    history.loc[1, "transaction_cost"] = cost

    history.loc[1, "turnover"] = (
        amount / initial_cash
    )

    history.loc[1, "rebalanced"] = True

    history["daily_return"] = (
        history["equity"]
        .pct_change()
        .fillna(0.0)
    )

    history["cumulative_return"] = (
        history["equity"] / initial_cash - 1
    )

    history["drawdown"] = (
        history["equity"]
        / history["equity"].cummax()
        - 1
    )

    return {
        "summary": calculate_metrics(
            history, risk_free_rate
        ),
        "history": history
    }
