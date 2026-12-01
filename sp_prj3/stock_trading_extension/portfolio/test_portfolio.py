
import numpy as np
import pandas as pd

from portfolio_analysis import (
    analyze_portfolio,
    validate_weights
)


def main():

    dates = pd.date_range(
        "2025-01-01",
        periods=6,
        freq="B"
    )

    prices = pd.DataFrame({
        "A": [100, 102, 101, 104, 103, 106],
        "B": [100, 99, 101, 100, 102, 101]
    }, index=dates)

    weights = {
        "A": 0.6,
        "B": 0.4
    }

    result = analyze_portfolio(
        prices,
        weights
    )

    summary = result["summary"]
    contributions = result["contributions"]

    assert np.isclose(
        contributions["weight"].sum(),
        1.0
    )

    assert np.isclose(
        contributions["return_contribution"].sum(),
        summary["expected_return"]
    )

    assert np.isclose(
        contributions["risk_contribution"].sum(),
        summary["annualized_volatility"]
    )

    assert np.isclose(
        contributions["risk_contribution_pct"].sum(),
        1.0
    )

    assert np.allclose(
        np.diag(result["correlation"]),
        1.0
    )

    assert np.isclose(
        result["history"]["equity"].iloc[0],
        summary["initial_cash"]
    )

    try:

        validate_weights(
            {"A": 0.7, "B": 0.5},
            prices.columns
        )

    except ValueError:
        pass

    else:
        raise AssertionError(
            "Invalid weights accepted"
        )

    print("[PASS] All portfolio tests passed.")


if __name__ == "__main__":
    main()
