
import argparse
from pathlib import Path

import pandas as pd

from engine import load_prices, run_backtest


BASE_DIR = Path(__file__).resolve().parents[1]

DEFAULT_DATA = (
    BASE_DIR / "data"
    / "processed" / "market_data.csv"
)

OUTPUT_DIR = BASE_DIR / "data" / "backtest"


def main(path, initial_cash, cost, lookback):

    prices = load_prices(path)

    if len(prices) <= lookback+1:
        raise ValueError(
            "Not enough data for momentum strategy"
        )

    # Same starting date for all strategies
    start = prices.index[lookback+1]

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    strategies = [
        "buy_hold",
        "equal_weight",
        "momentum",
        "60_40",
        "benchmark"
    ]

    results = []
    summaries = []

    for strategy in strategies:

        print(f"[BACKTEST] {strategy}")

        result = run_backtest(
            prices,
            strategy=strategy,
            initial_cash=initial_cash,
            transaction_cost=cost,
            lookback=lookback,
            start=start
        )

        results.append(result)

        final_equity = result.iloc[-1]["equity"]

        total_return = (
            final_equity / initial_cash - 1
        )

        summaries.append({
            "strategy": strategy,
            "initial_cash": initial_cash,
            "final_equity": final_equity,
            "total_return": total_return,
            "total_cost": result[
                "transaction_cost"
            ].sum()
        })

        print(
            f"Final equity: ${final_equity:,.2f}"
        )

        print(
            f"Total return: {total_return:.2%}"
        )

    combined = pd.concat(
        results,
        ignore_index=True
    )

    combined.to_csv(
        OUTPUT_DIR / "portfolio_history.csv",
        index=False
    )

    summary = pd.DataFrame(summaries)

    summary.to_csv(
        OUTPUT_DIR / "strategy_summary.csv",
        index=False
    )

    print("\n--- Strategy Summary ---")

    print(summary.to_string(index=False))

    print(f"\nSaved to: {OUTPUT_DIR}")


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--data",
        default=str(DEFAULT_DATA)
    )

    parser.add_argument(
        "--capital",
        type=float,
        default=100000
    )

    parser.add_argument(
        "--cost",
        type=float,
        default=0.001
    )

    parser.add_argument(
        "--lookback",
        type=int,
        default=60
    )

    args = parser.parse_args()

    main(
        args.data,
        args.capital,
        args.cost,
        args.lookback
    )
