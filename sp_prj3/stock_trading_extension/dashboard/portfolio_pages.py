
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st
import plotly.express as px
import plotly.graph_objects as go


BASE_DIR = Path(__file__).resolve().parents[1]

sys.path.insert(
    0, str(BASE_DIR / "portfolio")
)

from portfolio_analysis import (
    load_prices,
    analyze_portfolio
)

from optimizer import optimize_portfolio

from efficient_frontier import (
    calculate_efficient_frontier,
    generate_random_portfolios
)


DATA_PATH = (
    BASE_DIR / "data/processed/market_data.csv"
)

SAMPLE_PATH = (
    BASE_DIR / "data/sample/market_data.csv"
)

METHODS = {
    "equal_weight": "Equal Weight",
    "minimum_variance": "Minimum Variance",
    "maximum_sharpe": "Maximum Sharpe",
    "risk_parity": "Risk Parity"
}


# ----------------------------------------
# Common functions
# ----------------------------------------

@st.cache_data
def read_market_data(path, modified_time):

    return pd.read_csv(
        path,
        parse_dates=["date"]
    )


def get_market_data(key):

    source = st.radio(
        "Data Source",
        ["Historical Data", "Sample Data"],
        horizontal=True,
        key=f"{key}_source"
    )

    path = (
        DATA_PATH
        if source == "Historical Data"
        else SAMPLE_PATH
    )

    if not path.exists():

        st.error(f"Data file not found: {path}")
        st.stop()

    df = read_market_data(
        str(path),
        path.stat().st_mtime
    )

    if source == "Sample Data":
        st.warning("Synthetic sample data")

    return path, df


def select_conditions(df, key):

    tickers = sorted(
        df["ticker"].unique()
    )

    defaults = [
        t for t in
        ["AAPL", "NVDA", "SPY", "TLT"]
        if t in tickers
    ]

    selected = st.multiselect(
        "Select Assets",
        tickers,
        default=defaults or tickers[:4],
        key=f"{key}_tickers"
    )

    col1, col2 = st.columns(2)

    min_date = df["date"].min().date()
    max_date = df["date"].max().date()

    with col1:

        start = st.date_input(
            "Start Date",
            min_date,
            min_value=min_date,
            max_value=max_date,
            key=f"{key}_start"
        )

        capital = st.number_input(
            "Initial Capital (USD)",
            min_value=100.0,
            value=100000.0,
            step=1000.0,
            key=f"{key}_capital"
        )

    with col2:

        end = st.date_input(
            "End Date",
            max_date,
            min_value=min_date,
            max_value=max_date,
            key=f"{key}_end"
        )

        rf = st.number_input(
            "Risk-Free Rate (%)",
            value=2.0,
            step=0.25,
            key=f"{key}_rf"
        )

    return selected, start, end, capital, rf / 100


def download_csv(df, filename):

    st.download_button(
        label=f"Download {filename}",
        data=df.to_csv(index=True).encode("utf-8-sig"),
        file_name=filename,
        mime="text/csv"
    )


def show_metrics(summary):

    col1, col2, col3, col4 = st.columns(4)

    col1.metric(
        "Expected Return",
        f"{summary['expected_return']:.2%}"
    )

    col2.metric(
        "Annualized Volatility",
        f"{summary['annualized_volatility']:.2%}"
    )

    col3.metric(
        "Sharpe Ratio",
        f"{summary['sharpe_ratio']:.3f}"
    )

    col4.metric(
        "Maximum Drawdown",
        f"{summary['max_drawdown']:.2%}"
    )

    col1, col2, col3, col4 = st.columns(4)

    col1.metric(
        "Final Equity",
        f"${summary['final_equity']:,.2f}"
    )

    col2.metric(
        "Total Return",
        f"{summary['total_return']:.2%}"
    )

    col3.metric(
        "CAGR",
        f"{summary['cagr']:.2%}"
    )

    col4.metric(
        "Diversification Ratio",
        f"{summary['diversification_ratio']:.3f}"
    )


def show_correlation(matrix):

    st.subheader("Correlation Matrix")

    fig = px.imshow(
        matrix,
        text_auto=".2f",
        color_continuous_scale="RdBu_r",
        zmin=-1,
        zmax=1,
        aspect="auto"
    )

    st.plotly_chart(
        fig,
        use_container_width=True
    )


