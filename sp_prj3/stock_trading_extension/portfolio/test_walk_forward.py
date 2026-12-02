
import numpy as np
import pandas as pd

from walk_forward import (
    rebalance,
    run_validation
)


def main():

    rng = np.random.default_rng(42)

    prices = pd.DataFrame(
        100 * np.cumprod(
            1 + rng.normal(
                0.0005,
                0.01,
                size=(200, 3)
            ),
            axis=0
        ),
        index=pd.date_range(
            "2024-01-01",
            periods=200,
            freq="B"
        ),
        columns=["A", "B", "C"]
    )

    # Transaction accounting
    shares, cash, cost, turnover = rebalance(
        shares=np.zeros(3),
        cash=100000,
        prices=np.array([100, 100, 100]),
        weights=np.array([0.3, 0.3, 0.4]),
        fee_rate=0.001
    )

    final_equity = (
        shares @ np.array([100, 100, 100])
        + cash
    )

    assert np.isclose(
        final_equity + cost,
        100000
    )

    assert cash >= -1e-6
    assert cost > 0

    print("[PASS] Transaction accounting")

    settings = {
        "method": "minimum_variance",
        "lookback": 60,
        "rebalance_days": 21,
        "max_weight": 0.6
    }

    result = run_validation(
        prices,
        **settings
    )

    weights = result["weights"]
    history = result["history"]

    assert (
        weights["training_end"]
        < weights["date"]
    ).all()

    assert (
        weights["signal_date"]
        < weights["date"]
    ).all()

    print("[PASS] Training precedes execution")

    assert np.allclose(
        weights.groupby("date")[
            "target_weight"
        ].sum(),
        1.0
    )

    assert (
        weights["target_weight"].max()
        <= 0.600001
    )

    print("[PASS] Portfolio constraints")

    # Change future prices and verify that
    # previously generated weights remain unchanged.

    altered = prices.copy()

    altered.iloc[100:] *= 1.5

    changed = run_validation(
        altered,
        **settings
    )

    cutoff = prices.index[100]

    left = weights[
        weights["date"] <= cutoff
    ].reset_index(drop=True)

    right = changed["weights"][
        changed["weights"]["date"] <= cutoff
    ].reset_index(drop=True)

    pd.testing.assert_frame_equal(
        left, right
    )

    print("[PASS] No future-data dependency")

    assert (
        history["cash"] >= -1e-6
    ).all()

    assert (
        history["transaction_cost"] >= 0
    ).all()

    print("[PASS] Cash and transaction costs")

    oos = run_validation(
        prices,
        mode="out_of_sample",
        **settings
    )

    assert (
        oos["summary"]["rebalance_count"]
        == 1
    )

    print("[PASS] Out-of-sample execution")

    print("\n[PASS] All validation tests passed.")


if __name__ == "__main__":
    main()
