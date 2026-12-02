
import operator

import numpy as np
import pandas as pd


# Indicator name, description, display scale
INDICATORS = {
    "close": ("Stock Price (USD)", 1),
    "return_1": ("1-Day Return (%)", 100),
    "return_5": ("5-Day Return (%)", 100),
    "return_20": ("20-Day Return (%)", 100),
    "return_60": ("60-Day Return (%)", 100),
    "return_120": ("120-Day Return (%)", 100),
    "return_252": ("252-Day Return (%)", 100),
    "rsi_14": ("RSI (14-Day)", 1),
    "sma_gap_5": ("Price vs SMA 5 (%)", 100),
    "sma_gap_20": ("Price vs SMA 20 (%)", 100),
    "sma_gap_60": ("Price vs SMA 60 (%)", 100),
    "sma_gap_200": ("Price vs SMA 200 (%)", 100),
    "macd": ("MACD", 1),
    "macd_histogram": ("MACD Histogram", 1),
    "bb_position": ("Bollinger Band Position", 1),
    "volatility_20": ("20-Day Volatility (%)", 100),
    "volatility_60": ("60-Day Volatility (%)", 100),
    "volatility_120": ("120-Day Volatility (%)", 100),
    "volume_ratio_20": ("Volume Ratio (20-Day)", 1),
    "volume": ("Trading Volume", 1),
    "trading_value": ("Estimated Trading Value (USD)", 1),
    "atr_pct": ("ATR / Price (%)", 100),
    "drawdown": ("Drawdown (%)", 100),
    "breakout_20": ("20-Day High Breakout", 1),
    "breakout_60": ("60-Day High Breakout", 1),
    "breakout_252": ("252-Day High Breakout", 1),
    "golden_cross_20_60": ("Golden Cross (20/60)", 1),
    "death_cross_20_60": ("Death Cross (20/60)", 1),
    "macd_buy_signal": ("MACD Bullish Cross", 1),
    "macd_sell_signal": ("MACD Bearish Cross", 1)
}


BOOLEAN_FIELDS = {
    "breakout_20",
    "breakout_60",
    "breakout_252",
    "golden_cross_20_60",
    "death_cross_20_60",
    "macd_buy_signal",
    "macd_sell_signal"
}


OPERATORS = {
    ">": operator.gt,
    ">=": operator.ge,
    "<": operator.lt,
    "<=": operator.le,
    "==": operator.eq,
    "!=": operator.ne
}


# Required history for boolean indicators.
# Prevent unavailable signals from being treated
# as valid False values.
BOOLEAN_REFERENCES = {
    "breakout_20": ["high_20"],
    "breakout_60": ["high_60"],
    "breakout_252": ["high_252"],
    "golden_cross_20_60": ["sma_20", "sma_60"],
    "death_cross_20_60": ["sma_20", "sma_60"],
    "macd_buy_signal": ["macd", "macd_signal"],
    "macd_sell_signal": ["macd", "macd_signal"]
}


def get_snapshot(df, as_of, universe=None):

    data = df.copy()

    data["date"] = pd.to_datetime(data["date"])

    date = pd.Timestamp(as_of).normalize()

    data = data[
        data["date"].dt.normalize() <= date
    ].copy()

    if universe is not None:

        data = data[
            data["ticker"].isin(universe)
        ].copy()

    if data.empty:
        return data

    # Use only a common market date.
    # Do not mix stale prices with recent prices.
    latest_date = data["date"].max()

    data = data[
        data["date"] == latest_date
    ].copy()

    if data["ticker"].duplicated().any():

        raise ValueError(
            "Duplicate ticker on snapshot date"
        )

    return data.reset_index(drop=True)


def evaluate_condition(snapshot, condition):

    field = condition["field"]
    op = condition["operator"]
    value = float(condition["value"])

    if field not in INDICATORS:
        raise ValueError(f"Unknown field: {field}")

    if field not in snapshot.columns:
        raise ValueError(f"Missing field: {field}")

    if op not in OPERATORS:
        raise ValueError(f"Invalid operator: {op}")

    if not np.isfinite(value):
        raise ValueError("Invalid condition value")

    if field in BOOLEAN_FIELDS:

        if value not in [0.0, 1.0]:
            raise ValueError(
                "Boolean condition requires 0 or 1"
            )

    scale = INDICATORS[field][1]

    # Convert displayed percentages to decimals.
    threshold = value / scale

    series = pd.to_numeric(
        snapshot[field],
        errors="coerce"
    )

    valid = (
        series.notna()
        & np.isfinite(series)
    )

    if field in BOOLEAN_FIELDS:

        for reference in BOOLEAN_REFERENCES[field]:

            if reference not in snapshot.columns:

                raise ValueError(
                    f"Missing reference: {reference}"
                )

            valid &= snapshot[reference].notna()

    matched = OPERATORS[op](
        series, threshold
    )

    return matched.fillna(False) & valid


def screen_stocks(
    df,
    as_of,
    conditions=None,
    logic="AND",
    universe=None,
    sort_by="return_60",
    ascending=False,
    top_n=10
):

    if logic not in ["AND", "OR"]:
        raise ValueError("Invalid logic")

    if top_n < 1:
        raise ValueError("top_n must be positive")

    if sort_by not in INDICATORS:
        raise ValueError("Invalid sort field")

    snapshot = get_snapshot(
        df, as_of, universe
    )

    if snapshot.empty:
        return snapshot

    conditions = conditions or []

    if conditions:

        masks = [
            evaluate_condition(
                snapshot, condition
            )
            for condition in conditions
        ]

        mask_df = pd.concat(
            masks, axis=1
        )

        if logic == "AND":
            matched = mask_df.all(axis=1)

        else:
            matched = mask_df.any(axis=1)

        result = snapshot[matched].copy()

    else:

        result = snapshot.copy()

    if sort_by not in result.columns:
        raise ValueError("Missing sort field")

    # Exclude unavailable ranking values.
    result = result.dropna(
        subset=[sort_by]
    )

    result = result.sort_values(
        [sort_by, "ticker"],
        ascending=[ascending, True]
    )

    result = result.head(top_n)

    return result.reset_index(drop=True)
