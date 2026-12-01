
import argparse
from pathlib import Path

import numpy as np
import pandas as pd
import yfinance as yf


# Project paths
BASE_DIR = Path(__file__).resolve().parents[1]

DATA_DIR = BASE_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"

SYMBOL_FILE = DATA_DIR / "symbols.csv"


def download_stock(ticker, start, end):
    """Download daily OHLCV data."""

    df = yf.download(
        ticker,
        start=start,
        end=end,
        interval="1d",
        auto_adjust=False,
        multi_level_index=False,
        progress=False,
        threads=False
    )

    if df is None or df.empty:
        raise ValueError(f"No data received: {ticker}")

    df = df.reset_index()

    return df


def clean_data(df, stock_id, ticker):
    """Clean and validate market data."""

    df = df.copy()

    df.columns = (
        df.columns.str.lower()
        .str.replace(" ", "_")
    )

    required_columns = [
        "date",
        "open",
        "high",
        "low",
        "close",
        "adj_close",
        "volume"
    ]

    missing = [
        col for col in required_columns
        if col not in df.columns
    ]

    if missing:
        raise ValueError(
            f"Missing columns: {missing}"
        )

    df = df[required_columns].copy()

    df["date"] = pd.to_datetime(
        df["date"], errors="coerce"
    )

    # Convert prices and volume into numbers
    numeric_columns = [
        "open", "high", "low",
        "close", "adj_close", "volume"
    ]

    for col in numeric_columns:
        df[col] = pd.to_numeric(
            df[col], errors="coerce"
        )

    df = df.replace([np.inf, -np.inf], np.nan)

    # Remove missing and duplicate rows
    df = df.dropna(subset=required_columns)

    df = df.drop_duplicates(
        subset=["date"]
    )

    # Validate prices
    price_columns = [
        "open", "high", "low",
        "close", "adj_close"
    ]

    df = df[
        (df[price_columns] > 0).all(axis=1)
    ]

    # Validate OHLC relationships
    df = df[
        (df["high"] >= df[["open", "close", "low"]].max(axis=1))
        & (df["low"] <= df[["open", "close", "high"]].min(axis=1))
        & (df["volume"] >= 0)
    ]

    df = df.sort_values("date")

    if df.empty:
        raise ValueError(
            f"No valid data after cleaning: {ticker}"
        )

    df["stock_id"] = int(stock_id)
    df["ticker"] = ticker
    df["currency"] = "USD"

    # Convert USD prices to integer cents
    df["price_cents"] = (
        df["close"] * 100
    ).round().astype("int64")

    if not df["price_cents"].between(
        1, 2147483647
    ).all():
        raise ValueError("Price exceeds C integer range")

    # Daily returns based on adjusted close
    df["daily_return"] = (
        df["adj_close"].pct_change(fill_method=None)
    )

    df["date"] = df["date"].dt.strftime(
        "%Y-%m-%d"
    )

    return df[
        [
            "date",
            "stock_id",
            "ticker",
            "currency",
            "open",
            "high",
            "low",
            "close",
            "adj_close",
            "volume",
            "price_cents",
            "daily_return"
        ]
    ]


def main(start, end):
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    PROCESSED_DIR.mkdir(
        parents=True, exist_ok=True
    )

    symbols = pd.read_csv(SYMBOL_FILE)

    all_data = []
    failed = []

    for row in symbols.itertuples(index=False):

        ticker = row.ticker
        stock_id = row.stock_id

        print(f"[DOWNLOAD] {ticker}")

        try:
            raw = download_stock(
                ticker, start, end
            )

            raw.to_csv(
                RAW_DIR / f"{ticker}.csv",
                index=False
            )

            cleaned = clean_data(
                raw, stock_id, ticker
            )

            all_data.append(cleaned)

            print(
                f"[SUCCESS] {ticker}: "
                f"{len(raw)} raw rows, "
                f"{len(cleaned)} valid rows"
            )

        except Exception as e:
            failed.append(ticker)
            print(f"[ERROR] {ticker}: {e}")

    if failed:
        raise RuntimeError(
            f"Download incomplete: {failed}. "
            "Combined dataset was not updated."
        )

    if not all_data:
        raise RuntimeError("No market data downloaded")

    market_data = pd.concat(
        all_data, ignore_index=True
    )

    market_data = market_data.sort_values(
        ["date", "stock_id"]
    )

    if market_data.duplicated(
        ["date", "stock_id"]
    ).any():
        raise ValueError("Duplicate market data found")

    output = PROCESSED_DIR / "market_data.csv"

    market_data.to_csv(output, index=False)

    print("\n--- Data Summary ---")
    print(f"Rows: {len(market_data):,}")

    print(
        f"Tickers: "
        f"{market_data['ticker'].nunique()}"
    )

    print(
        f"Start: {market_data['date'].min()}"
    )

    print(
        f"End: {market_data['date'].max()}"
    )

    print(f"Saved to: {output}")

    print("\nRows per ticker:")

    print(
        market_data.groupby("ticker").size()
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--start",
        default="2020-01-01"
    )

    parser.add_argument(
        "--end",
        default="2026-01-01"
    )

    args = parser.parse_args()

    main(args.start, args.end)
