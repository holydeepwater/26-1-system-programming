
import numpy as np
import pandas as pd

from optimizer import (
    estimate_parameters,
    optimize_portfolio,
    portfolio_return,
    portfolio_volatility,
    portfolio_sharpe
)


def maximum_feasible_return(mu, max_weight):

    order = np.argsort(-mu)

    w = np.zeros(len(mu))

    remaining = 1.0

    for i in order:

        allocation = min(
            max_weight,
            remaining
        )

        w[i] = allocation

        remaining -= allocation

        if remaining <= 1e-10:
            break

    if remaining > 1e-8:
        raise ValueError("Infeasible constraints")

    return float(w @ mu)


def calculate_efficient_frontier(
    prices,
    risk_free_rate=0.02,
    max_weight=1.0,
    points=50
):

    if points < 2:
        raise ValueError("At least two points required")

    mu, cov = estimate_parameters(prices)

    tickers = list(mu.index)

    mu = mu.to_numpy()
    cov = cov.to_numpy()

    min_var = optimize_portfolio(
        prices,
        method="minimum_variance",
        risk_free_rate=risk_free_rate,
        max_weight=max_weight
    )

    w_min = np.array([
        min_var[t]
        for t in tickers
    ])

    min_return = portfolio_return(
        w_min, mu
    )

    max_return = maximum_feasible_return(
        mu, max_weight
    )

    targets = np.linspace(
        min_return,
        max_return,
        points
    )

    results = []

    for target in targets:

        weights = optimize_portfolio(
            prices,
            method="efficient_frontier",
            risk_free_rate=risk_free_rate,
            max_weight=max_weight,
            target_return=target
        )

        w = np.array([
            weights[t]
            for t in tickers
        ])

        row = {
            "target_return": target,
            "expected_return": portfolio_return(
                w, mu
            ),
            "volatility": portfolio_volatility(
                w, cov
            ),
            "sharpe_ratio": portfolio_sharpe(
                w, mu, cov, risk_free_rate
            )
        }

        for ticker, weight in weights.items():

            row[f"weight_{ticker}"] = weight

        results.append(row)

    return pd.DataFrame(results)


def generate_random_portfolios(
    prices,
    risk_free_rate=0.02,
    max_weight=1.0,
    samples=3000,
    seed=42
):

    mu, cov = estimate_parameters(prices)

    tickers = list(mu.index)

    mu = mu.to_numpy()
    cov = cov.to_numpy()

    n = len(tickers)

    rng = np.random.default_rng(seed)

    if n * max_weight < 1 - 1e-10:
        raise ValueError("Infeasible constraints")

    equal_weight = np.full(n, 1 / n)

    weights = equal_weight.copy()

    results = []

    # Generate feasible portfolios by
    # transferring weights between assets.
    for step in range(samples * 10):

        if n > 1:

            i, j = rng.choice(
                n, size=2, replace=False
            )

            lower = max(
                -weights[i],
                weights[j] - max_weight
            )

            upper = min(
                max_weight - weights[i],
                weights[j]
            )

            if upper > lower:

                delta = rng.uniform(
                    lower, upper
                )

                weights[i] += delta
                weights[j] -= delta

        if step % 10 != 9:
            continue

        w = weights.copy()

        row = {
            "expected_return": portfolio_return(
                w, mu
            ),
            "volatility": portfolio_volatility(
                w, cov
            ),
            "sharpe_ratio": portfolio_sharpe(
                w, mu, cov, risk_free_rate
            )
        }

        for ticker, weight in zip(tickers, w):

            row[f"weight_{ticker}"] = weight

        results.append(row)

    return pd.DataFrame(results)
