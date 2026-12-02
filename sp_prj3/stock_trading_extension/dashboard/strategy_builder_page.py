
import sys
import json
from pathlib import Path

import pandas as pd
import streamlit as st

from copy import deepcopy


BASE_DIR = Path(__file__).resolve().parents[1]

sys.path.insert(
    0, str(BASE_DIR / "strategies")
)

from screener import (
    INDICATORS,
    OPERATORS,
    BOOLEAN_FIELDS
)

from strategy_builder import (
    ALLOCATION_METHODS,
    REBALANCING_OPTIONS,
    create_strategy,
    validate_strategy,
    select_candidates,
    allocation_budget,
    strategy_to_json,
    strategy_from_json
)

from screener_page import load_indicators


DATA_PATH = (
    BASE_DIR / "data/processed/market_data.csv"
)

SAMPLE_PATH = (
    BASE_DIR / "data/sample/market_data.csv"
)


def format_field(field):

    return INDICATORS[field][0]


def format_condition(condition):

    field = condition["field"]
    value = condition["value"]

    if field in BOOLEAN_FIELDS:

        value = "True" if value == 1 else "False"

    return (
        f"{format_field(field)} "
        f"{condition['operator']} "
        f"{value}"
    )


def condition_editor(title, state_key, prefix):

    st.subheader(title)

    editor, summary = st.columns([3, 2])
    with editor:
        c1, c2, c3 = st.columns(3)
    
        with c1:
    
            field = st.selectbox(
                "Indicator",
                list(INDICATORS),
                format_func=format_field,
                key=f"{prefix}_field"
            )
    
        with c2:
    
            allowed = (
                ["==", "!="]
                if field in BOOLEAN_FIELDS
                else list(OPERATORS)
            )
    
            op = st.selectbox(
                "Operator",
                allowed,
                key=f"{prefix}_operator_{field}"
            )
    
        with c3:
    
            if field in BOOLEAN_FIELDS:
    
                value = st.selectbox(
                    "Value",
                    [1, 0],
                    format_func=lambda x: (
                        "True" if x == 1 else "False"
                    ),
                    key=f"{prefix}_value_{field}"
                )
    
            else:
    
                value = st.number_input(
                    "Threshold",
                    value=0.0,
                    step=0.1,
                    key=f"{prefix}_value_{field}"
                )
    
        if st.button(
            "Add Condition",
            key=f"{prefix}_add"
        ):
    
            st.session_state[state_key].append({
                "field": field,
                "operator": op,
                "value": value
            })
    with summary:
        with st.container(border=True):
            st.markdown("**Active conditions**")
            conditions = st.session_state[state_key]
        
            if not conditions:
        
                st.caption("No conditions defined.")
        
            for i, condition in enumerate(conditions):
        
                left, right = st.columns([5, 1])
        
                left.write(
                    f"{i + 1}. "
                    + format_condition(condition)
                )
        
                if right.button(
                    "Remove",
                    key=f"{prefix}_remove_{i}"
                ):
        
                    conditions.pop(i)
                    st.rerun()
        
            if st.button(
                "Clear Conditions",
                key=f"{prefix}_clear"
            ):
        
                st.session_state[state_key] = []
                st.rerun()

    return deepcopy(
        st.session_state[state_key]
    )


def import_configuration(raw, available):

    data = json.loads(raw)

    # Full strategy configuration
    if "entry_conditions" in data:

        config = strategy_from_json(raw)

    # Stock Screener configuration
    else:

        config = create_strategy(
            data.get("universe", available)
        )

        config["entry_conditions"] = data.get(
            "conditions", []
        )

        config["entry_logic"] = data.get(
            "logic", "AND"
        )

        config["sort_by"] = data.get(
            "sort_by", "return_60"
        )

        config["ascending"] = data.get(
            "ascending", False
        )

        config["max_positions"] = min(
            int(data.get("top_n", 3)),
            len(config["universe"])
        )

        validate_strategy(config)

    missing = set(config["universe"]) - set(available)

    if missing:

        raise ValueError(
            f"Unavailable assets: {sorted(missing)}"
        )

    return config


