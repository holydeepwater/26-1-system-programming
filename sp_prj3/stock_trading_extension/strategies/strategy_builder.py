
import json
import math
from pathlib import Path

import pandas as pd

from screener import (
    INDICATORS,
    OPERATORS,
    BOOLEAN_FIELDS,
    evaluate_condition,
    screen_stocks
)


ALLOCATION_METHODS = {
    "equal_weight": "Equal Weight",
    "minimum_variance": "Minimum Variance",
    "maximum_sharpe": "Maximum Sharpe",
    "risk_parity": "Risk Parity"
}


REBALANCING_OPTIONS = {
    1: "Daily",
    5: "Weekly",
    21: "Monthly",
    63: "Quarterly",
    126: "Semiannually",
    252: "Annually"
}


DEFAULT_TICKERS = [
    "AAPL", "MSFT", "NVDA",
    "AMZN", "GOOGL", "JPM",
    "XOM", "JNJ", "SPY", "TLT"
]


def create_strategy(universe=None):

    return {
        "schema_version": 1,
        "name": "My Strategy",
        "description": "",
        "universe": list(
            DEFAULT_TICKERS
            if universe is None
            else universe
        ),
        "entry_conditions": [],
        "entry_logic": "AND",
        "exit_conditions": [],
        "exit_logic": "AND",
        "sort_by": "return_60",
        "ascending": False,
        "max_positions": 3,
        "allocation_method": "equal_weight",
        "max_weight": 0.5,
        "cash_reserve": 0.1,
        "stop_loss": None,
        "take_profit": None,
        "rebalance_days": 21,
        "optimization_lookback": 252,
        "risk_free_rate": 0.02
    }


def validate_conditions(conditions):

    if not isinstance(conditions, list):
        raise ValueError("Conditions must be a list")

    for condition in conditions:

        if not isinstance(condition, dict):
            raise ValueError("Invalid condition")

        field = condition.get("field")
        op = condition.get("operator")
        value = condition.get("value")

        if field not in INDICATORS:
            raise ValueError(
                f"Unknown indicator: {field}"
            )

        if op not in OPERATORS:
            raise ValueError(
                f"Invalid operator: {op}"
            )

        if (
            not isinstance(value, (int, float))
            or isinstance(value, bool)
            or not math.isfinite(value)
        ):
            raise ValueError(
                "Condition value must be finite"
            )

        if field in BOOLEAN_FIELDS:

            if value not in [0, 1]:
                raise ValueError(
                    "Boolean condition requires 0 or 1"
                )

            if op not in ["==", "!="]:
                raise ValueError(
                    "Invalid boolean operator"
                )


