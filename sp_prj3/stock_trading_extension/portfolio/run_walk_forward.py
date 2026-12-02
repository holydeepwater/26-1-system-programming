
import argparse
from pathlib import Path

import pandas as pd

from portfolio_analysis import load_prices

from walk_forward import (
    METHODS,
    run_validation,
    run_benchmark
)


BASE_DIR = Path(__file__).resolve().parents[1]


DEFAULT_TICKERS = [
    "AAPL", "MSFT", "NVDA",
    "AMZN", "GOOGL", "JPM",
    "XOM", "JNJ", "SPY", "TLT"
]


def compare_models(
    prices,
    tickers,
    mode="walk_forward",
    lookback=252,
    rebalance_days=21,
    initial_cash=100000,
    risk_free_rate=0.02,
    max_weight=0.3,
    fee_rate=0.001,
    test_start=None,
    methods=None
):

    methods = METHODS if methods is None else methods

    summaries = []
    histories = []
    weights = []

    for method in methods:

        print(f"[RUNNING] {method}")

        result = run_validation(
            prices[tickers],
            method=method,
            mode=mode,
            lookback=lookback,
            rebalance_days=rebalance_days,
            initial_cash=initial_cash,
            risk_free_rate=risk_free_rate,
            max_weight=max_weight,
            fee_rate=fee_rate,
            test_start=test_start
        )

        summaries.append({
            "method": method,
            **result["summary"]
        })

        history = result["history"].copy()
        history["method"] = method

        histories.append(history)

        w = result["weights"].copy()
        w["method"] = method

        weights.append(w)

    first_execution = (
        histories[0]["date"].iloc[1]
    )

    benchmark = run_benchmark(
        prices["SPY"],
        start_date=first_execution,
        initial_cash=initial_cash,
        risk_free_rate=risk_free_rate,
        fee_rate=fee_rate
    )

    summaries.append({
        "method": "SPY_benchmark",
        **benchmark["summary"]
    })

    benchmark_history = benchmark["history"]
    benchmark_history["method"] = "SPY_benchmark"

    histories.append(benchmark_history)

    return {
        "summary": pd.DataFrame(summaries),
        "history": pd.concat(
            histories, ignore_index=True
        ),
        "weights": pd.concat(
            weights, ignore_index=True
        )
    }


def main(args):

    tickers = args.tickers

    required = list(
        dict.fromkeys(tickers + ["SPY"])
    )

    prices = load_prices(
        args.data,
        required,
        args.start,
        args.end
    )

    result = compare_models(
        prices,
        tickers,
        mode=args.mode,
        lookback=args.lookback,
        rebalance_days=args.rebalance_days,
        initial_cash=args.initial_cash,
        risk_free_rate=args.risk_free_rate,
        max_weight=args.max_weight,
        fee_rate=args.fee_rate,
        test_start=args.test_start
    )

    output = Path(args.output)

    output.mkdir(
        parents=True,
        exist_ok=True
    )

    for key, filename in [
        ("summary", "validation_summary.csv"),
        ("history", "validation_history.csv"),
        ("weights", "weight_history.csv")
    ]:

        result[key].to_csv(
            output / filename,
            index=False
        )

    print("\n--- VALIDATION SUMMARY ---")

    print(
        result["summary"]
        .round(4)
        .to_string(index=False)
    )

    print(f"\nSaved to: {output}")


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--data",
        default=BASE_DIR /
        "data/processed/market_data.csv"
    )

    parser.add_argument(
        "--tickers",
        nargs="+",
        default=DEFAULT_TICKERS
    )

    parser.add_argument(
        "--mode",
        choices=[
            "out_of_sample",
            "walk_forward"
        ],
        default="walk_forward"
    )

    parser.add_argument("--start")
    parser.add_argument("--end")
    parser.add_argument("--test-start")

    parser.add_argument(
        "--lookback",
        type=int,
        default=252
    )

    parser.add_argument(
        "--rebalance-days",
        type=int,
        default=21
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
        "--max-weight",
        type=float,
        default=0.3
    )

    parser.add_argument(
        "--fee-rate",
        type=float,
        default=0.001
    )

    parser.add_argument(
        "--output",
        default=BASE_DIR /
        "data/portfolio/validation"
    )

    args = parser.parse_args()

    if len(set(args.tickers)) != len(args.tickers):
        parser.error("Duplicate tickers")

    if len(args.tickers) * args.max_weight < 1 - 1e-10:
        parser.error("Infeasible weight constraint")

    main(args)
