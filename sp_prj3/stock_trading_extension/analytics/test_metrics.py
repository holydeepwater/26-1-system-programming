
import numpy as np
import pandas as pd

from metrics import (
    calculate_metrics,
    calculate_drawdown
)


def main():

    # Test maximum drawdown
    equity = pd.Series(
        [100, 120, 150, 105, 130]
    )

    drawdown = calculate_drawdown(
        equity, 100
    )

    assert np.isclose(
        drawdown.min(), -0.30
    )

    print("[PASS] Maximum drawdown")


    # Create test portfolio history
    df = pd.DataFrame({
        "date": pd.date_range(
            "2025-01-01", periods=5
        ),
        "equity": [
            100, 120, 150, 105, 130
        ],
        "turnover": [0, 0, 0, 0, 0],
        "transaction_cost": [0, 0, 0, 0, 0]
    })

    df["daily_return"] = (
        df["equity"].pct_change()
        .fillna(0)
    )

    benchmark = df.set_index(
        "date"
    )["daily_return"]

    result = calculate_metrics(
        df,
        initial_cash=100,
        benchmark_returns=benchmark,
        risk_free_rate=0.02
    )

    assert np.isclose(
        result["total_return"], 0.30
    )

    print("[PASS] Total return")


    assert np.isclose(
        result["max_drawdown"], -0.30
    )

    print("[PASS] Drawdown metric")


    assert np.isclose(
        result["beta"], 1.0
    )

    print("[PASS] Benchmark beta")


    assert np.isclose(
        result["alpha"], 0.0
    )

    print("[PASS] Benchmark alpha")


    assert np.isclose(
        result["tracking_error"], 0.0
    )

    print("[PASS] Tracking error")


    assert np.isnan(
        result["information_ratio"]
    )

    print("[PASS] Zero tracking error handling")


    assert np.isclose(
        result["excess_return"], 0.0
    )

    print("[PASS] Excess return")


    assert np.isclose(
        result["win_rate"], 0.6
    )

    print("[PASS] Win rate")


    print("\nAll metric tests passed.")


if __name__ == "__main__":
    main()
