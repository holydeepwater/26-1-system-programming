
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from portfolio_pages import (
    render_portfolio_analysis,
    render_portfolio_optimization
)

from validation_page import render_validation

from screener_page import render_screener

from strategy_builder_page import render_strategy_builder

BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data"

sys.path.insert(0, str(BASE_DIR / "scripts"))

from trading_client import TradingClient


st.set_page_config(
    page_title="Quant Trading & Analytics",
    page_icon="📈",
    layout="wide"
)


STRATEGY_NAMES = {
    "buy_hold": "Buy & Hold",
    "equal_weight": "Equal Weight",
    "momentum": "Momentum",
    "60_40": "60/40 Portfolio",
    "benchmark": "SPY Benchmark"
}


STRATEGY_COLORS = {
    "Buy & Hold": "#64748b",
    "Equal Weight": "#0891b2",
    "Momentum": "#2563eb",
    "60/40 Portfolio": "#16a34a",
    "SPY Benchmark": "#d97706"
}


def load_csv(path):

    if not path.exists():

        st.error(f"File not found: {path.name}")

        st.info(
            "Run the data collection, backtest "
            "or analysis scripts first."
        )

        st.stop()

    df = pd.read_csv(path)

    if "date" in df.columns:

        df["date"] = pd.to_datetime(df["date"])

    if "strategy" in df.columns:

        df["strategy"] = df["strategy"].replace(
            STRATEGY_NAMES
        )

    return df


def display_chart(fig):

    fig.update_layout(
        template="plotly_white",
        margin=dict(l=20, r=20, t=50, b=20),
        legend_title_text=""
    )

    st.plotly_chart(
        fig,
        use_container_width=True
    )


def market_overview():

    st.header("Market Overview")

    source = st.radio(
        "Data Source",
        ["Historical Data", "Sample Data"],
        horizontal=True
    )

    folder = (
        "processed"
        if source == "Historical Data"
        else "sample"
    )

    df = load_csv(
        DATA_DIR / folder / "market_data.csv"
    )

    if source == "Sample Data":
        st.warning("Synthetic data for testing only.")

    tickers = sorted(df["ticker"].unique())

    ticker = st.selectbox("Select Asset", tickers)

    asset = df[
        df["ticker"] == ticker
    ].sort_values("date")

    min_date = asset["date"].min().date()
    max_date = asset["date"].max().date()

    date_range = st.date_input(
        "Date Range",
        value=(min_date, max_date),
        min_value=min_date,
        max_value=max_date
    )

    if len(date_range) != 2:
        st.stop()

    start, end = date_range

    asset = asset[
        (asset["date"] >= pd.Timestamp(start))
        & (asset["date"] <= pd.Timestamp(end))
    ]

    if asset.empty:
        st.warning("No market data in this period.")
        return

    latest = asset.iloc[-1]

    first_price = asset.iloc[0]["adj_close"]
    last_price = latest["adj_close"]

    period_return = last_price / first_price - 1

    c1, c2, c3, c4 = st.columns(4)

    c1.metric(
        "Last Historical Close",
        f"${latest['close']:,.2f}"
    )

    c2.metric(
        "Period Return",
        f"{period_return:.2%}"
    )

    c3.metric(
        "Average Daily Volume",
        f"{asset['volume'].mean():,.0f}"
    )

    c4.metric(
        "Trading Days",
        len(asset)
    )

    st.caption(
        f"Last observation: {latest['date'].date()}"
    )

    # Candlestick and volume chart
    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.04,
        row_heights=[0.75, 0.25]
    )

    fig.add_trace(
        go.Candlestick(
            x=asset["date"],
            open=asset["open"],
            high=asset["high"],
            low=asset["low"],
            close=asset["close"],
            name=ticker
        ),
        row=1,
        col=1
    )

    fig.add_trace(
        go.Bar(
            x=asset["date"],
            y=asset["volume"],
            name="Volume",
            marker_color="#64748b"
        ),
        row=2,
        col=1
    )

    fig.update_layout(
        title=f"{ticker} Price & Volume",
        height=600,
        xaxis_rangeslider_visible=False
    )

    fig.update_yaxes(
        title_text="USD",
        row=1, col=1
    )

    display_chart(fig)

    st.subheader("Adjusted Close")

    fig = px.line(
        asset,
        x="date",
        y="adj_close",
        labels={
            "date": "Date",
            "adj_close": "Adjusted Price (USD)"
        }
    )

    display_chart(fig)

    st.subheader("Historical Data")

    st.dataframe(
        asset.sort_values(
            "date", ascending=False
        ),
        hide_index=True,
        use_container_width=True
    )

