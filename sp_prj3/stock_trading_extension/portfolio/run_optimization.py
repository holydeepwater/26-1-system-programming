
import argparse
from pathlib import Path

import pandas as pd

from portfolio_analysis import (
    load_prices,
    analyze_portfolio
)

from optimizer import optimize_portfolio

from efficient_frontier import (
    calculate_efficient_frontier,
    generate_random_portfolios
)


BASE_DIR = Path(__file__).resolve().parents[1]


METHODS = [
    "equal_weight",
    "minimum_variance",
    "maximum_sharpe",
    "risk_parity"
]


def main(args):

    prices = load_prices(
        args.data,
        args.tickers,
        args.start,
        args.end
    )

    output_dir = Path(args.output)

    output_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    summaries = []
    all_weights = []
    all_contributions = []
    all_history = []

    for method in METHODS:

        print(f"\n[OPTIMIZING] {method}")

        weights = optimize_portfolio(
            prices,
            method=method,
            risk_free_rate=args.risk_free_rate,
            max_weight=args.max_weight
        )

        result = analyze_portfolio(
            prices,
            weights,
            risk_free_rate=args.risk_free_rate,
            initial_cash=args.initial_cash
        )

        summaries.append({
            "method": method,
            **result["summary"]
        })

        for ticker, weight in weights.items():

            all_weights.append({
                "method": method,
                "ticker": ticker,
                "weight": weight
            })

        contribution = (
            result["contributions"]
            .reset_index()
        )

        contribution["method"] = method

        all_contributions.append(
            contribution
        )

        history = (
            result["history"]
            .reset_index()
        )

        history["method"] = method

        all_history.append(history)

        print(
            pd.Series(weights)
            .mul(100)
            .round(2)
            .to_string()
        )

        print(
            "Expected return:",
            f"{result['summary']['expected_return']:.2%}"
        )

        print(
            "Volatility:",
            f"{result['summary']['annualized_volatility']:.2%}"
        )

        print(
            "Sharpe ratio:",
            f"{result['summary']['sharpe_ratio']:.4f}"
        )

    summary_df = pd.DataFrame(summaries)
    weights_df = pd.DataFrame(all_weights)

    summary_df.to_csv(
        output_dir / "optimization_summary.csv",
        index=False
    )

    weights_df.to_csv(
        output_dir / "optimal_weights.csv",
        index=False
    )

    pd.concat(
        all_contributions,
        ignore_index=True
    ).to_csv(
        output_dir / "risk_contributions.csv",
        index=False
    )

    pd.concat(
        all_history,
        ignore_index=True
    ).to_csv(
        output_dir / "portfolio_history.csv",
        index=False
    )

    print("\n[CALCULATING EFFICIENT FRONTIER]")

    frontier = calculate_efficient_frontier(
        prices,
        risk_free_rate=args.risk_free_rate,
        max_weight=args.max_weight,
        points=args.frontier_points
    )

    frontier.to_csv(
        output_dir / "efficient_frontier.csv",
        index=False
    )

    print("\n[GENERATING RANDOM PORTFOLIOS]")

    random_portfolios = generate_random_portfolios(
        prices,
        risk_free_rate=args.risk_free_rate,
        max_weight=args.max_weight,
        samples=args.samples
    )

    random_portfolios.to_csv(
        output_dir / "random_portfolios.csv",
        index=False
    )

    print("\n--- OPTIMIZATION SUMMARY ---")

    columns = [
        "method",
        "expected_return",
        "annualized_volatility",
        "sharpe_ratio",
        "diversification_ratio",
        "max_drawdown"
    ]

    print(
        summary_df[columns]
        .round(4)
        .to_string(index=False)
    )

    print("\n--- OPTIMAL WEIGHTS (%) ---")

    print(
        weights_df.pivot(
            index="ticker",
            columns="method",
            values="weight"
        ).mul(100).round(2)
    )

    print(f"\nSaved to: {output_dir}")


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--data",
        default=(
            BASE_DIR
            / "data"
            / "processed"
            / "market_data.csv"
        )
    )

    parser.add_argument(
        "--tickers",
        nargs="+",
        default=[
            "AAPL", "MSFT", "NVDA",
            "AMZN", "GOOGL", "JPM",
            "XOM", "JNJ", "SPY", "TLT"
        ]
    )

    parser.add_argument(
        "--start",
        default=None
    )

    parser.add_argument(
        "--end",
        default=None
    )

    parser.add_argument(
        "--risk-free-rate",
        type=float,
        default=0.02
    )

    parser.add_argument(
        "--max-weight",
        type=float,
        default=1.0
    )

    parser.add_argument(
        "--initial-cash",
        type=float,
        default=100000
    )

    parser.add_argument(
        "--frontier-points",
        type=int,
        default=50
    )

    parser.add_argument(
        "--samples",
        type=int,
        default=3000
    )

    parser.add_argument(
        "--output",
        default=(
            BASE_DIR
            / "data"
            / "portfolio"
            / "optimization"
        )
    )

    args = parser.parse_args()

    if len(set(args.tickers)) != len(args.tickers):
        parser.error("Duplicate tickers")

    if args.samples <= 0:
        parser.error("Samples must be positive")

    main(args)