def show_contributions(contributions):

    df = contributions.copy()

    df["Investment Weight"] = (
        df["weight"] * 100
    )

    df["Risk Contribution"] = (
        df["risk_contribution_pct"] * 100
    )

    df["Return Contribution"] = (
        df["return_contribution"] * 100
    )

    df = df.reset_index()

    fig = px.bar(
        df,
        x="ticker",
        y=[
            "Investment Weight",
            "Risk Contribution"
        ],
        barmode="group",
        title="Investment Weight vs Risk Contribution"
    )

    fig.update_yaxes(title="%")

    st.plotly_chart(
        fig,
        use_container_width=True
    )

    fig = px.bar(
        df,
        x="ticker",
        y="Return Contribution",
        title="Annualized Return Contribution"
    )

    fig.update_yaxes(title="Percentage Points")

    st.plotly_chart(
        fig,
        use_container_width=True
    )

    st.dataframe(
        contributions.style.format("{:.4f}"),
        use_container_width=True
    )


def show_history(history):

    st.subheader("Portfolio Equity")

    fig = px.line(
        history.reset_index(),
        x="date",
        y="equity"
    )

    fig.update_yaxes(
        title="Portfolio Value (USD)"
    )

    st.plotly_chart(
        fig,
        use_container_width=True
    )

    st.subheader("Drawdown")

    df = history.reset_index().copy()

    df["drawdown_pct"] = (
        df["drawdown"] * 100
    )

    fig = px.area(
        df,
        x="date",
        y="drawdown_pct"
    )

    fig.update_yaxes(title="Drawdown (%)")

    st.plotly_chart(
        fig,
        use_container_width=True
    )


# ----------------------------------------
# Custom Portfolio Analysis
# ----------------------------------------

def render_portfolio_analysis():

    st.header("Portfolio Analysis")

    st.caption(
        "Analyze your own asset allocation."
    )

    path, df = get_market_data("pa")

    selected, start, end, capital, rf = (
        select_conditions(df, "pa")
    )

    if not selected:

        st.info("Select at least one asset.")
        return

    st.subheader("Portfolio Weights (%)")

    equal = 100.0 / len(selected)

    weights = {}

    columns = st.columns(3)

    for i, ticker in enumerate(selected):

        with columns[i % 3]:

            weight = st.number_input(
                ticker,
                min_value=0.0,
                max_value=100.0,
                value=equal,
                step=1.0,
                format="%.4f",
                key=f"pa_weight_{len(selected)}_{ticker}"
            )

            weights[ticker] = weight / 100

    total = sum(weights.values())

    st.write(
        f"Total Weight: {total:.4%}"
    )

    normalize = st.checkbox(
        "Normalize weights automatically",
        value=False,
        key="pa_normalize"
    )

    if normalize and total > 0:

        weights = {
            t: w / total
            for t, w in weights.items()
        }

        total = 1.0

    valid = (
        np.isclose(total, 1.0)
        and start < end
    )

    if not valid:

        st.warning(
            "Weights must sum to 100%, "
            "and start date must precede end date."
        )

    if st.button(
        "Run Portfolio Analysis",
        disabled=not valid,
        key="pa_run"
    ):

        st.session_state.pop("pa_result", None)

        try:

            prices = load_prices(
                path,
                selected,
                start,
                end
            )

            result = analyze_portfolio(
                prices,
                weights,
                risk_free_rate=rf,
                initial_cash=capital
            )

            st.session_state["pa_result"] = {
                "result": result,
                "source": path.name,
                "start": prices.index[0],
                "end": prices.index[-1]
            }

        except Exception as exc:

            st.error(str(exc))

    saved = st.session_state.get("pa_result")

    if saved is None:
        return

    result = saved["result"]

    st.caption(
        f"Last run: {saved['start'].date()} "
        f"to {saved['end'].date()}. "
        "Run again after changing inputs."
    )

    st.info(
        "Historical estimates; constant weights "
        "with daily rebalancing and no trading costs."
    )

    show_metrics(result["summary"])

    tab1, tab2, tab3, tab4 = st.tabs([
        "Allocation",
        "Correlation",
        "Performance",
        "Export"
    ])

    with tab1:

        allocation = (
            result["contributions"]
            .reset_index()
        )

        fig = px.pie(
            allocation,
            names="ticker",
            values="weight",
            hole=0.4,
            title="Portfolio Allocation"
        )

        st.plotly_chart(
            fig,
            use_container_width=True
        )

        show_contributions(
            result["contributions"]
        )

    with tab2:

        show_correlation(
            result["correlation"]
        )

        st.subheader("Annualized Covariance")

        st.dataframe(
            result["covariance"]
        )

    with tab3:

        show_history(result["history"])

    with tab4:

        download_csv(
            pd.DataFrame([result["summary"]]),
            "portfolio_summary.csv"
        )

        download_csv(
            result["contributions"],
            "asset_contributions.csv"
        )

        download_csv(
            result["correlation"],
            "correlation_matrix.csv"
        )

        download_csv(
            result["covariance"],
            "covariance_matrix.csv"
        )

        download_csv(
            result["history"],
            "portfolio_history.csv"
        )