def strategy_performance():

    st.header("Strategy Performance")

    history = load_csv(
        DATA_DIR / "backtest"
        / "portfolio_history.csv"
    )

    summary = load_csv(
        DATA_DIR / "backtest"
        / "strategy_summary.csv"
    )

    st.caption(
        f"Backtest period: "
        f"{history['date'].min().date()} ~ "
        f"{history['date'].max().date()}"
    )

    strategies = sorted(
        history["strategy"].unique()
    )

    selected = st.multiselect(
        "Select Strategies",
        strategies,
        default=strategies
    )

    if not selected:
        st.warning("Select at least one strategy.")
        return

    filtered = history[
        history["strategy"].isin(selected)
    ]

    selected_summary = summary[
        summary["strategy"].isin(selected)
    ]

    best = selected_summary.loc[
        selected_summary["total_return"].idxmax()
    ]

    c1, c2, c3 = st.columns(3)

    c1.metric(
        "Highest Return Strategy",
        best["strategy"]
    )

    c2.metric(
        "Final Equity",
        f"${best['final_equity']:,.2f}"
    )

    c3.metric(
        "Total Return",
        f"{best['total_return']:.2%}"
    )

    st.subheader("Cumulative Returns")

    fig = px.line(
        filtered,
        x="date",
        y="cumulative_return",
        color="strategy",
        color_discrete_map=STRATEGY_COLORS,
        labels={
            "date": "Date",
            "cumulative_return": "Return"
        }
    )

    fig.update_yaxes(tickformat=".0%")

    display_chart(fig)

    st.subheader("Portfolio Equity")

    fig = px.line(
        filtered,
        x="date",
        y="equity",
        color="strategy",
        color_discrete_map=STRATEGY_COLORS
    )

    fig.update_yaxes(tickprefix="$")

    display_chart(fig)

    st.subheader("Transaction Costs")

    fig = px.bar(
        selected_summary,
        x="strategy",
        y="total_cost",
        color="strategy",
        color_discrete_map=STRATEGY_COLORS
    )

    display_chart(fig)

    st.subheader("Strategy Summary")

    table = selected_summary.copy()

    table["total_return"] = (
        table["total_return"].map(
            lambda x: f"{x:.2%}"
        )
    )

    for col in [
        "initial_cash",
        "final_equity",
        "total_cost"
    ]:

        table[col] = table[col].map(
            lambda x: f"${x:,.2f}"
        )

    st.dataframe(
        table,
        hide_index=True,
        use_container_width=True
    )

    st.download_button(
        "Download Backtest Results",
        filtered.to_csv(index=False),
        file_name="portfolio_history.csv",
        mime="text/csv"
    )

