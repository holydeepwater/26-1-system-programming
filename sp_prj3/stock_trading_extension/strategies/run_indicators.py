
import argparse
from pathlib import Path

import pandas as pd

from indicators import calculate_indicators


BASE_DIR = Path(__file__).resolve().parents[1]


def main(args):

    df = pd.read_csv(
        args.data,
        parse_dates=["date"]
    )

    if args.tickers:

        df = df[
            df["ticker"].isin(args.tickers)
        ]

    if df.empty:
        raise ValueError("No market data")

    result = calculate_indicators(df)

    output_dir = Path(args.output)

    output_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    result.to_csv(
        output_dir / "market_indicators.csv",
        index=False
    )

    # Latest common market date
    latest_date = result["date"].max()

    latest = result[
        result["date"] == latest_date
    ].copy()

    latest = latest.sort_values(
        "return_60",
        ascending=False
    )

    latest.to_csv(
        output_dir / "latest_indicators.csv",
        index=False
    )

    display_columns = [
        "ticker",
        "close",
        "return_20",
        "return_60",
        "rsi_14",
        "volatility_20",
        "volume_ratio_20",
        "drawdown"
    ]

    display = latest[
        display_columns
    ].copy()

    percentage_columns = [
        "return_20",
        "return_60",
        "volatility_20",
        "drawdown"
    ]

    for column in percentage_columns:

        display[column] *= 100

    print("\n--- INDICATOR SUMMARY ---")

    print(f"Rows: {len(result):,}")

    print(
        f"Assets: "
        f"{result['ticker'].nunique()}"
    )

    print(f"Date: {latest_date.date()}")

    print(
        display.round(2).to_string(
            index=False
        )
    )

    print(f"\nSaved to: {output_dir}")


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--data",
        default=BASE_DIR /
        "data/processed/market_data.csv"
    )

    parser.add_argument(
        "--tickers",
        nargs="+"
    )

    parser.add_argument(
        "--output",
        default=BASE_DIR /
        "data/strategies"
    )

    main(parser.parse_args())