def validate_strategy(config):

    if not isinstance(config, dict):
        raise ValueError("Strategy must be an object")

    required = set(create_strategy())

    missing = required - set(config)

    if missing:
        raise ValueError(
            f"Missing fields: {sorted(missing)}"
        )

    unknown = set(config) - required

    if unknown:
        raise ValueError(
            f"Unknown fields: {sorted(unknown)}"
        )

    if config["schema_version"] != 1:
        raise ValueError("Invalid schema version")

    if not isinstance(config["name"], str):
        raise ValueError("Invalid strategy name")

    if not config["name"].strip():
        raise ValueError("Strategy name is required")

    if not isinstance(config["description"], str):
        raise ValueError("Invalid description")

    universe = config["universe"]

    if not isinstance(universe, list) or not universe:
        raise ValueError("Select at least one asset")

    if any(
        not isinstance(t, str) or not t.strip()
        for t in universe
    ):
        raise ValueError("Invalid ticker")

    if len(set(universe)) != len(universe):
        raise ValueError("Duplicate tickers")

    for key in ["entry_logic", "exit_logic"]:

        if config[key] not in ["AND", "OR"]:
            raise ValueError("Invalid condition logic")

    validate_conditions(
        config["entry_conditions"]
    )

    validate_conditions(
        config["exit_conditions"]
    )

    if config["sort_by"] not in INDICATORS:
        raise ValueError("Invalid ranking indicator")

    if not isinstance(config["ascending"], bool):
        raise ValueError("Invalid ranking direction")

    if config["allocation_method"] not in ALLOCATION_METHODS:
        raise ValueError("Invalid allocation method")

    count = config["max_positions"]

    if type(count) is not int:
        raise ValueError("Invalid maximum positions")

    if not 1 <= count <= len(universe):
        raise ValueError("Invalid maximum positions")

    for key in [
        "max_weight",
        "cash_reserve",
        "risk_free_rate"
    ]:

        value = config[key]

        if (
            not isinstance(value, (int, float))
            or isinstance(value, bool)
            or not math.isfinite(value)
        ):
            raise ValueError(f"Invalid {key}")

    if not 0 < config["max_weight"] <= 1:
        raise ValueError("Invalid maximum weight")

    if not 0 <= config["cash_reserve"] < 1:
        raise ValueError("Invalid cash reserve")

    for key in ["stop_loss", "take_profit"]:

        value = config[key]

        if value is None:
            continue

        if (
            not isinstance(value, (int, float))
            or isinstance(value, bool)
            or not math.isfinite(value)
            or value <= 0
        ):
            raise ValueError(f"Invalid {key}")

    if (
        config["stop_loss"] is not None
        and config["stop_loss"] >= 1
    ):
        raise ValueError("Stop loss must be below 100%")

    if (
        type(config["rebalance_days"]) is not int
        or config["rebalance_days"] < 1
    ):
        raise ValueError("Invalid rebalancing interval")

    if (
        type(config["optimization_lookback"]) is not int
        or config["optimization_lookback"] < 3
    ):
        raise ValueError("Invalid optimization lookback")

    return True


def select_candidates(df, config, as_of):

    validate_strategy(config)

    return screen_stocks(
        df,
        as_of=as_of,
        conditions=config["entry_conditions"],
        logic=config["entry_logic"],
        universe=config["universe"],
        sort_by=config["sort_by"],
        ascending=config["ascending"],
        top_n=config["max_positions"]
    )


def evaluate_exit_conditions(snapshot, config):

    conditions = config["exit_conditions"]

    if not conditions:

        return pd.Series(
            False,
            index=snapshot.index
        )

    masks = pd.concat([
        evaluate_condition(snapshot, condition)
        for condition in conditions
    ], axis=1)

    if config["exit_logic"] == "AND":
        return masks.all(axis=1)

    return masks.any(axis=1)


def evaluate_price_exit(
    current_price,
    entry_price,
    config
):

    if (
        not math.isfinite(current_price)
        or not math.isfinite(entry_price)
        or current_price <= 0
        or entry_price <= 0
    ):
        raise ValueError("Invalid price")

    pnl = current_price / entry_price - 1

    stop = config["stop_loss"]
    profit = config["take_profit"]

    if stop is not None:
        if pnl <= -stop + 1e-12:
            return "stop_loss"

    if profit is not None:
        if pnl >= profit - 1e-12:
            return "take_profit"

    return None


def allocation_budget(config, candidate_count):

    if candidate_count < 0:
        raise ValueError("Invalid candidate count")

    investable = min(
        1 - config["cash_reserve"],
        candidate_count * config["max_weight"]
    )

    return {
        "investable_weight": investable,
        "cash_weight": 1 - investable
    }


def strategy_to_json(config):

    validate_strategy(config)

    return json.dumps(
        config,
        indent=2,
        ensure_ascii=False,
        allow_nan=False
    )


def strategy_from_json(text):

    config = json.loads(text)

    validate_strategy(config)

    return config


def save_strategy(config, path):

    path = Path(path)

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    path.write_text(
        strategy_to_json(config),
        encoding="utf-8"
    )


def load_strategy(path):

    return strategy_from_json(
        Path(path).read_text(
            encoding="utf-8"
        )
    )
