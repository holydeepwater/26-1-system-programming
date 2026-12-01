
import numpy as np
import pandas as pd

from optimizer import optimize_portfolio

from portfolio_analysis import (
    analyze_portfolio
)

from efficient_frontier import (
    calculate_efficient_frontier,
    generate_random_portfolios
)


def main():

    rng = np.random.default_rng(42)

    dates = pd.date_range(
        "2020-01-01",
        periods=500,
        freq="B"
    )

    returns = rng.normal(
        loc=[0.0005, 0.0008, 0.0002],
        scale=[0.01, 0.02, 0.005],
        size=(500, 3)
    )

    prices = pd.DataFrame(
        100 * np.cumprod(
            1 + returns, axis=0
        ),
        index=dates,
        columns=["A", "B", "C"]
    )

    results = {}

    for method in [
        "equal_weight",
        "minimum_variance",
        "maximum_sharpe",
        "risk_parity"
    ]:

        weights = optimize_portfolio(
            prices,
            method=method
        )

        w = np.array(
            list(weights.values())
        )

        assert np.isclose(w.sum(), 1.0)
        assert np.min(w) >= -1e-8
        assert np.max(w) <= 1 + 1e-8

        results[method] = analyze_portfolio(
            prices, weights
        )

        print(f"[PASS] {method}")

    equal = results["equal_weight"]["summary"]
    minvar = results["minimum_variance"]["summary"]
    maxsharpe = results["maximum_sharpe"]["summary"]

    assert (
        minvar["annualized_volatility"]
        <= equal["annualized_volatility"] + 1e-6
    )

    assert (
        maxsharpe["sharpe_ratio"]
        >= equal["sharpe_ratio"] - 1e-6
    )

    rc = results["risk_parity"][
        "contributions"
    ]["risk_contribution_pct"]

    assert np.allclose(
        rc.to_numpy(),
        np.full(3, 1 / 3),
        atol=0.001
    )

    print("[PASS] Optimization objectives")

    for method in results:

        capped = optimize_portfolio(
            prices,
            method=method,
            max_weight=0.5
        )

        assert max(capped.values()) <= 0.500001

        assert np.isclose(
            sum(capped.values()), 1.0
        )

    print("[PASS] Maximum weight constraint")

    frontier = calculate_efficient_frontier(
        prices,
        max_weight=0.5,
        points=10
    )

    assert len(frontier) == 10

    assert np.allclose(
        frontier["target_return"],
        frontier["expected_return"],
        atol=1e-6
    )

    assert np.all(
        np.diff(frontier["volatility"])
        >= -1e-6
    )

    print("[PASS] Efficient frontier")

    random_df = generate_random_portfolios(
        prices,
        max_weight=0.5,
        samples=100
    )

    w = random_df[
        ["weight_A", "weight_B", "weight_C"]
    ].to_numpy()

    assert len(w) == 100
    assert np.allclose(w.sum(axis=1), 1.0)
    assert w.min() >= -1e-8
    assert w.max() <= 0.500001

    print("[PASS] Random portfolios")

    try:

        optimize_portfolio(
            prices,
            max_weight=0.2
        )

    except ValueError:

        print("[PASS] Infeasible constraints")

    else:

        raise AssertionError(
            "Infeasible constraint accepted"
        )

    print("\n[PASS] All optimizer tests passed.")


if __name__ == "__main__":
    main()