# ----------------------------------------
# Portfolio Optimization
# ----------------------------------------

def render_portfolio_optimization():

    st.header("Portfolio Optimization")

    st.caption(
        "Mean-Variance Optimization "
        "and Risk-Based Allocation"
    )

    path, df = get_market_data("po")

    selected, start, end, capital, rf = (
        select_conditions(df, "po")
    )

    col1, col2 = st.columns(2)

    with col1:

        max_weight = st.slider(
            "Maximum Asset Weight (%)",
            min_value=10,
            max_value=100,
            value=100,
            step=5
        ) / 100

    with col2:

        samples = st.selectbox(
            "Random Portfolios",
            [500, 1000, 3000, 5000],
            index=2
        )

    methods = st.multiselect(
        "Optimization Models",
        list(METHODS),
        default=list(METHODS),
        format_func=lambda m: METHODS[m]
    )

    frontier_points = st.slider(
        "Efficient Frontier Points",
        min_value=10,
        max_value=100,
        value=50,
        step=10
    )

    valid = (
        len(selected) >= 2
        and len(selected) * max_weight >= 1 - 1e-10
        and start < end
        and len(methods) > 0
    )

    if not valid:

        st.warning(
            "Select at least two assets and one model. "
            "Check the date range and maximum weight."
        )

    if st.button(
        "Run Optimization",
        disabled=not valid,
        key="po_run"
    ):

        st.session_state.pop("po_result", None)

        try:

            prices = load_prices(
                path,
                selected,
                start,
                end
            )

            results = {}

            summaries = []
            allocations = []

            frontier = pd.DataFrame()
            frontier_error = None

            with st.spinner(
                "Calculating optimal portfolios..."
            ):

                for method in methods:

                    weights = optimize_portfolio(
                        prices,
                        method=method,
                        risk_free_rate=rf,
                        max_weight=max_weight
                    )

                    result = analyze_portfolio(
                        prices,
                        weights,
                        risk_free_rate=rf,
                        initial_cash=capital
                    )

                    results[method] = result

                    summaries.append({
                        "method": METHODS[method],
                        **result["summary"]
                    })

                    for ticker, weight in weights.items():

                        allocations.append({
                            "method": METHODS[method],
                            "ticker": ticker,
                            "weight": weight
                        })

                # If all weights are fixed by the cap,
                # the feasible set is a single portfolio.
                try:

                    if np.isclose(
                        len(selected) * max_weight,
                        1.0,
                        atol=1e-12,
                        rtol=0
                    ):

                        w = {
                            t: 1 / len(selected)
                            for t in selected
                        }

                        s = analyze_portfolio(
                            prices, w, rf, capital
                        )["summary"]

                        frontier = pd.DataFrame([{
                            "expected_return":
                                s["expected_return"],
                            "volatility":
                                s["annualized_volatility"],
                            "sharpe_ratio":
                                s["sharpe_ratio"]
                        }])

                    else:

                        frontier = (
                            calculate_efficient_frontier(
                                prices,
                                risk_free_rate=rf,
                                max_weight=max_weight,
                                points=frontier_points
                            )
                        )

                except (ValueError, RuntimeError) as exc:

                    frontier_error = str(exc)

                random_df = generate_random_portfolios(
                    prices,
                    risk_free_rate=rf,
                    max_weight=max_weight,
                    samples=samples
                )

            st.session_state["po_result"] = {
                "results": results,
                "summary": pd.DataFrame(summaries),
                "allocations": pd.DataFrame(allocations),
                "frontier": frontier,
                "frontier_error": frontier_error,
                "random": random_df,
                "start": prices.index[0],
                "end": prices.index[-1],
                "max_weight": max_weight
            }

        except Exception as exc:

            st.error(str(exc))

    saved = st.session_state.get("po_result")

    if saved is None:
        return

    st.caption(
        f"Last run: {saved['start'].date()} "
        f"to {saved['end'].date()} | "
        f"Weight Cap: {saved['max_weight']:.0%}. "
        "Run again after changing inputs."
    )

    st.warning(
        "In-sample optimization. The same data "
        "is used to estimate and evaluate weights. "
        "This is not an out-of-sample backtest."
    )

    results = saved["results"]
    summary = saved["summary"]
    allocations = saved["allocations"]
    frontier = saved["frontier"]
    random_df = saved["random"]

    display = summary[[
        "method",
        "expected_return",
        "annualized_volatility",
        "sharpe_ratio",
        "cagr",
        "max_drawdown"
    ]].copy()

    st.subheader("Model Comparison")

    st.dataframe(
        display.style.format({
            "expected_return": "{:.2%}",
            "annualized_volatility": "{:.2%}",
            "sharpe_ratio": "{:.3f}",
            "cagr": "{:.2%}",
            "max_drawdown": "{:.2%}"
        }),
        use_container_width=True
    )

    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "Efficient Frontier",
        "Allocation",
        "Risk Contribution",
        "Performance",
        "Export"
    ])

    with tab1:

        fig = go.Figure()

        fig.add_trace(go.Scatter(
            x=random_df["volatility"] * 100,
            y=random_df["expected_return"] * 100,
            mode="markers",
            name="Random Portfolios",
            marker=dict(
                size=5,
                opacity=0.45,
                color=random_df["sharpe_ratio"],
                colorscale="Viridis",
                showscale=True,
                colorbar=dict(
                    title="Sharpe"
                )
            )
        ))

        if not frontier.empty:

            fig.add_trace(go.Scatter(
                x=frontier["volatility"] * 100,
                y=frontier["expected_return"] * 100,
                mode="lines+markers",
                name="Efficient Frontier",
                line=dict(width=3)
            ))

        else:

            st.warning(
                "Efficient Frontier unavailable: "
                + str(saved["frontier_error"])
            )

        for _, row in summary.iterrows():

            fig.add_trace(go.Scatter(
                x=[
                    row["annualized_volatility"] * 100
                ],
                y=[
                    row["expected_return"] * 100
                ],
                mode="markers",
                name=row["method"],
                marker=dict(
                    size=14,
                    symbol="diamond"
                )
            ))

        fig.update_layout(
            xaxis_title="Annualized Volatility (%)",
            yaxis_title="Expected Return (%)",
            height=650
        )

        st.plotly_chart(
            fig,
            use_container_width=True
        )

    with tab2:

        df_weights = allocations.copy()

        df_weights["weight_pct"] = (
            df_weights["weight"] * 100
        )

        fig = px.bar(
            df_weights,
            x="method",
            y="weight_pct",
            color="ticker",
            barmode="stack",
            title="Optimal Asset Allocation"
        )

        fig.update_yaxes(title="Weight (%)")

        st.plotly_chart(
            fig,
            use_container_width=True
        )

        weights_table = allocations.pivot(
            index="ticker",
            columns="method",
            values="weight"
        )

        st.dataframe(
            weights_table.style.format("{:.2%}"),
            use_container_width=True
        )

    with tab3:

        method = st.selectbox(
            "Select Model",
            list(results),
            format_func=lambda m: METHODS[m],
            key="po_risk_method"
        )

        show_metrics(
            results[method]["summary"]
        )

        show_contributions(
            results[method]["contributions"]
        )

        show_correlation(
            results[method]["correlation"]
        )

        st.subheader("Annualized Covariance")

        st.dataframe(
            results[method]["covariance"]
        )

    with tab4:

        histories = []

        for method, result in results.items():

            history = (
                result["history"]
                .reset_index()
                .copy()
            )

            history["method"] = METHODS[method]

            histories.append(history)

        history_df = pd.concat(
            histories,
            ignore_index=True
        )

        fig = px.line(
            history_df,
            x="date",
            y="equity",
            color="method",
            title="Portfolio Equity Comparison"
        )

        fig.update_yaxes(
            title="Portfolio Value (USD)"
        )

        st.plotly_chart(
            fig,
            use_container_width=True
        )

        history_df["drawdown_pct"] = (
            history_df["drawdown"] * 100
        )

        fig = px.line(
            history_df,
            x="date",
            y="drawdown_pct",
            color="method",
            title="Drawdown Comparison"
        )

        fig.update_yaxes(title="Drawdown (%)")

        st.plotly_chart(
            fig,
            use_container_width=True
        )

    with tab5:

        download_csv(
            summary,
            "optimization_summary.csv"
        )

        download_csv(
            allocations,
            "optimal_weights.csv"
        )

        download_csv(
            frontier,
            "efficient_frontier.csv"
        )

        download_csv(
            random_df,
            "random_portfolios.csv"
        )

        all_risk = []
        all_history = []

        for method, result in results.items():

            risk = result["contributions"].reset_index()
            risk["method"] = METHODS[method]
            all_risk.append(risk)

            history = result["history"].reset_index()
            history["method"] = METHODS[method]
            all_history.append(history)

        download_csv(
            pd.concat(all_risk, ignore_index=True),
            "risk_contributions.csv"
        )

        download_csv(
            pd.concat(all_history, ignore_index=True),
            "portfolio_history.csv"
        )
