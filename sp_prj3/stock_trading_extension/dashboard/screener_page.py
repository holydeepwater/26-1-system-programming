
import sys
import json
from pathlib import Path

import pandas as pd
import streamlit as st
import plotly.express as px
import plotly.graph_objects as go

from plotly.subplots import make_subplots


BASE_DIR = Path(__file__).resolve().parents[1]

sys.path.insert(
    0, str(BASE_DIR / "strategies")
)

from indicators import calculate_indicators

from screener import (
    INDICATORS,
    OPERATORS,
    BOOLEAN_FIELDS,
    get_snapshot,
    screen_stocks
)


DATA_PATH = (
    BASE_DIR / "data/processed/market_data.csv"
)

SAMPLE_PATH = (
    BASE_DIR / "data/sample/market_data.csv"
)


DISPLAY_COLUMNS = [
    "close",
    "return_5",
    "return_20",
    "return_60",
    "return_120",
    "rsi_14",
    "volatility_20",
    "volume_ratio_20",
    "sma_gap_20",
    "drawdown"
]


PRESETS = {
    "직접 설정": [],
    "상승 추세": [
        {
            "field": "sma_gap_20",
            "operator": ">",
            "value": 0
        },
        {
            "field": "return_60",
            "operator": ">",
            "value": 5
        }
    ],
    "과매도 종목": [
        {
            "field": "rsi_14",
            "operator": "<=",
            "value": 30
        }
    ],
    "거래량 증가": [
        {
            "field": "volume_ratio_20",
            "operator": ">=",
            "value": 1.5
        }
    ],
    "저변동성": [
        {
            "field": "volatility_20",
            "operator": "<=",
            "value": 20
        }
    ],
    "신고가 돌파": [
        {
            "field": "breakout_60",
            "operator": "==",
            "value": 1
        }
    ],
    "모멘텀 + 과열 제외": [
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
}


@st.cache_data
def load_indicators(path, modified_time):

    df = pd.read_csv(
        path,
        parse_dates=["date"]
    )

    return calculate_indicators(df)


def format_field(field):

    return INDICATORS[field][0]


def format_condition(condition):

    field = condition["field"]

    label = format_field(field)

    value = condition["value"]
    op = condition["operator"]

    if field in BOOLEAN_FIELDS:

        value = "발생" if value == 1 else "미발생"

    return f"{label} {op} {value}"


def show_stock_chart(df, ticker, as_of):

    history = df[
        (df["ticker"] == ticker)
        & (df["date"] <= pd.Timestamp(as_of))
    ].sort_values("date").tail(252)

    if history.empty:
        return

    fig = make_subplots(
        rows=3,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.04,
        row_heights=[0.6, 0.2, 0.2],
        subplot_titles=[
            "수정주가 및 이동평균",
            "거래량",
            "RSI"
        ]
    )

    fig.add_trace(
        go.Scatter(
            x=history["date"],
            y=history["adj_close"],
            name="수정 종가",
            line=dict(width=2)
        ),
        row=1, col=1
    )

    for period in [20, 60, 200]:

        fig.add_trace(
            go.Scatter(
                x=history["date"],
                y=history[f"sma_{period}"],
                name=f"SMA {period}"
            ),
            row=1, col=1
        )

    fig.add_trace(
        go.Bar(
            x=history["date"],
            y=history["volume"],
            name="거래량"
        ),
        row=2, col=1
    )

    fig.add_trace(
        go.Scatter(
            x=history["date"],
            y=history["rsi_14"],
            name="RSI"
        ),
        row=3, col=1
    )

    fig.add_hline(
        y=70,
        line_dash="dash",
        line_color="red",
        row=3, col=1
    )

    fig.add_hline(
        y=30,
        line_dash="dash",
        line_color="green",
        row=3, col=1
    )

    fig.update_yaxes(
        range=[0, 100],
        row=3, col=1
    )

    fig.update_layout(
        height=750,
        title=ticker,
        hovermode="x unified"
    )

    st.plotly_chart(
        fig,
        use_container_width=True
    )


def render_screener():

    st.header("종목 검색")

    st.caption(
        "원하는 투자 조건을 설정하고 "
        "조건에 맞는 종목을 찾아보세요."
    )

    source = st.radio(
        "데이터",
        ["Historical Data", "Sample Data"],
        format_func=lambda x: {"Historical Data":"과거 데이터","Sample Data":"가상 데이터"}[x],
        horizontal=True,
        key="sc_source"
    )

    path = (
        DATA_PATH
        if source == "Historical Data"
        else SAMPLE_PATH
    )

    if not path.exists():

        st.error(f"데이터 파일 없음: {path}")
        return

    try:

        df = load_indicators(
            str(path),
            path.stat().st_mtime_ns
        )

    except Exception as exc:

        st.error(str(exc))
        return

    if source == "Sample Data":

        st.warning("가상의 테스트용 데이터입니다.")

    available = sorted(
        df["ticker"].unique()
    )

    min_date = df["date"].min().date()
    max_date = df["date"].max().date()

    st.caption(
        f"데이터 범위: {min_date} ~ {max_date}"
    )

    # Investment universe
    col1, col2 = st.columns(2)

    with col1:

        universe = st.multiselect(
            "투자 대상 종목",
            available,
            default=available,
            key="sc_universe"
        )

    with col2:

        as_of = st.date_input(
            "분석 기준일",
            value=max_date,
            min_value=min_date,
            max_value=max_date,
            key=f"sc_date_{source}"
        )

    # Preset strategies
    st.subheader("1. 투자 조건 설정")

    preset = st.selectbox(
        "투자 아이디어 예시",
        list(PRESETS),
        key="sc_preset"
    )

    if "sc_conditions" not in st.session_state:

        st.session_state["sc_conditions"] = []

    if st.button("예시 조건 불러오기"):

        st.session_state["sc_conditions"] = [
            dict(c) for c in PRESETS[preset]
        ]

    editor, active = st.columns([3,2])
    with editor:
        col1, col2, col3 = st.columns(3)
    
        with col1:
    
            field = st.selectbox(
                "투자 지표",
                list(INDICATORS),
                format_func=format_field,
                key="sc_field"
            )
    
        with col2:
    
            allowed_ops = (
                ["==", "!="]
                if field in BOOLEAN_FIELDS
                else list(OPERATORS)
            )
    
            op = st.selectbox(
                "비교 조건",
                allowed_ops,
                key=f"sc_operator_{field}"
            )
    
        with col3:
    
            if field in BOOLEAN_FIELDS:
    
                value = st.selectbox(
                    "신호",
                    [1, 0],
                    format_func=lambda x: (
                        "발생" if x == 1 else "미발생"
                    ),
                    key=f"sc_value_{field}"
                )
    
            else:
    
                value = st.number_input(
                    "기준값",
                    value=0.0,
                    step=0.1,
                    key=f"sc_value_{field}"
                )
    
        if st.button("조건 추가"):
    
            st.session_state["sc_conditions"].append({
                "field": field,
                "operator": op,
                "value": value
            })
    with active:
        with st.container(border=True):
            st.markdown("**추가한 조건**")
            conditions = st.session_state["sc_conditions"]
        
            if conditions:
        
                for i, condition in enumerate(conditions):
        
                    c1, c2 = st.columns([5, 1])
        
                    c1.write(
                        f"{i + 1}. "
                        + format_condition(condition)
                    )
        
                    if c2.button(
                        "삭제",
                        key=f"sc_delete_{i}"
                    ):
        
                        conditions.pop(i)
                        st.rerun()
        
            else:
        
                st.info(
                    "조건이 없으면 전체 투자 대상에서 검색합니다."
                )
        
            if st.button("모든 조건 초기화"):
        
                st.session_state["sc_conditions"] = []
                st.rerun()

    logic = st.radio(
        "조건 결합 방식",
        ["AND", "OR"],
        format_func=lambda x: (
            "모든 조건 충족 (AND)"
            if x == "AND"
            else "하나 이상의 조건 충족 (OR)"
        ),
        horizontal=True,
        key="sc_logic"
    )

    # Ranking
    st.subheader("2. 종목 순위 설정")

    c1, c2, c3 = st.columns(3)

    with c1:

        sort_by = st.selectbox(
            "정렬 기준",
            list(INDICATORS),
            index=list(INDICATORS).index(
                "return_60"
            ),
            format_func=format_field,
            key="sc_sort"
        )

    with c2:

        ascending = st.radio(
            "정렬 방향",
            [False, True],
            format_func=lambda x: (
                "낮은 값 우선"
                if x else "높은 값 우선"
            ),
            key="sc_ascending"
        )

    with c3:

        top_n = st.number_input(
            "최대 검색 종목 수",
            min_value=1,
            max_value=len(available),
            value=min(10, len(available)),
            key="sc_top_n"
        )

    # Strategy-compatible configuration
    config = {
        "schema_version": 1,
        "universe": universe,
        "conditions": conditions,
        "logic": logic,
        "sort_by": sort_by,
        "ascending": ascending,
        "top_n": int(top_n)
    }

    if not universe:

        st.warning("투자 대상 종목을 선택하세요.")
        return

    from copy import deepcopy
    st.session_state["screener_config"] = deepcopy(config)

    def use_conditions():
        from strategy_builder import create_strategy
        from research_page import activate, navigate
        strategy = create_strategy(universe)
        strategy.update(entry_conditions=deepcopy(conditions), entry_logic=logic,
                        sort_by=sort_by, ascending=ascending,
                        max_positions=min(int(top_n),len(universe)))
        activate(strategy, source, edit=True)
        navigate("builder")

    st.button("이 조건으로 전략 만들기", type="primary", on_click=use_conditions,
              use_container_width=True)

    try:

        snapshot = get_snapshot(
            df, as_of, universe
        )

        result = screen_stocks(
            df,
            as_of=as_of,
            conditions=conditions,
            logic=logic,
            universe=universe,
            sort_by=sort_by,
            ascending=ascending,
            top_n=int(top_n)
        )

    except (ValueError, KeyError) as exc:

        st.error(str(exc))
        return

    # Results
    st.subheader("3. 검색 결과")

    col1, col2, col3 = st.columns(3)

    col1.metric(
        "선택 종목",
        len(universe)
    )

    col2.metric(
        "데이터 존재 종목",
        len(snapshot)
    )

    col3.metric(
        "최종 검색 결과",
        len(result)
    )

    if not snapshot.empty:

        actual_date = snapshot["date"].max()

        st.caption(
            f"실제 검색 기준일: {actual_date.date()}"
        )

    if len(snapshot) < len(universe):

        st.warning(
            "기준일 데이터가 없는 종목은 제외됩니다."
        )

    if not result.empty:

        extra_fields = [
            c["field"] for c in conditions
        ]

        fields = list(dict.fromkeys(
            DISPLAY_COLUMNS
            + extra_fields
            + [sort_by]
        ))

        fields = [
            f for f in fields
            if f in result.columns
        ]

        display = result[
            ["ticker"] + fields
        ].copy()

        for field in fields:

            scale = INDICATORS[field][1]

            if scale != 1:

                display[field] *= scale

        display = display.rename(
            columns={
                field: format_field(field)
                for field in fields
            }
        )

        display = display.rename(
            columns={"ticker": "종목"}
        )

        st.dataframe(
            display.round(2),
            use_container_width=True,
            hide_index=True
        )

        chart_df = result[
            ["ticker", sort_by]
        ].copy()

        chart_df[sort_by] = (
            chart_df[sort_by].astype(float)
            * INDICATORS[sort_by][1]
        )

        fig = px.bar(
            chart_df,
            x="ticker",
            y=sort_by,
            labels={
                sort_by: format_field(sort_by)
            },
            title="종목별 지표 비교"
        )

        st.plotly_chart(
            fig,
            use_container_width=True
        )

        st.subheader("4. 종목 상세 분석")

        ticker = st.selectbox(
            "상세 분석 종목",
            result["ticker"].tolist(),
            key="sc_detail"
        )

        show_stock_chart(
            df, ticker, as_of
        )

        st.download_button(
            "검색 결과 CSV 다운로드",
            result.to_csv(
                index=False
            ).encode("utf-8-sig"),
            file_name="screener_results.csv",
            mime="text/csv"
        )

    else:

        st.warning(
            "조건을 충족하고 정렬 가능한 "
            "종목이 없습니다."
        )

    st.download_button(
        "투자 조건 JSON 다운로드",
        json.dumps(
            config,
            ensure_ascii=False,
            indent=2
        ),
        file_name="screener_config.json",
        mime="application/json"
    )

    st.caption(
        "검색 결과는 설정한 조건을 충족하는 "
        "종목이며 매수 추천을 의미하지 않습니다."
    )
