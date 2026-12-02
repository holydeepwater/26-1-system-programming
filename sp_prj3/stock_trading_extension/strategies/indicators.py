
import numpy as np
import pandas as pd


TRADING_DAYS = 252


# ----------------------------------
# Return and Trend
# ----------------------------------

def sma(price, period=20):

    return price.rolling(
        period,
        min_periods=period
    ).mean()


def ema(price, period=20):

    return price.ewm(
        span=period,
        adjust=False,
        min_periods=period
    ).mean()


def roc(price, period=20):

    return price.pct_change(
        periods=period,
        fill_method=None
    )


def macd(
    price,
    fast=12,
    slow=26,
    signal=9
):

    line = (
        ema(price, fast)
        - ema(price, slow)
    )

    signal_line = ema(
        line, signal
    )

    histogram = line - signal_line

    return line, signal_line, histogram


# ----------------------------------
# Momentum
# ----------------------------------

def rsi(price, period=14):

    delta = price.diff()

    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)

    avg_gain = gain.ewm(
        alpha=1 / period,
        adjust=False,
        min_periods=period
    ).mean()

    avg_loss = loss.ewm(
        alpha=1 / period,
        adjust=False,
        min_periods=period
    ).mean()

    rs = avg_gain / avg_loss

    result = 100 - (
        100 / (1 + rs)
    )

    result = result.mask(
        (avg_loss == 0) & (avg_gain > 0),
        100
    )

    result = result.mask(
        (avg_gain == 0) & (avg_loss > 0),
        0
    )

    result = result.mask(
        (avg_gain == 0) & (avg_loss == 0),
        50
    )

    return result


# ----------------------------------
# Volatility
# ----------------------------------

def volatility(price, period=20):

    returns = price.pct_change(
        fill_method=None
    )

    return (
        returns.rolling(
            period,
            min_periods=period
        ).std()
        * np.sqrt(TRADING_DAYS)
    )


def bollinger_bands(
    price,
    period=20,
    multiplier=2
):

    middle = sma(price, period)

    std = price.rolling(
        period,
        min_periods=period
    ).std(ddof=0)

    upper = middle + multiplier * std
    lower = middle - multiplier * std

    return middle, upper, lower


def atr(
    high,
    low,
    close,
    period=14
):

    previous_close = close.shift(1)

    true_range = pd.concat([
        high - low,
        (high - previous_close).abs(),
        (low - previous_close).abs()
    ], axis=1).max(axis=1)

    return true_range.ewm(
        alpha=1 / period,
        adjust=False,
        min_periods=period
    ).mean()


# ----------------------------------
# Volume and Breakout
# ----------------------------------

def volume_ratio(volume, period=20):

    average_volume = (
        volume.shift(1)
        .rolling(period)
        .mean()
    )

    return volume / average_volume.replace(
        0, np.nan
    )


def rolling_high(price, period=20):

    return (
        price.shift(1)
        .rolling(period)
        .max()
    )


def rolling_low(price, period=20):

    return (
        price.shift(1)
        .rolling(period)
        .min()
    )


def drawdown(price):

    return price / price.cummax() - 1


def cross_above(a, b):

    return (
        (a > b)
        & (a.shift(1) <= b.shift(1))
    )


def cross_below(a, b):

    return (
        (a < b)
        & (a.shift(1) >= b.shift(1))
    )


# ----------------------------------
# Common Indicator Engine
# ----------------------------------

def calculate_indicators(df):

    required = {
        "date", "ticker", "high", "low",
        "close", "adj_close", "volume"
    }

    missing = required - set(df.columns)

    if missing:
        raise ValueError(
            f"Missing columns: {missing}"
        )

    result = df.copy()

    result["date"] = pd.to_datetime(
        result["date"]
    )

    result = result.sort_values(
        ["ticker", "date"]
    ).reset_index(drop=True)

    if result.duplicated(
        ["ticker", "date"]
    ).any():

        raise ValueError(
            "Duplicate ticker/date rows"
        )

    numeric_columns = [
        "high", "low", "close",
        "adj_close", "volume"
    ]

    for column in numeric_columns:

        result[column] = pd.to_numeric(
            result[column],
            errors="raise"
        )

    if not np.isfinite(
        result[numeric_columns].to_numpy()
    ).all():

        raise ValueError("Invalid market data")

    if (
        result[
            ["high", "low", "close", "adj_close"]
        ] <= 0
    ).any().any():

        raise ValueError("Prices must be positive")

    if (result["volume"] < 0).any():
        raise ValueError("Negative volume")

    all_results = []

    for ticker, group in result.groupby(
        "ticker", sort=False
    ):

        group = group.copy()

        price = group["adj_close"]

        # Adjust OHLC consistently with adj_close.
        adjustment = (
            group["adj_close"]
            / group["close"]
        )

        adjusted_high = (
            group["high"] * adjustment
        )

        adjusted_low = (
            group["low"] * adjustment
        )

        # Return
        for period in [1, 5, 20, 60, 120, 252]:

            group[f"return_{period}"] = roc(
                price, period
            )

        # Moving averages
        for period in [5, 10, 20, 60, 120, 200]:

            group[f"sma_{period}"] = sma(
                price, period
            )

            group[f"ema_{period}"] = ema(
                price, period
            )

            group[f"sma_gap_{period}"] = (
                price / group[f"sma_{period}"]
                - 1
            )

        # MACD
        (
            group["macd"],
            group["macd_signal"],
            group["macd_histogram"]
        ) = macd(price)

        # RSI
        group["rsi_14"] = rsi(price, 14)

        # Bollinger Bands
        (
            group["bb_middle"],
            group["bb_upper"],
            group["bb_lower"]
        ) = bollinger_bands(price)

        band_width = (
            group["bb_upper"]
            - group["bb_lower"]
        )

        group["bb_position"] = (
            (price - group["bb_lower"])
            / band_width.replace(0, np.nan)
        )

        # Volatility
        for period in [20, 60, 120]:

            group[f"volatility_{period}"] = (
                volatility(price, period)
            )

        group["atr_14"] = atr(
            adjusted_high,
            adjusted_low,
            price
        )

        group["atr_pct"] = (
            group["atr_14"] / price
        )

        # Volume
        group["volume_ratio_20"] = volume_ratio(
            group["volume"], 20
        )

        group["trading_value"] = (
            group["close"] * group["volume"]
        )

        # Breakout
        for period in [20, 60, 252]:

            group[f"high_{period}"] = (
                rolling_high(price, period)
            )

            group[f"low_{period}"] = (
                rolling_low(price, period)
            )

            group[f"breakout_{period}"] = (
                price > group[f"high_{period}"]
            )

        group["drawdown"] = drawdown(price)

        # Trend signals
        group["golden_cross_20_60"] = (
            cross_above(
                group["sma_20"],
                group["sma_60"]
            )
        )

        group["death_cross_20_60"] = (
            cross_below(
                group["sma_20"],
                group["sma_60"]
            )
        )

        group["macd_buy_signal"] = (
            cross_above(
                group["macd"],
                group["macd_signal"]
            )
        )

        group["macd_sell_signal"] = (
            cross_below(
                group["macd"],
                group["macd_signal"]
            )
        )

        all_results.append(group)

    return pd.concat(
        all_results,
        ignore_index=True
    )
