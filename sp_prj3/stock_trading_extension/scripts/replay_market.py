
import argparse
import time
from pathlib import Path

import pandas as pd

from trading_client import TradingClient


BASE_DIR = Path(__file__).resolve().parents[1]

DEFAULT_DATA = (
    BASE_DIR / "data"
    / "processed" / "market_data.csv"
)

REPLAY_DIR = BASE_DIR / "data" / "replay"


def load_market_data(path, start, end):

    df = pd.read_csv(path)

    required = {
        "date",
        "stock_id",
        "ticker",
        "price_cents"
    }

    if not required.issubset(df.columns):
        raise ValueError(
            "Required columns are missing"
        )

    df["date"] = pd.to_datetime(
        df["date"], errors="raise"
    )

    if start:
        df = df[
            df["date"] >= pd.Timestamp(start)
        ]

    if end:
        df = df[
            df["date"] <= pd.Timestamp(end)
        ]

    if df.empty:
        raise ValueError("No replay data")

    if df.duplicated(
        ["date", "stock_id"]
    ).any():
        raise ValueError("Duplicate stock data")

    for col in ["stock_id", "price_cents"]:

        values = pd.to_numeric(
            df[col], errors="raise"
        )

        if (
            values.isna().any()
            or not values.between(
                1, 2147483647
            ).all()
            or (values % 1 != 0).any()
        ):
            raise ValueError(
                f"Invalid values: {col}"
            )

        df[col] = values.astype("int64")

    return df.sort_values(
        ["date", "stock_id"]
    )


def replay_market(
    path,
    start,
    end,
    delay,
    host,
    port
):

    df = load_market_data(
        path, start, end
    )

    REPLAY_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    output = (
        REPLAY_DIR / "replay_history.csv"
    )

    records = []

    total_days = df["date"].nunique()

    expected_ids = set(df["stock_id"])

    # Reject incomplete daily price snapshots
    for date, group in df.groupby("date"):

        if set(group["stock_id"]) != expected_ids:
            raise ValueError(
                f"Incomplete data: {date.date()}"
            )

    print(f"Replay days: {total_days}")

    with TradingClient(host, port) as client:

        # Stop random price simulation
        response = client.command("market stop")

        if response != "[market] stopped":
            raise RuntimeError(response)

        print(response)

        for index, (date, group) in enumerate(
            df.groupby("date"),
            start=1
        ):

            date_str = date.strftime(
                "%Y-%m-%d"
            )

            print(
                f"\n[{index}/{total_days}] "
                f"{date_str}"
            )

            for row in group.itertuples(
                index=False
            ):

                stock_id = int(row.stock_id)
                price = int(row.price_cents)

                response = client.command(
                    f"setprice {stock_id} {price}"
                )

                if not response.startswith(
                    "[setprice] success"
                ):
                    raise RuntimeError(
                        f"{row.ticker}: {response}"
                    )

                records.append({
                    "date": date_str,
                    "stock_id": stock_id,
                    "ticker": row.ticker,
                    "price_cents": price
                })

                print(
                    f"{row.ticker}: "
                    f"${price / 100:.2f}"
                )

            if delay > 0:
                time.sleep(delay)

    result = pd.DataFrame(records)

    result.to_csv(output, index=False)

    print("\n--- Replay Completed ---")

    print(f"Trading days: {total_days}")
    print(f"Price updates: {len(result)}")
    print(f"Saved to: {output}")


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--data",
        default=str(DEFAULT_DATA)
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
        "--delay",
        type=float,
        default=1.0
    )

    parser.add_argument(
        "--host",
        default="127.0.0.1"
    )

    parser.add_argument(
        "--port",
        type=int,
        default=8080
    )

    args = parser.parse_args()

    if args.delay < 0:
        parser.error("--delay must be non-negative")

    replay_market(
        args.data,
        args.start,
        args.end,
        args.delay,
        args.host,
        args.port
    )