def risk_analytics():

    st.header("Risk & Performance Analytics")

    metrics = load_csv(
        DATA_DIR / "analytics"
        / "performance_metrics.csv"
    )

    drawdown = load_csv(
        DATA_DIR / "analytics"
        / "drawdown_history.csv"
    )

    strategy = st.selectbox(
        "Select Strategy",
        metrics["strategy"].tolist()
    )

    row = metrics[
        metrics["strategy"] == strategy
    ].iloc[0]

    c1, c2, c3, c4 = st.columns(4)

    c1.metric(
        "CAGR",
        f"{row['cagr']:.2%}"
    )

    c2.metric(
        "Annualized Volatility",
        f"{row['annualized_volatility']:.2%}"
    )

    c3.metric(
        "Sharpe Ratio",
        f"{row['sharpe_ratio']:.3f}"
    )

    c4.metric(
        "Max Drawdown",
        f"{row['max_drawdown']:.2%}"
    )

    c5, c6, c7, c8 = st.columns(4)

    c5.metric(
        "Sortino Ratio",
        f"{row['sortino_ratio']:.3f}"
    )

    c6.metric(
        "Alpha",
        f"{row['alpha']:.2%}"
    )

    c7.metric(
        "Beta",
        f"{row['beta']:.3f}"
    )

    c8.metric(
        "Information Ratio",
        f"{row['information_ratio']:.3f}"
    )

    st.subheader("Risk-Return Comparison")

    fig = px.scatter(
        metrics,
        x="annualized_volatility",
        y="cagr",
        color="strategy",
        text="strategy",
        color_discrete_map=STRATEGY_COLORS,
        hover_data=[
            "sharpe_ratio",
            "max_drawdown",
            "beta"
        ],
        labels={
            "annualized_volatility": "Annualized Risk",
            "cagr": "Annualized Return"
        }
    )

    fig.update_traces(
        marker=dict(size=14),
        textposition="top center"
    )

    fig.update_xaxes(tickformat=".0%")
    fig.update_yaxes(tickformat=".0%")

    display_chart(fig)

    st.subheader("Drawdown Comparison")

    fig = px.line(
        drawdown,
        x="date",
        y="drawdown",
        color="strategy",
        color_discrete_map=STRATEGY_COLORS
    )

    fig.update_yaxes(tickformat=".0%")

    display_chart(fig)

    st.subheader(f"{strategy} Drawdown")

    selected_dd = drawdown[
        drawdown["strategy"] == strategy
    ]

    fig = px.area(
        selected_dd,
        x="date",
        y="drawdown",
        color_discrete_sequence=["#dc2626"]
    )

    fig.update_yaxes(tickformat=".0%")

    display_chart(fig)

    st.subheader("Sharpe Ratio Comparison")

    fig = px.bar(
        metrics.sort_values(
            "sharpe_ratio", ascending=False
        ),
        x="strategy",
        y="sharpe_ratio",
        color="strategy",
        color_discrete_map=STRATEGY_COLORS
    )

    display_chart(fig)

    st.subheader("Performance Metrics")

    table = metrics.copy()

    percentage_columns = [
        "total_return",
        "cagr",
        "annualized_volatility",
        "max_drawdown",
        "win_rate",
        "annualized_turnover",
        "alpha",
        "tracking_error",
        "excess_return"
    ]

    for col in percentage_columns:

        if col in table.columns:

            table[col] = table[col].map(
                lambda x: f"{x:.2%}"
            )

    st.dataframe(
        table,
        hide_index=True,
        use_container_width=True
    )

    st.download_button(
        "Download Performance Metrics",
        metrics.to_csv(index=False),
        file_name="performance_metrics.csv",
        mime="text/csv"
    )

