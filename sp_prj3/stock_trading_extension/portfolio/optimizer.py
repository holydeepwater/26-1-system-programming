

import numpy as np
import pandas as pd

from scipy.optimize import minimize

from portfolio_analysis import (
    calculate_returns,
    TRADING_DAYS
)


def estimate_parameters(prices):

    returns = calculate_returns(prices)

    mu = returns.mean() * TRADING_DAYS
    cov = returns.cov() * TRADING_DAYS

    if not np.isfinite(mu.to_numpy()).all():
        raise ValueError("Invalid expected returns")

    if not np.isfinite(cov.to_numpy()).all():
        raise ValueError("Invalid covariance")

    return mu, cov


def portfolio_return(w, mu):
    return float(w @ mu)


def portfolio_variance(w, cov):
    return float(w @ cov @ w)


def portfolio_volatility(w, cov):
    return np.sqrt(
        max(portfolio_variance(w, cov), 0)
    )


def portfolio_sharpe(w, mu, cov, rf):

    vol = portfolio_volatility(w, cov)

    if vol <= 1e-12:
        return np.nan

    return (
        portfolio_return(w, mu) - rf
    ) / vol


def risk_contribution(w, cov):

    variance = portfolio_variance(w, cov)

    if variance <= 1e-12:
        raise ValueError(
            "Portfolio variance is zero"
        )

    return w * (cov @ w) / variance


def optimize_portfolio(
    prices,
    method="minimum_variance",
    risk_free_rate=0.02,
    max_weight=1.0,
    target_return=None
):

    mu, cov = estimate_parameters(prices)

    tickers = mu.index

    mu = mu.to_numpy()
    cov = cov.to_numpy()

    n = len(tickers)

    if not 0 < max_weight <= 1:
        raise ValueError("Invalid maximum weight")

    if n * max_weight < 1 - 1e-10:
        raise ValueError(
            "Infeasible maximum weight"
        )

    if not np.isfinite(risk_free_rate):
        raise ValueError("Invalid risk-free rate")

    w0 = np.full(n, 1 / n)

    bounds = [
        (0.0, max_weight)
        for _ in range(n)
    ]

    constraints = [{
        "type": "eq",
        "fun": lambda w: np.sum(w) - 1
    }]

    if method == "equal_weight":

        return dict(zip(tickers, w0))

    elif method == "minimum_variance":

        objective = lambda w: (
            portfolio_variance(w, cov)
        )

    elif method == "maximum_sharpe":

        def objective(w):

            sharpe = portfolio_sharpe(
                w, mu, cov, risk_free_rate
            )

            if not np.isfinite(sharpe):
                return 1e10

            return -sharpe

    elif method == "risk_parity":

        def objective(w):

            variance = portfolio_variance(w, cov)

            if variance <= 1e-12:
                return 1e10

            rc = risk_contribution(w, cov)

            return np.sum(
                (rc - 1 / n) ** 2
            )

    elif method == "efficient_frontier":

        if target_return is None:
            raise ValueError(
                "Target return is required"
            )

        objective = lambda w: (
            portfolio_variance(w, cov)
        )

        constraints.append({
            "type": "eq",
            "fun": lambda w: (
                portfolio_return(w, mu)
                - target_return
            )
        })

    else:

        raise ValueError(
            f"Unknown method: {method}"
        )

    # Multiple initial points for nonlinear objectives
    starts = [w0]

    if method in [
        "maximum_sharpe",
        "risk_parity"
    ]:

        rng = np.random.default_rng(42)

        for _ in range(20):

            random_w = rng.dirichlet(
                np.ones(n)
            )

            if np.max(random_w) <= max_weight:
                starts.append(random_w)

    valid_results = []

    for start in starts:

        result = minimize(
            objective,
            start,
            method="SLSQP",
            bounds=bounds,
            constraints=constraints,
            options={
                "maxiter": 2000,
                "ftol": 1e-12
            }
        )

        w = result.x

        if not result.success:
            continue

        if not np.isfinite(result.fun):
            continue

        if abs(w.sum() - 1) > 1e-6:
            continue

        if np.min(w) < -1e-8:
            continue

        if np.max(w) > max_weight + 1e-6:
            continue

        if target_return is not None:
            if abs(w @ mu - target_return) > 1e-6:
                continue

        valid_results.append(result)

    if not valid_results:

        raise RuntimeError(
            f"Optimization failed: {method}"
        )

    best = min(
        valid_results,
        key=lambda r: r.fun
    )

    weights = np.clip(
        best.x, 0, max_weight
    )

    weights /= weights.sum()

    return dict(
        zip(tickers, weights)
    )
