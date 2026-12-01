
import argparse
from pathlib import Path

import pandas as pd

from metrics import (
    calculate_metrics,
    calculate_drawdown
)


BASE_DIR = Path(__file__).resolve().parents[1]

BACKTEST_DIR = BASE_DIR / "data" / "backtest"

OUTPUT_DIR = BASE_DIR / "data" / "analytics"


def main(risk_free_rate):

    history = pd.read_csv(
        BACKTEST_DIR / "portfolio_history.csv"
    )

    summary = pd.read_csv(
        BACKTEST_DIR / "strategy_summary.csv"
    )

    history["date"] = pd.to_datetime(
        history["date"]
    )

    if history.duplicated(
        ["strategy", "date"]
    ).any():
        raise ValueError("Duplicate strategy dates")

    benchmark = history[
        history["strategy"] == "benchmark"
    ].set_index("date")["daily_return"]

    if benchmark.empty:
        raise ValueError("Benchmark data not found")

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    results = []
    drawdowns = []

    for strategy, group in history.groupby(
        "strategy"
    ):

        print(f"[ANALYSIS] {strategy}")

        group = group.sort_values("date").copy()

        initial_cash = float(
            summary.loc[
                summary["strategy"] == strategy,
                "initial_cash"
            ].iloc[0]
        )

        metrics = calculate_metrics(
            group,
            initial_cash=initial_cash,
            benchmark_returns=benchmark,
            risk_free_rate=risk_free_rate
        )

        metrics["strategy"] = strategy

        results.append(metrics)

        group["drawdown"] = calculate_drawdown(
            group["equity"],
            initial_cash
        )

        drawdowns.append(
            group[
                [
                    "date",
                    "strategy",
                    "equity",
                    "drawdown"
                ]
            ]
        )

    metrics_df = pd.DataFrame(results)

    metrics_df = metrics_df[
        ["strategy"] + [
            col for col in metrics_df.columns
            if col != "strategy"
        ]
    ]

    metrics_df.to_csv(
        OUTPUT_DIR / "performance_metrics.csv",
        index=False
    )

    pd.concat(
        drawdowns,
        ignore_index=True
    ).to_csv(
        OUTPUT_DIR / "drawdown_history.csv",
        index=False
    )

    display = metrics_df[
        [
            "strategy",
            "cagr",
            "annualized_volatility",
            "sharpe_ratio",
            "max_drawdown",
            "alpha",
            "beta",
            "information_ratio"
        ]
    ].copy()

    percentage_columns = [
        "cagr",
        "annualized_volatility",
        "max_drawdown",
        "alpha"
    ]

    for col in percentage_columns:

        display[col] = display[col].map(
            lambda x: f"{x:.2%}"
        )

    print("\n--- Performance Analysis ---")

    print(
        display.to_string(
            index=False,
            float_format=lambda x: f"{x:.4f}"
        )
    )

    print(f"\nRisk-free rate: {risk_free_rate:.2%}")

    print(f"Saved to: {OUTPUT_DIR}")


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--risk-free",
        type=float,
        default=0.02
    )

    args = parser.parse_args()

    main(args.risk_free)
