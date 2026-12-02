
import sys
from pathlib import Path

import pandas as pd
import streamlit as st
import plotly.express as px


BASE_DIR = Path(__file__).resolve().parents[1]

sys.path.insert(
    0, str(BASE_DIR / "portfolio")
)

from portfolio_analysis import load_prices

from run_walk_forward import (
    compare_models,
    DEFAULT_TICKERS
)


DATA_PATH = (
    BASE_DIR /
    "data/processed/market_data.csv"
)


def render_validation():

    st.header("Strategy Validation")

    st.caption(
        "Out-of-Sample and Walk-Forward Analysis"
    )

    if not DATA_PATH.exists():

        st.error("Historical market data not found.")
        return

    df = pd.read_csv(
        DATA_PATH,
        parse_dates=["date"]
    )

    available = sorted(
        df["ticker"].unique()
    )

    if "SPY" not in available:

        st.error("SPY benchmark data is required.")
        return

    selected = st.multiselect(
        "Select Assets",
        available,
        default=[
            t for t in DEFAULT_TICKERS
            if t in available
        ]
    )

    mode = st.radio(
        "Validation Method",
        ["walk_forward", "out_of_sample"],
        format_func=lambda x: {
            "walk_forward": "Walk-Forward",
            "out_of_sample": "Out-of-Sample"
        }[x],
        horizontal=True
    )

    min_date = df["date"].min().date()
    max_date = df["date"].max().date()

    default_test = max(
        min_date,
        min(
            pd.Timestamp("2024-01-01").date(),
            max_date
        )
    )

    col1, col2 = st.columns(2)

    with col1:

        start = st.date_input(
            "Historical Data Start",
            min_date,
            min_value=min_date,
            max_value=max_date
        )

        test_start = st.date_input(
            "Test Start Date",
            default_test,
            min_value=min_date,
            max_value=max_date
        )

        lookback = st.number_input(
            "Training Window (Trading Days)",
            min_value=20,
            max_value=1500,
            value=252,
            step=21
        )

        capital = st.number_input(
            "Initial Capital (USD)",
            min_value=100.0,
            value=100000.0,
            step=1000.0
        )

    with col2:

        end = st.date_input(
            "Test End Date",
            max_date,
            min_value=min_date,
            max_value=max_date
        )

        rebalance_days = st.selectbox(
            "Rebalancing Interval",
            [1, 5, 21, 63, 126, 252],
            index=2,
            disabled=mode == "out_of_sample"
        )

        max_weight = st.slider(
            "Maximum Asset Weight (%)",
            10, 100, 30, 5
        ) / 100

        fee_rate = st.number_input(
            "Transaction Fee (%)",
            min_value=0.0,
            max_value=5.0,
            value=0.1,
            step=0.01
        ) / 100

    rf = st.number_input(
        "Risk-Free Rate (%)",
        value=2.0,
        step=0.25
    ) / 100

    valid = (
        len(selected) >= 2
        and len(selected) * max_weight >= 1 - 1e-10
        and start < test_start < end
    )

    if not valid:

        st.warning(
            "Check asset count, weight cap and dates."
        )

    if st.button(
        "Run Validation",
        disabled=not valid
    ):

        st.session_state.pop(
            "validation_result", None
        )

        try:

            required = list(
                dict.fromkeys(selected + ["SPY"])
            )

            prices = load_prices(
                DATA_PATH,
                required,
                start,
                end
            )

            with st.spinner(
                "Running portfolio validation..."
            ):

                result = compare_models(
                    prices,
                    selected,
                    mode=mode,
                    lookback=int(lookback),
                    rebalance_days=rebalance_days,
                    initial_cash=capital,
                    risk_free_rate=rf,
                    max_weight=max_weight,
                    fee_rate=fee_rate,
                    test_start=test_start
                )

            st.session_state["validation_result"] = {
                "result": result,
                "mode": mode,
                "lookback": lookback,
                "fee_rate": fee_rate,
                "max_weight": max_weight,
                "rebalance_days": rebalance_days
            }

        except Exception as exc:

            st.error(str(exc))

    saved = st.session_state.get(
        "validation_result"
    )

    if saved is None:
        return

    result = saved["result"]

    summary = result["summary"]
    history = result["history"]
    weights = result["weights"]

    st.caption(
        f"Last run: {saved['mode']} | "
        f"Training: {saved['lookback']} days | "
        f"Weight cap: {saved['max_weight']:.0%} | "
        f"Fee: {saved['fee_rate']:.2%}"
    )

    st.info(
        "Weights are estimated using data "
        "available before execution. "
        "Transaction costs are included. "
        "Run again after changing inputs."
    )

    st.subheader("Out-of-Sample Performance")

    st.dataframe(
        summary.style.format({
            "initial_cash": "${:,.2f}",
            "final_equity": "${:,.2f}",
            "total_return": "{:.2%}",
            "cagr": "{:.2%}",
            "annualized_volatility": "{:.2%}",
            "sharpe_ratio": "{:.3f}",
            "max_drawdown": "{:.2%}",
            "total_transaction_cost": "${:,.2f}",
            "annualized_turnover": "{:.2%}"
        }),
        use_container_width=True
    )

    tab1, tab2, tab3, tab4 = st.tabs([
        "Performance",
        "Weight History",
        "Trading Costs",
        "Export"
    ])

    with tab1:

        fig = px.line(
            history,
            x="date",
            y="equity",
            color="method",
            title="Portfolio Equity"
        )

        st.plotly_chart(
            fig, use_container_width=True
        )

        fig = px.line(
            history,
            x="date",
            y="drawdown",
            color="method",
            title="Drawdown Comparison"
        )

        fig.update_yaxes(tickformat=".0%")

        st.plotly_chart(
            fig, use_container_width=True
        )

    with tab2:

        method = st.selectbox(
            "Optimization Model",
            weights["method"].unique()
        )

        chosen = weights[
            weights["method"] == method
        ].copy()

        fig = px.bar(
            chosen,
            x="date",
            y="target_weight",
            color="ticker",
            barmode="stack",
            title="Target Weight History"
        )

        fig.update_yaxes(tickformat=".0%")

        st.plotly_chart(
            fig, use_container_width=True
        )

        st.dataframe(chosen)

    with tab3:

        fig = px.bar(
            summary,
            x="method",
            y="total_transaction_cost",
            title="Total Transaction Costs"
        )

        st.plotly_chart(
            fig, use_container_width=True
        )

        fig = px.bar(
            summary,
            x="method",
            y="annualized_turnover",
            title="Annualized Turnover"
        )

        fig.update_yaxes(tickformat=".0%")

        st.plotly_chart(
            fig, use_container_width=True
        )

    with tab4:

        for key, filename in [
            ("summary", "validation_summary.csv"),
            ("history", "validation_history.csv"),
            ("weights", "weight_history.csv")
        ]:

            st.download_button(
                f"Download {filename}",
                result[key].to_csv(
                    index=False
                ).encode("utf-8-sig"),
                file_name=filename,
                mime="text/csv"
            )
