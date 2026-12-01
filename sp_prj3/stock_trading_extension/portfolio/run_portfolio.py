
import argparse
from pathlib import Path

import pandas as pd

from portfolio_analysis import (
    load_prices,
    analyze_portfolio,
    save_results
)


BASE_DIR = Path(__file__).resolve().parents[1]


def main(args):

    if len(args.tickers) != len(args.weights):
        raise ValueError(
            "Ticker and weight counts must match"
        )

    if len(set(args.tickers)) != len(args.tickers):
        raise ValueError("Duplicate tickers")

    weights = dict(
        zip(args.tickers, args.weights)
    )

    prices = load_prices(
        args.data,
        args.tickers,
        args.start,
        args.end
    )

    results = analyze_portfolio(
        prices,
        weights,
        args.risk_free_rate,
        args.initial_cash
    )

    save_results(
        results,
        args.output
    )

    print("\n--- PORTFOLIO SUMMARY ---")

    for key, value in results["summary"].items():
        print(f"{key:25s}: {value:,.4f}")

    print("\n--- ASSET CONTRIBUTIONS ---")

    print(
        results["contributions"].round(4)
    )

    print("\n--- CORRELATION MATRIX ---")

    print(
        results["correlation"].round(4)
    )

    print(f"\nSaved to: {args.output}")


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
            "AAPL",
            "NVDA",
            "SPY",
            "TLT"
        ]
    )

    parser.add_argument(
        "--weights",
        nargs="+",
        type=float,
        default=[
            0.25,
            0.25,
            0.30,
            0.20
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
        "--initial-cash",
        type=float,
        default=100000
    )

    parser.add_argument(
        "--risk-free-rate",
        type=float,
        default=0.02
    )

    parser.add_argument(
        "--output",
        default=(
            BASE_DIR
            / "data"
            / "portfolio"
            / "custom"
        )
    )

    main(parser.parse_args())
