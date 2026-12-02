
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
from research_page import render_custom_research, render_parameter_search, render_library
from paper_page import render_paper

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
    "buy_hold": "매수 후 보유",
    "equal_weight": "동일 비중",
    "momentum": "모멘텀",
    "60_40": "주식·채권 60/40",
    "benchmark": "SPY 비교 지수"
}


STRATEGY_COLORS = {
    "매수 후 보유": "#64748b",
    "동일 비중": "#0891b2",
    "모멘텀": "#2563eb",
    "주식·채권 60/40": "#16a34a",
    "SPY 비교 지수": "#d97706"
}


def load_csv(path):

    if not path.exists():

        st.error(f"파일 없음: {path.name}")

        st.info(
            "먼저 데이터 수집, 백테스트 또는 분석 스크립트를 실행하세요."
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

    st.header("시장 현황")

    source = st.radio(
        "데이터",
        ["과거 데이터", "가상 데이터"],
        horizontal=True
    )

    folder = (
        "processed"
        if source == "과거 데이터"
        else "sample"
    )

    df = load_csv(
        DATA_DIR / folder / "market_data.csv"
    )

    if source == "가상 데이터":
        st.warning("가상 테스트 데이터입니다.")

    tickers = sorted(df["ticker"].unique())

    ticker = st.selectbox("종목 선택", tickers)

    asset = df[
        df["ticker"] == ticker
    ].sort_values("date")

    min_date = asset["date"].min().date()
    max_date = asset["date"].max().date()

    date_range = st.date_input(
        "분석 기간",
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
        st.warning("해당 기간 데이터가 없습니다.")
        return

    latest = asset.iloc[-1]

    first_price = asset.iloc[0]["adj_close"]
    last_price = latest["adj_close"]

    period_return = last_price / first_price - 1

    c1, c2, c3, c4 = st.columns(4)

    c1.metric(
        "최근 종가",
        f"${latest['close']:,.2f}"
    )

    c2.metric(
        "기간 수익률",
        f"{period_return:.2%}"
    )

    c3.metric(
        "일평균 거래량",
        f"{asset['volume'].mean():,.0f}"
    )

    c4.metric(
        "거래일 수",
        len(asset)
    )

    st.caption(
        f"마지막 관측일: {latest['date'].date()}"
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
            name="거래량",
            marker_color="#64748b"
        ),
        row=2,
        col=1
    )

    fig.update_layout(
        title=f"{ticker} 가격 및 거래량",
        height=600,
        xaxis_rangeslider_visible=False
    )

    fig.update_yaxes(
        title_text="USD",
        row=1, col=1
    )

    display_chart(fig)

    st.subheader("수정 종가")

    fig = px.line(
        asset,
        x="date",
        y="adj_close",
        labels={
            "date": "Date",
            "adj_close": "수정주가 ($)"
        }
    )

    display_chart(fig)

    st.subheader("과거 데이터")

    st.dataframe(
        asset.sort_values(
            "date", ascending=False
        ),
        hide_index=True,
        use_container_width=True
    )

def strategy_performance():

    st.header("기본 전략 비교")

    history = load_csv(
        DATA_DIR / "backtest"
        / "portfolio_history.csv"
    )

    summary = load_csv(
        DATA_DIR / "backtest"
        / "strategy_summary.csv"
    )

    st.caption(
        f"백테스트 기간: "
        f"{history['date'].min().date()} ~ "
        f"{history['date'].max().date()}"
    )

    strategies = sorted(
        history["strategy"].unique()
    )

    selected = st.multiselect(
        "비교할 전략",
        strategies,
        default=strategies
    )

    if not selected:
        st.warning("하나 이상의 전략을 선택하세요.")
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
        "최고 수익 전략",
        best["strategy"]
    )

    c2.metric(
        "최종 평가금액",
        f"${best['final_equity']:,.2f}"
    )

    c3.metric(
        "누적 수익률",
        f"{best['total_return']:.2%}"
    )

    st.subheader("누적 수익률")

    fig = px.line(
        filtered,
        x="date",
        y="cumulative_return",
        color="strategy",
        color_discrete_map=STRATEGY_COLORS,
        labels={
            "date": "Date",
            "cumulative_return": "수익률"
        }
    )

    fig.update_yaxes(tickformat=".0%")

    display_chart(fig)

    st.subheader("자산 평가금액")

    fig = px.line(
        filtered,
        x="date",
        y="equity",
        color="strategy",
        color_discrete_map=STRATEGY_COLORS
    )

    fig.update_yaxes(tickprefix="$")

    display_chart(fig)

    st.subheader("거래비용")

    fig = px.bar(
        selected_summary,
        x="strategy",
        y="total_cost",
        color="strategy",
        color_discrete_map=STRATEGY_COLORS
    )

    display_chart(fig)

    st.subheader("전략 요약")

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
        "백테스트 결과 다운로드",
        filtered.to_csv(index=False),
        file_name="portfolio_history.csv",
        mime="text/csv"
    )

