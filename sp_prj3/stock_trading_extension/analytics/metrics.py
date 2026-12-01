
import numpy as np
import pandas as pd


TRADING_DAYS = 252


def safe_divide(numerator, denominator):

    if not np.isfinite(denominator):
        return np.nan

    if abs(denominator) < 1e-12:
        return np.nan

    return numerator / denominator


def calculate_drawdown(equity, initial_cash):

    equity = equity.astype(float)

    running_max = equity.cummax().clip(
        lower=initial_cash
    )

    return equity / running_max - 1


def calculate_metrics(
    result,
    initial_cash,
    benchmark_returns=None,
    risk_free_rate=0.02
):

    result = result.sort_values("date").copy()

    equity = result["equity"].astype(float)

    returns = result["daily_return"].dropna()

    if len(returns) < 2:
        raise ValueError("Insufficient return data")

    if initial_cash <= 0:
        raise ValueError("Invalid initial capital")

    if (equity <= 0).any():
        raise ValueError("Non-positive equity")

    if not np.isfinite(returns).all():
        raise ValueError("Invalid returns")

    if risk_free_rate <= -1:
        raise ValueError("Invalid risk-free rate")

    n_days = len(returns)

    daily_rf = (
        (1 + risk_free_rate)
        ** (1 / TRADING_DAYS)
        - 1
    )

    excess_returns = returns - daily_rf

    # Total return
    total_return = (
        equity.iloc[-1] / initial_cash - 1
    )

    # Annualized compound return
    cagr = (
        (equity.iloc[-1] / initial_cash)
        ** (TRADING_DAYS / n_days)
        - 1
    )

    # Annualized volatility
    volatility = (
        returns.std(ddof=1)
        * np.sqrt(TRADING_DAYS)
    )

    # Sharpe ratio
    sharpe = safe_divide(
        excess_returns.mean()
        * TRADING_DAYS,
        volatility
    )

    # Downside deviation
    downside = np.minimum(
        excess_returns.to_numpy(), 0
    )

    downside_deviation = (
        np.sqrt(np.mean(downside ** 2))
        * np.sqrt(TRADING_DAYS)
    )

    # Sortino ratio
    sortino = safe_divide(
        excess_returns.mean()
        * TRADING_DAYS,
        downside_deviation
    )

    # Maximum drawdown
    drawdown = calculate_drawdown(
        equity, initial_cash
    )

    mdd = drawdown.min()

    # Calmar ratio
    calmar = safe_divide(
        cagr, abs(mdd)
    )

    # Positive return frequency
    win_rate = (returns > 0).mean()

    # Annualized gross turnover
    previous_equity = equity.shift(1)
    previous_equity.iloc[0] = initial_cash

    turnover = (
        result["turnover"] / previous_equity
    ).mean() * TRADING_DAYS

    metrics = {
        "total_return": total_return,
        "cagr": cagr,
        "annualized_volatility": volatility,
        "sharpe_ratio": sharpe,
        "sortino_ratio": sortino,
        "max_drawdown": mdd,
        "calmar_ratio": calmar,
        "win_rate": win_rate,
        "annualized_turnover": turnover,
        "total_transaction_cost": (
            result["transaction_cost"].sum()
        ),
        "final_equity": equity.iloc[-1],
        "trading_days": n_days
    }

    # Benchmark-relative metrics
    if benchmark_returns is not None:

        strategy_returns = result.set_index(
            "date"
        )["daily_return"]

        aligned = pd.concat(
            [
                strategy_returns.rename("strategy"),
                benchmark_returns.rename("benchmark")
            ],
            axis=1,
            join="inner"
        ).dropna()

        if len(aligned) < 2:
            raise ValueError(
                "Insufficient benchmark overlap"
            )

        strategy = aligned["strategy"]
        benchmark = aligned["benchmark"]

        active_returns = strategy - benchmark

        beta = safe_divide(
            strategy.cov(benchmark),
            benchmark.var(ddof=1)
        )

        alpha = (
            (strategy - daily_rf).mean()
            - beta * (benchmark - daily_rf).mean()
        ) * TRADING_DAYS

        tracking_error = (
            active_returns.std(ddof=1)
            * np.sqrt(TRADING_DAYS)
        )

        information_ratio = safe_divide(
            active_returns.mean()
            * TRADING_DAYS,
            tracking_error
        )

        benchmark_total = (
            (1 + benchmark).prod() - 1
        )

        strategy_total = (
            (1 + strategy).prod() - 1
        )

        metrics.update({
            "alpha": alpha,
            "beta": beta,
            "tracking_error": tracking_error,
            "information_ratio": information_ratio,
            "excess_return": (
                strategy_total - benchmark_total
            )
        })

    return metrics