def trading_terminal():

    st.header("Trading Terminal")

    st.warning(
        "Local paper trading only. "
        "Prices and cash are integer USD cents. "
        "Do not use real account information."
    )

    port = st.number_input(
        "Server Port",
        min_value=1024,
        max_value=65535,
        value=8081,
        step=1
    )

    username = st.text_input(
        "Account ID",
        value="dashboard_user",
        max_chars=31
    )

    def request(command, login=True):

        if login and (
            not username
            or len(username) > 31
            or not all(
                c.isascii()
                and (c.isalnum() or c in "_-")
                for c in username
            )
        ):
            return "[ERROR] Invalid account ID"

        try:

            with TradingClient(
                host="127.0.0.1",
                port=int(port)
            ) as client:

                if login:

                    result = client.command(
                        f"login {username}"
                    )

                    if result != "[login] success":
                        return result

                return client.command(command)

        except Exception as e:

            return f"[ERROR] {e}"

    c1, c2 = st.columns(2)

    with c1:

        if st.button("Register Account"):

            if username and all(
                c.isascii()
                and (c.isalnum() or c in "_-")
                for c in username
            ):

                st.code(
                    request(
                        f"register {username}",
                        login=False
                    )
                )

            else:
                st.error("Invalid account ID")

    with c2:

        if st.button("Check Connection"):

            st.code(
                request(
                    "market status",
                    login=False
                )
            )

    st.divider()

    st.subheader("Account Information")

    c1, c2, c3, c4 = st.columns(4)

    commands = [
        ("Balance", "balance"),
        ("Portfolio", "portfolio"),
        ("Orders", "orders"),
        ("History", "history")
    ]

    for column, (label, command) in zip(
        [c1, c2, c3, c4],
        commands
    ):

        if column.button(label):

            st.session_state["account_response"] = (
                request(command)
            )

    if "account_response" in st.session_state:

        st.code(
            st.session_state["account_response"]
        )

    st.divider()

    st.subheader("Market Information")

    stock_id = st.number_input(
        "Stock ID",
        min_value=1,
        max_value=10,
        value=1,
        step=1
    )

    c1, c2 = st.columns(2)

    if c1.button("Market Prices"):

        st.session_state["market_response"] = (
            request("show", login=False)
        )

    if c2.button("Order Book"):

        st.session_state["market_response"] = (
            request(
                f"orderbook {stock_id}",
                login=False
            )
        )

    if "market_response" in st.session_state:

        st.code(
            st.session_state["market_response"]
        )

    st.divider()

    st.subheader("Cash Management")

    with st.form("cash_form"):

        action = st.selectbox(
            "Action",
            ["deposit", "withdraw"]
        )

        cash = st.number_input(
            "Amount (USD cents)",
            min_value=1,
            value=10000000,
            step=100
        )

        submitted = st.form_submit_button(
            "Submit Cash Request"
        )

        if submitted:

            st.code(
                request(f"{action} {cash}")
            )

    st.divider()

    st.subheader("Order Entry")

    with st.form("trade_form"):

        side = st.selectbox(
            "Order Type",
            [
                "buy",
                "sell",
                "limitbuy",
                "limitsell"
            ]
        )

        order_stock = st.number_input(
            "Order Stock ID",
            min_value=1,
            max_value=10,
            value=1,
            step=1
        )

        quantity = st.number_input(
            "Quantity",
            min_value=1,
            max_value=1000000,
            value=1,
            step=1
        )

        price = st.number_input(
            "Limit Price (USD cents)",
            min_value=1,
            max_value=2147483647,
            value=10000,
            step=1
        )

        st.caption(
            "Limit price is ignored "
            "for immediate buy/sell orders."
        )

        submitted = st.form_submit_button(
            "Submit Order"
        )

        if submitted:

            if side in ["limitbuy", "limitsell"]:

                command = (
                    f"{side} {order_stock} "
                    f"{quantity} {price}"
                )

            else:

                command = (
                    f"{side} {order_stock} "
                    f"{quantity}"
                )

            st.code(request(command))

    st.subheader("Cancel Order")

    with st.form("cancel_form"):

        order_id = st.text_input("Order ID")

        submitted = st.form_submit_button(
            "Cancel Order"
        )

        if submitted:

            if (
                order_id.isascii()
                and order_id.isdigit()
                and len(order_id) <= 19
            ):

                st.code(
                    request(
                        f"cancel {order_id}"
                    )
                )

            else:
                st.error("Invalid order ID")


