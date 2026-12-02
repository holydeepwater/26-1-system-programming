"""User-defined strategy research: backtest, holdout search, and saved configurations."""
import sys
from pathlib import Path
from copy import deepcopy
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"strategies"))
from custom_backtest import run_custom_backtest, parameter_search, regime_analysis
from strategy_builder import strategy_to_json
from strategy_library import list_strategies, save, delete
from screener_page import load_indicators, DATA_PATH, SAMPLE_PATH
from screener import INDICATORS, BOOLEAN_FIELDS

METRICS = {
    "initial_cash":"초기 투자금", "final_equity":"최종 평가금액",
    "total_return":"누적 수익률", "cagr":"연환산 수익률",
    "annualized_volatility":"연환산 변동성", "sharpe_ratio":"샤프 비율",
    "max_drawdown":"최대 낙폭", "total_transaction_cost":"총 거래비용",
    "annualized_turnover":"연환산 회전율", "rebalance_count":"리밸런싱 횟수",
    "trading_days":"거래일 수", "value":"파라미터", "error":"오류"
}


def navigate(page):
    st.session_state["next_page"] = page


def activate(config, source=None, edit=False):
    st.session_state["current_strategy"] = deepcopy(config)
    if source:
        st.session_state["strategy_source"] = source
    if edit:
        st.session_state["sb_template"] = deepcopy(config)
        st.session_state["sb_revision"] = st.session_state.get("sb_revision",0)+1


def summary(config):
    with st.expander("전략 설정 확인", expanded=False):
        st.write("투자 대상: " + ", ".join(config["universe"]))
        for key,title in [("entry_conditions","매수 조건"),("exit_conditions","매도 조건")]:
            st.markdown("**"+title+"**")
            for c in config[key]:
                st.write(f"{INDICATORS[c['field']][0]} {c['operator']} {c['value']}")
            if not config[key]:
                st.caption("별도 조건 없음")
        st.write(f"최대 {config['max_positions']}종목 · {config['rebalance_days']}거래일마다 재선정")
        st.write(f"종목당 최대 {config['max_weight']:.1%} · 최소 현금 {config['cash_reserve']:.1%}")
        st.json(config,expanded=False)


def get_config():
    config = st.session_state.get("current_strategy")
    if config is None:
        st.info("전략 만들기 또는 전략 보관함에서 전략을 선택하세요.")
        st.button("전략 만들기",on_click=navigate,args=("builder",),key="research_builder")
        return None
    st.caption("선택 전략")
    st.subheader(config["name"])
    summary(config)
    return deepcopy(config)


def dataset(prefix):
    latest = ROOT/"data/processed/latest_market_data.csv"
    options = {"Historical Data":DATA_PATH,"Sample Data":SAMPLE_PATH,"Latest Data":latest}
    names = {"Historical Data":"기존 과거 데이터","Sample Data":"가상 테스트 데이터","Latest Data":"최신 갱신 데이터"}
    default = st.session_state.get("strategy_source","Historical Data")
    if default not in options:
        default="Historical Data"
    source=st.radio("데이터",list(options),index=list(options).index(default),
                    format_func=names.get,horizontal=True,key=prefix+"_source")
    path=options[source]
    if not path.exists():
        st.warning("데이터 파일이 없습니다. 기존 데이터 수집 또는 시세 갱신을 실행하세요.")
        return None,source
    if source=="Sample Data":
        st.warning("가상 데이터로 실제 수익 가능성을 판단할 수 없습니다.")
    return load_indicators(str(path),path.stat().st_mtime_ns),source