def render_strategy_builder():

    st.header("Strategy Builder")

    st.caption(
        "Define entry, exit, allocation "
        "and risk management rules."
    )

    source = st.radio(
        "Data Source",
        ["Historical Data", "Sample Data"],
        horizontal=True,
        key="sb_source"
    )

    path = (
        DATA_PATH
        if source == "Historical Data"
        else SAMPLE_PATH
    )

    if not path.exists():

        st.error(f"Data not found: {path}")
        return

    try:

        df = load_indicators(
            str(path),
            path.stat().st_mtime_ns
        )

    except Exception as exc:

        st.error(str(exc))
        return

    available = sorted(
        df["ticker"].unique()
    )

    if not available:

        st.error("No assets available.")
        return

    if source == "Sample Data":

        st.warning("Synthetic sample data.")

    if "sb_template" not in st.session_state:

        st.session_state["sb_template"] = (
            create_strategy(available)
        )

        st.session_state["sb_template"][
            "max_positions"
        ] = min(3, len(available))

    if "sb_revision" not in st.session_state:
        st.session_state["sb_revision"] = 0

    template = st.session_state["sb_template"]

    # Import / Export configuration
    with st.expander("Import Strategy"):

        if st.button("Use Current Screener Conditions"):

            universe = st.session_state.get(
                "sc_universe", available
            )

            if not universe:

                st.warning(
                    "Select assets in Stock Screener."
                )

            else:

                try:

                    imported = create_strategy(universe)

                    imported["entry_conditions"] = (
                        deepcopy(
                            st.session_state.get(
                                "sc_conditions", []
                            )
                        )
                    )

                    imported["entry_logic"] = (
                        st.session_state.get(
                            "sc_logic", "AND"
                        )
                    )

                    imported["sort_by"] = (
                        st.session_state.get(
                            "sc_sort", "return_60"
                        )
                    )

                    imported["ascending"] = (
                        st.session_state.get(
                            "sc_ascending", False
                        )
                    )

                    imported["max_positions"] = min(
                        int(st.session_state.get(
                            "sc_top_n", 3
                        )),
                        len(universe)
                    )

                    imported = import_configuration(
                        strategy_to_json(imported),
                        available
                    )

                    st.session_state["sb_template"] = imported
                    st.session_state["sb_revision"] += 1
                    st.rerun()

                except Exception as exc:

                    st.error(str(exc))

        uploaded = st.file_uploader(
            "Strategy or Screener JSON",
            type=["json"],
            key="sb_upload"
        )

        if uploaded is not None:

            if st.button("Load Configuration"):

                try:

                    imported = import_configuration(
                        uploaded.getvalue().decode("utf-8"),
                        available
                    )

                    st.session_state["sb_template"] = imported
                    st.session_state["sb_revision"] += 1
                    st.rerun()

                except Exception as exc:

                    st.error(str(exc))

    revision = st.session_state["sb_revision"]

    prefix = f"sb_{revision}"

    entry_key = f"{prefix}_entry_conditions"
    exit_key = f"{prefix}_exit_conditions"

    if entry_key not in st.session_state:

        st.session_state[entry_key] = deepcopy(
            template["entry_conditions"]
        )

    if exit_key not in st.session_state:

        st.session_state[exit_key] = deepcopy(
            template["exit_conditions"]
        )

    # 1. Strategy settings
    st.subheader("1. Strategy Settings")

    name = st.text_input(
        "Strategy Name",
        value=template["name"],
        key=f"{prefix}_name"
    )

    description = st.text_area(
        "Description",
        value=template["description"],
        key=f"{prefix}_description"
    )

    st.button("Select all assets", key=f"{prefix}_all", on_click=lambda: st.session_state.update({f"{prefix}_universe": list(available)}))
    universe = st.multiselect(
        "Investment Universe",
        available,
        default=[
            t for t in template["universe"]
            if t in available
        ],
        key=f"{prefix}_universe"
    )

    if not universe:

        st.warning("Select at least one asset.")
        return

    # 2. Entry conditions
    entry_conditions = condition_editor(
        "2. Entry Conditions",
        entry_key,
        f"{prefix}_entry"
    )

    entry_logic = st.radio(
        "Entry Logic",
        ["AND", "OR"],
        index=["AND", "OR"].index(
            template["entry_logic"]
        ),
        horizontal=True,
        key=f"{prefix}_entry_logic"
    )

    st.caption(
        "Empty entry conditions allow all assets "
        "to be considered for ranking."
    )

    # 3. Exit conditions
    exit_conditions = condition_editor(
        "3. Exit Conditions",
        exit_key,
        f"{prefix}_exit"
    )

    exit_logic = st.radio(
        "Exit Logic",
        ["AND", "OR"],
        index=["AND", "OR"].index(
            template["exit_logic"]
        ),
        horizontal=True,
        key=f"{prefix}_exit_logic"
    )

    st.caption(
        "Empty exit conditions disable "
        "indicator-based exits."
    )

    # 4. Ranking and position sizing
    st.subheader("4. Ranking & Position Sizing")

    c1, c2, c3 = st.columns(3)

    with c1:

        sort_by = st.selectbox(
            "Ranking Indicator",
            list(INDICATORS),
            index=list(INDICATORS).index(
                template["sort_by"]
            ),
            format_func=format_field,
            key=f"{prefix}_rank"
        )

    with c2:

        ascending = st.radio(
            "Ranking Direction",
            [False, True],
            index=int(template["ascending"]),
            format_func=lambda x: (
                "Ascending" if x else "Descending"
            ),
            key=f"{prefix}_ascending"
        )

    with c3:

        max_positions = st.number_input(
            "Maximum Positions",
            min_value=1,
            max_value=len(universe),
            value=min(
                template["max_positions"],
                len(universe)
            ),
            key=f"{prefix}_positions_{len(universe)}"
        )

    c1, c2 = st.columns(2)

    with c1:

        allocation_method = st.selectbox(
            "Allocation Method",
            list(ALLOCATION_METHODS),
            index=list(ALLOCATION_METHODS).index(
                template["allocation_method"]
            ),
            format_func=lambda x: ALLOCATION_METHODS[x],
            key=f"{prefix}_allocation"
        )

        max_weight = st.number_input(
            "Maximum Asset Weight (%)",
            min_value=1.0,
            max_value=100.0,
            value=template["max_weight"] * 100,
            step=5.0,
            key=f"{prefix}_max_weight"
        ) / 100

    with c2:

        cash_reserve = st.number_input(
            "Minimum Cash Reserve (%)",
            min_value=0.0,
            max_value=99.0,
            value=template["cash_reserve"] * 100,
            step=5.0,
            key=f"{prefix}_reserve"
        ) / 100

        lookback = st.number_input(
            "Optimization Window (Trading Days)",
            min_value=3,
            value=template["optimization_lookback"],
            step=21,
            key=f"{prefix}_lookback"
        )

    # 5. Risk management
    st.subheader("5. Risk Management")

    c1, c2 = st.columns(2)

    with c1:

        enable_stop = st.checkbox(
            "Enable Stop Loss",
            value=template["stop_loss"] is not None,
            key=f"{prefix}_enable_stop"
        )

        stop_loss = st.number_input(
            "Stop Loss (%)",
            min_value=0.1,
            max_value=99.0,
            value=(
                template["stop_loss"] * 100
                if template["stop_loss"] is not None
                else 10.0
            ),
            disabled=not enable_stop,
            key=f"{prefix}_stop"
        )

    with c2:

        enable_profit = st.checkbox(
            "Enable Take Profit",
            value=template["take_profit"] is not None,
            key=f"{prefix}_enable_profit"
        )

        take_profit = st.number_input(
            "Take Profit (%)",
            min_value=0.1,
            value=(
                template["take_profit"] * 100
                if template["take_profit"] is not None
                else 20.0
            ),
            disabled=not enable_profit,
            key=f"{prefix}_profit"
        )

    # 6. Rebalancing
    st.subheader("6. Rebalancing")

    intervals = sorted(set(
        list(REBALANCING_OPTIONS)
        + [template["rebalance_days"]]
    ))

    c1, c2 = st.columns(2)

    with c1:

        rebalance_days = st.selectbox(
            "Rebalancing Frequency",
            intervals,
            index=intervals.index(
                template["rebalance_days"]
            ),
            format_func=lambda x: (
                f"{REBALANCING_OPTIONS.get(x, 'Custom')}"
                f" ({x} trading days)"
            ),
            key=f"{prefix}_rebalance"
        )

    with c2:

        rf = st.number_input(
            "Risk-Free Rate (%)",
            value=template["risk_free_rate"] * 100,
            step=0.25,
            key=f"{prefix}_rf"
        ) / 100

    # Complete strategy configuration
    config = {
        "schema_version": 1,
        "name": name,
        "description": description,
        "universe": universe,
        "entry_conditions": entry_conditions,
        "entry_logic": entry_logic,
        "exit_conditions": exit_conditions,
        "exit_logic": exit_logic,
        "sort_by": sort_by,
        "ascending": ascending,
        "max_positions": int(max_positions),
        "allocation_method": allocation_method,
        "max_weight": max_weight,
        "cash_reserve": cash_reserve,
        "stop_loss": (
            stop_loss / 100
            if enable_stop else None
        ),
        "take_profit": (
            take_profit / 100
            if enable_profit else None
        ),
        "rebalance_days": int(rebalance_days),
        "optimization_lookback": int(lookback),
        "risk_free_rate": rf
    }

    try:

        validate_strategy(config)

    except ValueError as exc:

        st.error(str(exc))
        return

    st.session_state["current_strategy"] = deepcopy(
        config
    )

    # 7. Strategy preview
    st.subheader("7. Strategy Preview")

    min_date = df["date"].min().date()
    max_date = df["date"].max().date()

    as_of = st.date_input(
        "Analysis Date",
        max_date,
        min_value=min_date,
        max_value=max_date,
        key=f"sb_preview_date_{source}"
    )

    try:

        candidates = select_candidates(
            df, config, as_of
        )

        budget = allocation_budget(
            config, len(candidates)
        )

        c1, c2, c3 = st.columns(3)

        c1.metric(
            "Selected Assets",
            len(candidates)
        )

        c2.metric(
            "Investable Weight",
            f"{budget['investable_weight']:.1%}"
        )

        c3.metric(
            "Cash Weight",
            f"{budget['cash_weight']:.1%}"
        )

        if candidates.empty:

            st.warning(
                "No assets match the entry conditions."
            )

        else:

            st.caption(
                "Snapshot Date: "
                + str(candidates["date"].max().date())
            )

            fields = list(dict.fromkeys([
                "close",
                "return_60",
                "rsi_14",
                config["sort_by"]
            ] + [
                c["field"] for c in entry_conditions
            ]))

            display = candidates[
                ["ticker"] + fields
            ].copy()

            for field in fields:

                display[field] = (
                    display[field]
                    * INDICATORS[field][1]
                )

            display = display.rename(
                columns={
                    f: format_field(f)
                    for f in fields
                }
            )

            st.dataframe(
                display.round(3),
                hide_index=True,
                use_container_width=True
            )

    except Exception as exc:

        st.error(str(exc))

    st.caption(
        "Preview shows entry candidates and "
        "allocation capacity only. "
        "Exit execution and optimized weights "
        "will be handled by the backtest engine."
    )

    # 8. Export
    st.subheader("8. Strategy Configuration")

    with st.expander("View Strategy JSON"):

        st.json(config)

    st.download_button(
        "Export Strategy JSON",
        data=strategy_to_json(config),
        file_name="custom_strategy.json",
        mime="application/json",
        key="sb_export"
    )
