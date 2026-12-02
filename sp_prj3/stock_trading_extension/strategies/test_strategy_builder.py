
import pandas as pd

from copy import deepcopy

from strategy_builder import (
    create_strategy,
    validate_strategy,
    select_candidates,
    evaluate_exit_conditions,
    evaluate_price_exit,
    allocation_budget,
    strategy_to_json,
    strategy_from_json
)


def main():

    config = create_strategy(
        ["A", "B", "C"]
    )

    config["name"] = "Momentum Test"

    config["max_positions"] = 2

    config["entry_conditions"] = [
        {
            "field": "return_60",
            "operator": ">=",
            "value": 5
        },
        {
            "field": "rsi_14",
            "operator": "<=",
            "value": 70
        }
    ]

    config["exit_conditions"] = [
        {
            "field": "rsi_14",
            "operator": ">=",
            "value": 80
        }
    ]

    config["stop_loss"] = 0.1
    config["take_profit"] = 0.2

    assert validate_strategy(config)

    print("[PASS] Strategy validation")

    df = pd.DataFrame({
        "date": pd.to_datetime([
            "2025-01-02",
            "2025-01-02",
            "2025-01-02"
        ]),
        "ticker": ["A", "B", "C"],
        "return_60": [0.15, 0.08, 0.25],
        "rsi_14": [60, 50, 85]
    })

    selected = select_candidates(
        df, config, "2025-01-02"
    )

    assert selected["ticker"].tolist() == [
        "A", "B"
    ]

    print("[PASS] Entry conditions")

    exits = evaluate_exit_conditions(
        df, config
    )

    assert exits.tolist() == [
        False, False, True
    ]

    print("[PASS] Exit conditions")

    assert evaluate_price_exit(
        90, 100, config
    ) == "stop_loss"

    assert evaluate_price_exit(
        120, 100, config
    ) == "take_profit"

    assert evaluate_price_exit(
        105, 100, config
    ) is None

    print("[PASS] Stop loss and take profit")

    config["max_weight"] = 0.2

    budget = allocation_budget(
        config, 2
    )

    assert abs(
        budget["investable_weight"] - 0.4
    ) < 1e-10

    assert abs(
        budget["cash_weight"] - 0.6
    ) < 1e-10

    assert allocation_budget(
        config, 0
    )["cash_weight"] == 1.0

    print("[PASS] Position sizing")

    exported = strategy_to_json(config)

    imported = strategy_from_json(exported)

    assert imported == config

    print("[PASS] JSON export and import")

    invalid = deepcopy(config)

    invalid["max_positions"] = 100

    try:

        validate_strategy(invalid)

    except ValueError:

        print("[PASS] Invalid position count rejected")

    else:

        raise AssertionError(
            "Invalid strategy accepted"
        )

    invalid = deepcopy(config)

    invalid["entry_conditions"][0]["field"] = (
        "unknown_indicator"
    )

    try:

        validate_strategy(invalid)

    except ValueError:

        print("[PASS] Invalid indicator rejected")

    else:

        raise AssertionError(
            "Invalid indicator accepted"
        )

    print("\n[PASS] All strategy builder tests passed.")


if __name__ == "__main__":

    main()
