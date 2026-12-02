
import numpy as np
import pandas as pd

from indicators import (
    sma,
    rsi,
    roc,
    atr,
    volume_ratio,
    rolling_high,
    calculate_indicators
)


def main():

    price = pd.Series(
        np.arange(1, 301, dtype=float)
    )

    assert np.isclose(
        sma(price, 5).iloc[4], 3
    )

    assert np.isclose(
        roc(price, 1).iloc[1], 1
    )

    print("[PASS] SMA and Return")

    increasing = rsi(price, 14)

    decreasing = rsi(
        price.iloc[::-1].reset_index(drop=True),
        14
    )

    flat = rsi(
        pd.Series([100.0] * 300),
        14
    )

    assert np.isclose(
        increasing.iloc[-1], 100
    )

    assert np.isclose(
        decreasing.iloc[-1], 0
    )

    assert np.isclose(
        flat.iloc[-1], 50
    )

    print("[PASS] RSI")

    high = rolling_high(price, 20)

    assert np.isclose(
        high.iloc[-1],
        price.iloc[-2]
    )

    print("[PASS] Breakout reference")

    volume = pd.Series(
        [100.0] * 30 + [200.0]
    )

    assert np.isclose(
        volume_ratio(volume, 20).iloc[-1],
        2.0
    )

    print("[PASS] Volume ratio")

    constant = pd.Series(
        [100.0] * 30
    )

    assert np.isclose(
        atr(
            constant + 1,
            constant - 1,
            constant
        ).iloc[-1],
        2.0
    )

    print("[PASS] ATR")

    rng = np.random.default_rng(42)

    prices = 100 * np.cumprod(
        1 + rng.normal(
            0.0005, 0.01, 300
        )
    )

    df = pd.DataFrame({
        "date": pd.date_range(
            "2024-01-01",
            periods=300,
            freq="B"
        ),
        "ticker": "TEST",
        "close": prices,
        "adj_close": prices,
        "high": prices * 1.01,
        "low": prices * 0.99,
        "volume": 100000
    })

    original = calculate_indicators(df)

    changed = df.copy()

    changed.loc[
        250:,
        ["close", "adj_close", "high", "low"]
    ] *= 2

    altered = calculate_indicators(changed)

    pd.testing.assert_frame_equal(
        original.iloc[:250],
        altered.iloc[:250]
    )

    print("[PASS] No future-data dependency")

    second = df.copy()

    second["ticker"] = "TEST2"

    second[
        ["close", "adj_close", "high", "low"]
    ] *= 10

    combined = calculate_indicators(
        pd.concat(
            [df, second],
            ignore_index=True
        )
    )

    first_asset = combined[
        combined["ticker"] == "TEST"
    ].reset_index(drop=True)

    pd.testing.assert_frame_equal(
        original, first_asset
    )

    print("[PASS] Asset isolation")

    print("\n[PASS] All indicator tests passed.")


if __name__ == "__main__":
    main()