def risk_analytics():

    st.header("위험 및 성과 분석")

    metrics = load_csv(
        DATA_DIR / "analytics"
        / "performance_metrics.csv"
    )

    drawdown = load_csv(
        DATA_DIR / "analytics"
        / "drawdown_history.csv"
    )

    strategy = st.selectbox(
        "전략 선택",
        metrics["strategy"].tolist()
    )

    row = metrics[
        metrics["strategy"] == strategy
    ].iloc[0]

    c1, c2, c3, c4 = st.columns(4)

    c1.metric(
        "연환산 수익률",
        f"{row['cagr']:.2%}"
    )

    c2.metric(
        "연환산 변동성",
        f"{row['annualized_volatility']:.2%}"
    )

    c3.metric(
        "샤프 비율",
        f"{row['sharpe_ratio']:.3f}"
    )

    c4.metric(
        "최대 낙폭",
        f"{row['max_drawdown']:.2%}"
    )

    c5, c6, c7, c8 = st.columns(4)

    c5.metric(
        "소르티노 비율",
        f"{row['sortino_ratio']:.3f}"
    )

    c6.metric(
        "알파",
        f"{row['alpha']:.2%}"
    )

    c7.metric(
        "베타",
        f"{row['beta']:.3f}"
    )

    c8.metric(
        "정보 비율",
        f"{row['information_ratio']:.3f}"
    )

    st.subheader("위험 대비 수익 비교")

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
            "annualized_volatility": "연환산 위험",
            "cagr": "연환산 수익률"
        }
    )

    fig.update_traces(
        marker=dict(size=14),
        textposition="top center"
    )

    fig.update_xaxes(tickformat=".0%")
    fig.update_yaxes(tickformat=".0%")

    display_chart(fig)

    st.subheader("최대 낙폭 비교")

    fig = px.line(
        drawdown,
        x="date",
        y="drawdown",
        color="strategy",
        color_discrete_map=STRATEGY_COLORS
    )

    fig.update_yaxes(tickformat=".0%")

    display_chart(fig)

    st.subheader(f"{strategy} 낙폭")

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

    st.subheader("샤프 비율 비교")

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

    st.subheader("성과 지표")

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
        "성과 지표 다운로드",
        metrics.to_csv(index=False),
        file_name="performance_metrics.csv",
        mime="text/csv"
    )

