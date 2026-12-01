
from pathlib import Path

import numpy as np
import pandas as pd


BASE_DIR = Path(__file__).resolve().parents[1]

DATA_DIR = BASE_DIR / "data"
SAMPLE_DIR = DATA_DIR / "sample"


def main():
    SAMPLE_DIR.mkdir(
        parents=True, exist_ok=True
    )

    symbols = pd.read_csv(
        DATA_DIR / "symbols.csv"
    )

    # Reproducible random data
    rng = np.random.default_rng(42)

    dates = pd.bdate_range(
        start="2025-01-02",
        periods=60
    )

    records = []

    for row in symbols.itertuples(index=False):

        price = 100.0 + row.stock_id * 10

        previous_close = None

        for date in dates:

            open_price = round(price, 2)

            change = rng.normal(0.0005, 0.015)

            close = round(
                open_price * (1 + change), 2
            )

            high = round(
                max(open_price, close)
                * (1 + rng.uniform(0, 0.01)),
                2
            )

            low = round(
                min(open_price, close)
                * (1 - rng.uniform(0, 0.01)),
                2
            )

            volume = int(
                rng.integers(100000, 1000000)
            )

            daily_return = (
                close / previous_close - 1
                if previous_close is not None
                else np.nan
            )

            records.append({
                "date": date.strftime("%Y-%m-%d"),
                "stock_id": row.stock_id,
                "ticker": row.ticker,
                "currency": "USD",
                "open": open_price,
                "high": high,
                "low": low,
                "close": close,
                "adj_close": close,
                "volume": volume,
                "price_cents": round(close * 100),
                "daily_return": daily_return
            })

            price = close
            previous_close = close

    df = pd.DataFrame(records)

    df = df.sort_values(
        ["date", "stock_id"]
    )

    output = SAMPLE_DIR / "market_data.csv"

    df.to_csv(output, index=False)

    print("[SUCCESS] Sample data generated")
    print(f"Rows: {len(df)}")
    print(f"Saved to: {output}")


if __name__ == "__main__":
    main()
