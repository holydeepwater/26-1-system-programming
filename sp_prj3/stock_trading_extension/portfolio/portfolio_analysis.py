
from pathlib import Path

import numpy as np
import pandas as pd


TRADING_DAYS = 252


def load_prices(
    data_path,
    tickers,
    start=None,
    end=None
):

    df = pd.read_csv(
        data_path,
        parse_dates=["date"]
    )

    df = df[df["ticker"].isin(tickers)]

    if start is not None:
        df = df[df["date"] >= pd.Timestamp(start)]

    if end is not None:
        df = df[df["date"] <= pd.Timestamp(end)]

    prices = df.pivot(
        index="date",
        columns="ticker",
        values="adj_close"
    ).sort_index()

    missing = set(tickers) - set(prices.columns)

    if missing:
        raise ValueError(
            f"Missing tickers: {missing}"
        )

    prices = prices[tickers].dropna()

    if len(prices) < 3:
        raise ValueError(
            "Insufficient historical data"
        )

    if not np.isfinite(prices.to_numpy()).all():
        raise ValueError("Invalid price data")

    if (prices <= 0).any().any():
        raise ValueError("Prices must be positive")

    return prices


def calculate_returns(prices):

    return prices.pct_change(
        fill_method=None
    ).dropna()


def validate_weights(weights, tickers):

    if set(weights) != set(tickers):
        raise ValueError(
            "Weights and tickers do not match"
        )

    w = pd.Series(
        weights,
        dtype=float
    ).reindex(tickers)

    if not np.isfinite(w.to_numpy()).all():
        raise ValueError("Invalid weights")

    if (w < 0).any():
        raise ValueError(
            "Negative weights are not allowed"
        )

    if not np.isclose(w.sum(), 1.0):
        raise ValueError(
            "Weights must sum to 1.0"
        )

    return w


def analyze_portfolio(
    prices,
    weights,
    risk_free_rate=0.02,
    initial_cash=100000
):

    if initial_cash <= 0:
        raise ValueError(
            "Initial cash must be positive"
        )

    w = validate_weights(
        weights,
        prices.columns
    )

    returns = calculate_returns(prices)

    # Annualized asset returns and covariance
    expected_returns = (
        returns.mean() * TRADING_DAYS
    )

    covariance = (
        returns.cov() * TRADING_DAYS
    )

    correlation = returns.corr()

    asset_volatility = (
        returns.std() * np.sqrt(TRADING_DAYS)
    )

    # Portfolio return and risk
    portfolio_return = float(
        w @ expected_returns
    )

    portfolio_variance = float(
        w @ covariance @ w
    )

    portfolio_volatility = np.sqrt(
        max(portfolio_variance, 0)
    )

    if portfolio_volatility > 1e-12:

        sharpe_ratio = (
            portfolio_return - risk_free_rate
        ) / portfolio_volatility

        diversification_ratio = (
            w @ asset_volatility
        ) / portfolio_volatility

        marginal_risk = (
            covariance @ w
        ) / portfolio_volatility

        risk_contribution = (
            w * marginal_risk
        )

        risk_contribution_pct = (
            risk_contribution
            / portfolio_volatility
        )

    else:

        sharpe_ratio = np.nan
        diversification_ratio = np.nan

        risk_contribution = pd.Series(
            0.0,
            index=w.index
        )

        risk_contribution_pct = pd.Series(
            np.nan,
            index=w.index
        )

    return_contribution = (
        w * expected_returns
    )

    # Constant-weight portfolio
    daily_returns = returns @ w

    equity = (
        1 + daily_returns
    ).cumprod() * initial_cash

    # Include initial portfolio value
    equity = pd.concat([
        pd.Series(
            [initial_cash],
            index=[prices.index[0]]
        ),
        equity
    ])

    daily_returns = daily_returns.reindex(
        equity.index,
        fill_value=0.0
    )

    cumulative_return = (
        equity / initial_cash - 1
    )

    drawdown = (
        equity / equity.cummax() - 1
    )

    years = len(returns) / TRADING_DAYS

    cagr = (
        (equity.iloc[-1] / initial_cash)
        ** (1 / years)
        - 1
    )

    summary = {
        "initial_cash": initial_cash,
        "final_equity": float(equity.iloc[-1]),
        "expected_return": portfolio_return,
        "annualized_volatility": portfolio_volatility,
        "sharpe_ratio": sharpe_ratio,
        "diversification_ratio": diversification_ratio,
        "total_return": float(cumulative_return.iloc[-1]),
        "cagr": cagr,
        "max_drawdown": float(drawdown.min()),
        "risk_free_rate": risk_free_rate,
        "trading_days": len(returns)
    }

    contributions = pd.DataFrame({
        "weight": w,
        "expected_return": expected_returns,
        "volatility": asset_volatility,
        "return_contribution": return_contribution,
        "risk_contribution": risk_contribution,
        "risk_contribution_pct": risk_contribution_pct
    })

    contributions.index.name = "ticker"

    history = pd.DataFrame({
        "daily_return": daily_returns,
        "equity": equity,
        "cumulative_return": cumulative_return,
        "drawdown": drawdown
    })

    history.index.name = "date"

    return {
        "summary": summary,
        "contributions": contributions,
        "correlation": correlation,
        "covariance": covariance,
        "history": history
    }


def save_results(results, output_dir):

    output_dir = Path(output_dir)

    output_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    pd.DataFrame([
        results["summary"]
    ]).to_csv(
        output_dir / "portfolio_summary.csv",
        index=False
    )

    for key, filename in [
        ("contributions", "asset_contributions.csv"),
        ("correlation", "correlation_matrix.csv"),
        ("covariance", "covariance_matrix.csv"),
        ("history", "portfolio_history.csv")
    ]:

        results[key].to_csv(
            output_dir / filename
        )