def settings(df,prefix):
    dates=sorted(pd.to_datetime(df.date.unique()))
    first=dates[1].date()
    last=dates[-1].date()
    a,b,c,d=st.columns(4)
    start=a.date_input("시작일",dates[max(1,len(dates)//3)].date(),min_value=first,max_value=last,key=prefix+"_start")
    end=b.date_input("종료일",last,min_value=first,max_value=last,key=prefix+"_end")
    cash=c.number_input("초기 투자금 ($)",min_value=1.,value=100000.,step=1000.,key=prefix+"_capital")
    fee=d.number_input("편도 거래비용 (%)",min_value=0.,max_value=5.,value=.1,step=.05,key=prefix+"_fee")/100
    return start,end,cash,fee


def show_result(result,df,holdout=False):
    s=result["summary"]
    b=result["benchmark"]["summary"]
    initial=s["initial_cash"]
    st.subheader("투자 성과")
    a,c,d,e=st.columns(4)
    a.metric("순수익금",f"${s['final_equity']-initial:,.2f}")
    c.metric("누적 수익률",f"{s['total_return']:.2%}",f"{(s['total_return']-b['total_return'])*100:+.2f}%p vs SPY")
    d.metric("최대 낙폭",f"{s['max_drawdown']:.2%}")
    e.metric("최종 평가금액",f"${s['final_equity']:,.2f}")
    h=result["history"]
    bh=result["benchmark"]["history"]
    fig=go.Figure()
    fig.add_scatter(x=h.date,y=h.equity,name="내 전략",line=dict(color="#2563eb",width=3))
    fig.add_scatter(x=bh.date,y=bh.equity,name="SPY 매수 후 보유",line=dict(color="#94a3b8",width=2))
    fig.update_layout(height=420,margin=dict(l=10,r=10,t=20,b=20),yaxis_tickprefix="$",hovermode="x unified",legend=dict(orientation="h"))
    st.plotly_chart(fig,use_container_width=True)
    st.subheader("결과를 얼마나 신뢰할 수 있나요?")
    a,b1,c=st.columns(3)
    a.metric("샤프 비율",f"{s['sharpe_ratio']:.2f}")
    b1.metric("거래일 수",s["trading_days"])
    c.metric("거래비용 합계",f"${s['total_transaction_cost']:,.2f}")
    st.caption("전일 신호 → 다음 거래일 종가 체결. 수수료 반영, 수정주가 기준 소수점 수량. 슬리피지·세금·상장폐지 종목은 미반영.")
    if holdout:
        st.info("학습 구간에서 샤프 비율로 파라미터를 선정한 후 별도 기간에 새 계좌로 평가했습니다. 반복적으로 검증 구간을 확인하면 과적합될 수 있습니다.")
    else:
        st.warning("설정한 과거 구간의 시뮬레이션입니다. 전략을 같은 구간에 맞춰 수정했다면 독립 검증 결과가 아닙니다.")
    t1,t2,t3,t4=st.tabs(["시장 상황별 성과","위험 및 비용","거래 내역","비중 이력"])
    with t1:
        regime=regime_analysis(result,df)
        st.caption("직전 거래일까지의 SPY 60거래일 수익률: +5% 초과 상승, -5% 미만 하락, 나머지 횡보. 비연속 거래일 수익률을 구간별 복리 합산.")
        st.dataframe(regime.rename(columns={"regime":"시장","days":"거래일","strategy_return":"전략 수익률","benchmark_return":"SPY 수익률","mean_daily_return":"평균 일수익률","win_rate":"승률"}).style.format({k:"{:.2%}" for k in ["전략 수익률","SPY 수익률","평균 일수익률","승률"]}),hide_index=True,use_container_width=True)
    with t2:
        fig=go.Figure()
        fig.add_scatter(x=h.date,y=h.drawdown,name="내 전략",fill="tozeroy",line=dict(color="#dc2626"))
        fig.add_scatter(x=bh.date,y=bh.drawdown,name="SPY",line=dict(color="#94a3b8"))
        fig.update_layout(yaxis_tickformat=".0%",height=300)
        st.plotly_chart(fig,use_container_width=True)
        st.dataframe(pd.DataFrame({"내 전략":s,"SPY":b}).rename(index=METRICS),use_container_width=True)
    with t3:
        trades=result["trades"]
        st.dataframe(trades,hide_index=True,use_container_width=True)
        st.download_button("거래 내역 CSV",trades.to_csv(index=False),"trades.csv",key="research_trades_"+str(holdout))
    with t4:
        st.dataframe(result["weights"],hide_index=True,use_container_width=True)
    st.download_button("수익률 이력 CSV",h.to_csv(index=False),"history.csv",key="research_history_"+str(holdout))


def render_custom_research():
    st.header("전략 검증")
    config=get_config()
    if not config:return
    df,source=dataset("bt")
    if df is None:return
    start,end,cash,fee=settings(df,"bt")
    signature=(strategy_to_json(config),source,str(start),str(end),cash,fee,df.date.max())
    if st.button("백테스트 실행",type="primary",use_container_width=True):
        st.session_state.pop("custom_result",None)
        try:
            with st.spinner("과거 거래 시뮬레이션 중"):
                result=run_custom_backtest(df,config,start,end,cash,fee)
            st.session_state["custom_result"]=(signature,result)
        except Exception as exc:
            st.error(f"백테스트 실패: {exc}")
    saved=st.session_state.get("custom_result")
    if saved and saved[0]==signature:
        show_result(saved[1],df)
        a,b,c=st.columns(3)
        a.button("전략 수정",on_click=lambda:(activate(config,source,True),navigate("builder")),key="bt_edit")
        b.button("파라미터 최적화",on_click=navigate,args=("optimize",),key="bt_opt")
        c.button("모의 투자",on_click=navigate,args=("paper",),key="bt_paper")
    elif saved:
        st.caption("설정이 변경되었습니다. 다시 실행하세요.")


def render_parameter_search():
    st.header("전략 파라미터 최적화")
    config=get_config()
    if not config:return
    df,source=dataset("opt")
    if df is None:return
    start,end,cash,fee=settings(df,"opt")
    split=st.date_input("독립 검증 시작일",start+(end-start)//2,min_value=df.date.min().date(),max_value=df.date.max().date(),key="opt_split")
    fields={"rebalance_days":"리밸런싱 주기 (거래일)","max_positions":"최대 종목 수","stop_loss":"손절률 (%)","take_profit":"익절률 (%)","max_weight":"종목당 최대 비중 (%)","cash_reserve":"최소 현금 비중 (%)"}
    for i,c in enumerate(config["entry_conditions"]):
        if c["field"] not in BOOLEAN_FIELDS:
            fields[f"entry:{i}"]=f"매수 조건 {i+1}: {INDICATORS[c['field']][0]}"
    field=st.selectbox("변경할 항목",list(fields),format_func=fields.get)
    raw=st.text_input("후보 값 (쉼표 구분)",value="5, 10, 21" if field=="rebalance_days" else "",key="opt_values_"+field)
    signature=(strategy_to_json(config),source,str(start),str(end),str(split),cash,fee,field,raw,df.date.max())
    if st.button("학습 및 독립 검증 실행",type="primary",use_container_width=True):
        st.session_state.pop("optimization_result",None)
        try:
            values=[float(v.strip()) for v in raw.split(",") if v.strip()]
            if field in ("stop_loss","take_profit","max_weight","cash_reserve"):
                values=[v/100 for v in values]
            with st.spinner("학습 구간에서 후보 전략 비교 중"):
                table,winner,test=parameter_search(df,config,start,split,end,values,field,cash,fee)
            st.session_state["optimization_result"]=(signature,table,winner,test)
        except Exception as exc:
            st.error(f"최적화 실패: {exc}")
    saved=st.session_state.get("optimization_result")
    if saved and saved[0]==signature:
        _,table,winner,test=saved
        display=table.copy()
        if field in ("stop_loss","take_profit","max_weight","cash_reserve"):
            display["value"]*=100
        st.subheader("학습 구간 후보 비교")
        st.dataframe(display.sort_values("sharpe_ratio",ascending=False).rename(columns=METRICS),hide_index=True)
        st.subheader("선정 전략의 독립 검증 결과")
        show_result(test,df,holdout=True)
        if st.button("선정 전략 적용",type="primary"):
            activate(winner,source,True)
            st.success("선정 전략을 현재 전략으로 적용했습니다.")
        if st.button("선정 전략 별도 저장"):
            save(winner)
            st.success("전략 보관함에 저장했습니다.")


def render_library():
    st.header("전략 보관함")
    config=st.session_state.get("current_strategy")
    if config:
        st.caption("현재 전략: "+config["name"])
        if st.button("현재 전략 새로 저장",type="primary"):
            save(config)
            st.success("저장 완료")
    records,errors=list_strategies()
    for error in errors:st.warning(error)
    if not records:
        st.info("저장된 전략이 없습니다.")
        return
    key=st.selectbox("저장된 전략",list(records),format_func=lambda k:f"{records[k]['name']} · {k[:8]}")
    chosen=records[key]
    summary(chosen)
    a,b,c,d=st.columns(4)
    a.button("편집",on_click=lambda:(activate(chosen,edit=True),navigate("builder")),key="lib_edit")
    b.button("검증",on_click=lambda:(activate(chosen),navigate("backtest")),key="lib_test")
    c.button("모의 투자",on_click=lambda:(activate(chosen),navigate("paper")),key="lib_paper")
    if d.button("현재 설정으로 덮어쓰기",disabled=config is None):
        save(config,key)
        st.rerun()
    st.download_button("전략 JSON",strategy_to_json(chosen),"strategy.json")
    if st.checkbox("삭제 확인",key="delete_"+key) and st.button("선택 전략 삭제"):
        delete(key)
        st.rerun()
