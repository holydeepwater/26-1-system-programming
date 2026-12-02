"""Local paper-trading dashboard. Automatic mode runs only in the active session."""
import sys
from pathlib import Path
from copy import deepcopy
import pandas as pd
import streamlit as st

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from latest_market import fetch_quotes, refresh_history
from paper_strategy import preview, execute, read_state
from research_page import navigate, summary


def show_quotes(quotes):
    table=quotes.copy()
    table["price_cents"]=table["price_cents"]/100
    st.dataframe(table[["ticker","price_cents","timestamp"]].rename(columns={
        "ticker":"종목","price_cents":"가격 ($)","timestamp":"시세 기준 시각 (뉴욕)"}),hide_index=True)


def render_paper():
    st.header("전략 모의 투자")
    st.warning("실제 주문이 아닌 로컬 C 서버 모의 거래입니다. 별도의 전용 계좌와 서버를 사용하세요. 장중 5분봉은 지연될 수 있으며 실시간 호가가 아닙니다.")
    config=st.session_state.get("current_strategy")
    if not config:
        st.info("먼저 전략을 선택하세요.")
        st.button("전략 만들기",on_click=navigate,args=("builder",))
        return
    st.subheader(config["name"])
    summary(config)
    a,b=st.columns(2)
    port=a.number_input("모의 서버 포트",min_value=1024,max_value=65535,value=8081,step=1)
    account=b.text_input("전략 전용 계좌 ID",value="strategy_user",max_chars=31)
    st.caption("수동 거래 화면에서 계좌 등록 및 입금을 먼저 진행하세요. 자동 실행 중 다른 거래 또는 시장 시뮬레이션을 동시에 실행하지 마세요.")
    mode=st.radio("운용 방식",["수동","반자동","자동"],horizontal=True)
    identity=(port,account,str(config),mode)
    if st.session_state.get("paper_identity")!=identity:
        st.session_state.pop("paper_plan",None)
        st.session_state.pop("paper_armed",None)
        st.session_state["paper_identity"]=identity
    if mode=="수동":
        st.button("수동 거래 화면",on_click=navigate,args=("terminal",))
    interval=st.selectbox("갱신 주기 (초)",[60,120,300],index=2)
    refresh=st.checkbox("자동 시세 갱신",value=False)
    allow=st.checkbox("전용 모의 계좌와 서버 사용을 확인했습니다.",key="paper_confirm")
    if mode=="자동":
        a,b=st.columns(2)
        if a.button("자동 주문 시작",disabled=not allow or not refresh,type="primary"):
            st.session_state["paper_armed"]=True
        if b.button("자동 주문 중지"):
            st.session_state["paper_armed"]=False
        st.caption("이 화면의 활성 세션에서만 자동 실행됩니다. 브라우저를 닫거나 다른 화면으로 이동하면 중지됩니다.")
    else:
        st.session_state["paper_armed"]=False

    @st.fragment(run_every=interval if refresh else None)
    def live_panel():
        armed=mode=="자동" and allow and refresh and st.session_state.get("paper_armed",False)
        if armed:
            st.info("자동 주문 활성화")
        try:
            if st.button("시세 및 일봉 갱신",key="paper_refresh") or refresh:
                quotes=fetch_quotes()
                history=refresh_history()
                st.session_state["paper_quotes"]=quotes
                st.session_state["paper_history"]=history
                if armed:
                    try:
                        result=execute(port,account,config,history,quotes)
                        st.session_state["paper_last_result"]=result
                    except Exception as exc:
                        st.session_state["paper_armed"]=False
                        st.error(f"자동 주문 중지: {exc}")
            quotes=st.session_state.get("paper_quotes")
            history=st.session_state.get("paper_history")
            if quotes is None or history is None:
                st.info("시세를 먼저 갱신하세요.")
                return
            show_quotes(quotes)
            st.caption(f"완료 일봉 기준: {history.date.max().date()}")
            if st.button("매매 신호 계산",key="paper_preview"):
                st.session_state.pop("paper_plan",None)
                plan=preview(port,account,config,history,quotes)
                st.session_state["paper_plan"]=(identity,plan)
            saved=st.session_state.get("paper_plan")
            if saved and saved[0]==identity:
                plan=saved[1]
                a,b,c=st.columns(3)
                a.metric("계좌 평가금액",f"${plan['equity']/100:,.2f}")
                b.metric("예수금",f"${plan['cash']/100:,.2f}")
                c.metric("예정 주문",len(plan["orders"]))
                st.caption(f"신호일: {plan['signal_date']} / 리밸런싱: {'예' if plan['scheduled'] else '아니오'}")
                st.dataframe(pd.DataFrame(plan["orders"]),hide_index=True)
                if mode=="반자동" and st.button("주문 승인 및 실행",type="primary",disabled=not allow):
                    result=execute(port,account,config,history,quotes,approved=plan)
                    st.session_state["paper_last_result"]=result
                    st.session_state.pop("paper_plan",None)
            result=st.session_state.get("paper_last_result")
            if result:
                with st.expander("최근 실행 결과"):
                    st.json(result)
            with st.expander("계좌별 자동 주문 기록"):
                st.json(read_state(port,account))
        except Exception as exc:
            st.session_state["paper_armed"]=False
            st.error(str(exc))
    live_panel()