def trading_terminal():

    st.header("수동 모의 거래")

    st.warning(
        "로컬 모의 거래 전용입니다. 가격 및 예수금 단위는 미국 센트입니다."
    )

    port = st.number_input(
        "서버 포트",
        min_value=1024,
        max_value=65535,
        value=8081,
        step=1
    )

    username = st.text_input(
        "계좌 ID",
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

        if st.button("계좌 등록"):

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
                st.error("계좌 ID 형식 오류")

    with c2:

        if st.button("연결 확인"):

            st.code(
                request(
                    "market status",
                    login=False
                )
            )

    st.divider()

    st.subheader("계좌 정보")

    c1, c2, c3, c4 = st.columns(4)

    commands = [
        ("예수금", "balance"),
        ("보유 종목", "portfolio"),
        ("주문", "orders"),
        ("거래 이력", "history")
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

    st.subheader("시장 정보")

    stock_id = st.number_input(
        "종목 ID",
        min_value=1,
        max_value=10,
        value=1,
        step=1
    )

    c1, c2 = st.columns(2)

    if c1.button("현재가"):

        st.session_state["market_response"] = (
            request("show", login=False)
        )

    if c2.button("호가창"):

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

    st.subheader("입출금")

    with st.form("cash_form"):

        action = st.selectbox(
            "작업",
            ["deposit", "withdraw"], format_func=lambda x: {"deposit":"입금","withdraw":"출금"}[x]
        )

        cash = st.number_input(
            "금액 (미국 센트)",
            min_value=1,
            value=10000000,
            step=100
        )

        submitted = st.form_submit_button(
            "입출금 실행"
        )

        if submitted:

            st.code(
                request(f"{action} {cash}")
            )

    st.divider()

    st.subheader("주문 입력")

    with st.form("trade_form"):

        side = st.selectbox(
            "주문 유형",
            [
                "buy",
                "sell",
                "limitbuy",
                "limitsell"
            ], format_func=lambda x: {"buy":"즉시 매수","sell":"즉시 매도","limitbuy":"지정가 매수","limitsell":"지정가 매도"}[x]
        )

        order_stock = st.number_input(
            "주문 종목 ID",
            min_value=1,
            max_value=10,
            value=1,
            step=1
        )

        quantity = st.number_input(
            "수량",
            min_value=1,
            max_value=1000000,
            value=1,
            step=1
        )

        price = st.number_input(
            "지정가 (미국 센트)",
            min_value=1,
            max_value=2147483647,
            value=10000,
            step=1
        )

        st.caption(
            "시장가 모의 주문에는 지정가가 적용되지 않습니다."
        )

        submitted = st.form_submit_button(
            "주문 실행"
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

    st.subheader("주문 취소")

    with st.form("cancel_form"):

        order_id = st.text_input("주문 ID")

        submitted = st.form_submit_button(
            "주문 취소"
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
                st.error("주문 ID 오류")

def main():
    pages = {
        "시장 탐색": {"market": ("시장 현황", market_overview), "screener": ("종목 검색", render_screener)},
        "전략 설계": {"builder": ("전략 만들기", render_strategy_builder), "library": ("전략 보관함", render_library)},
        "성과 검증": {"backtest": ("내 전략 검증", render_custom_research), "optimize": ("파라미터 최적화", render_parameter_search),
                     "baseline": ("기본 전략 비교", strategy_performance), "validation": ("자산배분 표본 외 검증", render_validation),
                     "risk": ("기본 전략 위험 분석", risk_analytics)},
        "자산배분": {"portfolio": ("포트폴리오 분석", render_portfolio_analysis), "allocation": ("비중 최적화", render_portfolio_optimization)},
        "모의 투자": {"paper": ("전략 모의 투자", render_paper), "terminal": ("수동 거래", trading_terminal)}
    }
    target = st.session_state.pop("next_page", None)
    if target:
        for group, children in pages.items():
            if target in children:
                st.session_state["nav_group"] = group
                st.session_state["nav_page_"+group] = target
                break
    with st.sidebar:
        st.markdown("## QUANT LAB")
        st.caption("투자 전략 연구 및 모의 운용")
        group = st.radio("투자 과정", list(pages), key="nav_group")
        choices = pages[group]
        page = st.radio("기능", list(choices), format_func=lambda k: choices[k][0],
                        key="nav_page_"+group)
        st.divider()
        current = st.session_state.get("current_strategy")
        st.caption("현재 선택 전략")
        st.write(current["name"] if current else "선택되지 않음")
        st.caption("미국 주식 · ETF / USD / 모의 거래 전용")
    if page != "paper":
        st.session_state["paper_armed"] = False
    st.caption("퀀트 투자 연구실  /  " + group + "  /  " + choices[page][0])
    choices[page][1]()


if __name__ == "__main__":
    main()