def trading_terminal():

    st.header("Trading Terminal")

    st.warning(
        "Local paper trading only. "
        "Prices and cash are integer USD cents. "
        "Do not use real account information."
    )

    port = st.number_input(
        "Server Port",
        min_value=1024,
        max_value=65535,
        value=8081,
        step=1
    )

    username = st.text_input(
        "Account ID",
        value="dashboard_user",
        max_chars=31
    )

    def request(command, login=True):

        if login and (
            not username
            or len(username) > 31
            or not all(
                c.isascii()
                and (c.isalnum() or c in "_-")
                for c in username
            )
        ):
            return "[ERROR] Invalid account ID"

        try:

            with TradingClient(
                host="127.0.0.1",
                port=int(port)
            ) as client:

                if login:

                    result = client.command(
                        f"login {username}"
                    )

                    if result != "[login] success":
                        return result

                return client.command(command)

        except Exception as e:

            return f"[ERROR] {e}"

    c1, c2 = st.columns(2)

    with c1:

        if st.button("Register Account"):

            if username and all(
                c.isascii()
                and (c.isalnum() or c in "_-")
                for c in username
            ):

                st.code(
                    request(
                        f"register {username}",
                        login=False
                    )
                )

            else:
                st.error("Invalid account ID")

    with c2:

        if st.button("Check Connection"):

            st.code(
                request(
                    "market status",
                    login=False
                )
            )

    st.divider()

    st.subheader("Account Information")

    c1, c2, c3, c4 = st.columns(4)

    commands = [
        ("Balance", "balance"),
        ("Portfolio", "portfolio"),
        ("Orders", "orders"),
        ("History", "history")
    ]

    for column, (label, command) in zip(
        [c1, c2, c3, c4],
        commands
    ):

        if column.button(label):

            st.session_state["account_response"] = (
                request(command)
            )

    if "account_response" in st.session_state:

        st.code(
            st.session_state["account_response"]
        )

    st.divider()

    st.subheader("Market Information")

    stock_id = st.number_input(
        "Stock ID",
        min_value=1,
        max_value=10,
        value=1,
        step=1
    )

    c1, c2 = st.columns(2)

    if c1.button("Market Prices"):

        st.session_state["market_response"] = (
            request("show", login=False)
        )

    if c2.button("Order Book"):

        st.session_state["market_response"] = (
            request(
                f"orderbook {stock_id}",
                login=False
            )
        )

    if "market_response" in st.session_state:

        st.code(
            st.session_state["market_response"]
        )

    st.divider()

    st.subheader("Cash Management")

    with st.form("cash_form"):

        action = st.selectbox(
            "Action",
            ["deposit", "withdraw"]
        )

        cash = st.number_input(
            "Amount (USD cents)",
            min_value=1,
            value=10000000,
            step=100
        )

        submitted = st.form_submit_button(
            "Submit Cash Request"
        )

        if submitted:

            st.code(
                request(f"{action} {cash}")
            )

    st.divider()

    st.subheader("Order Entry")

    with st.form("trade_form"):

        side = st.selectbox(
            "Order Type",
            [
                "buy",
                "sell",
                "limitbuy",
                "limitsell"
            ]
        )

        order_stock = st.number_input(
            "Order Stock ID",
            min_value=1,
            max_value=10,
            value=1,
            step=1
        )

        quantity = st.number_input(
            "Quantity",
            min_value=1,
            max_value=1000000,
            value=1,
            step=1
        )

        price = st.number_input(
            "Limit Price (USD cents)",
            min_value=1,
            max_value=2147483647,
            value=10000,
            step=1
        )

        st.caption(
            "Limit price is ignored "
            "for immediate buy/sell orders."
        )

        submitted = st.form_submit_button(
            "Submit Order"
        )

        if submitted:

            if side in ["limitbuy", "limitsell"]:

                command = (
                    f"{side} {order_stock} "
                    f"{quantity} {price}"
                )

            else:

                command = (
                    f"{side} {order_stock} "
                    f"{quantity}"
                )

            st.code(request(command))

    st.subheader("Cancel Order")

    with st.form("cancel_form"):

        order_id = st.text_input("Order ID")

        submitted = st.form_submit_button(
            "Cancel Order"
        )

        if submitted:

            if (
                order_id.isascii()
                and order_id.isdigit()
                and len(order_id) <= 19
            ):

                st.code(
                    request(
                        f"cancel {order_id}"
                    )
                )

            else:
                st.error("Invalid order ID")

def main():

    st.sidebar.title(
        "Quant Trading & Analytics"
    )

    st.sidebar.caption(
        "Concurrent Trading Server"
    )

    st.sidebar.caption(
        "Historical Backtesting"
    )

    st.sidebar.caption(
        "Portfolio Risk Analytics"
    )

    page = st.sidebar.radio(
        "Navigation",
        [
            "Market Overview",
            "Stock Screener",
            "Strategy Builder",
            "Strategy Performance",
            "Risk Analytics",
            "Portfolio Analysis",
            "Portfolio Optimization",
            "Strategy Validation",
            "Trading Terminal"
        ]
    )

    st.sidebar.divider()

    st.sidebar.info(
        "Research and paper trading project"
    )

    st.title("Quant Trading & Analytics System")

    if page == "Market Overview":
        market_overview()

    elif page == "Stock Screener":
        render_screener()
    
    elif page == "Strategy Builder":
        render_strategy_builder()   

    elif page == "Strategy Performance":
        strategy_performance()

    elif page == "Risk Analytics":
        risk_analytics()

    elif page == "Portfolio Analysis":
        render_portfolio_analysis()

    elif page == "Portfolio Optimization":
        render_portfolio_optimization()

    elif page == "Strategy Validation":
        render_validation()

    elif page == "Trading Terminal":
        trading_terminal()

if __name__ == "__main__":
    main()
