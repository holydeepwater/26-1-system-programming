"""Loopback-only JSON API for the React interface. Existing engines remain authoritative."""
import sys
import json
import math
import re
from pathlib import Path
from functools import lru_cache
from threading import RLock
import pandas as pd
import numpy as np
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route, Mount
from starlette.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

ROOT = Path(__file__).resolve().parents[1]
for name in ("strategies", "portfolio", "scripts"):
    sys.path.insert(0, str(ROOT / name))
from indicators import calculate_indicators
from screener import INDICATORS, BOOLEAN_FIELDS, screen_stocks
from strategy_builder import create_strategy, validate_strategy, ALLOCATION_METHODS
from custom_backtest import run_custom_backtest, parameter_search, regime_analysis
from strategy_library import list_strategies, save, delete, load
from portfolio_analysis import analyze_portfolio
from optimizer import optimize_portfolio
from run_walk_forward import compare_models
from latest_market import refresh_history, fetch_quotes, check_quotes
from paper_strategy import preview, execute, read_state, login, sync_prices
from trading_client import TradingClient
from symbol_registry import symbols as registered_symbols, lookup as lookup_symbol, register as register_symbol, historical as registered_history, files as registered_files, common_prices

DATA = {
    "historical": ROOT / "data/processed/market_data.csv",
    "sample": (ROOT / "data/processed/demo_market_data.csv" if (ROOT / "data/processed/demo_market_data.csv").is_file() else ROOT / "data/sample/market_data.csv"),
    "latest": ROOT / "data/processed/latest_market_data.csv",
}
LOCK = RLock()
QUOTES = None
HISTORY = None


def clean(obj):
    if isinstance(obj, pd.DataFrame):
        return clean(obj.to_dict(orient="records"))
    if isinstance(obj, pd.Series):
        return clean(obj.to_dict())
    if isinstance(obj, dict):
        return {str(k): clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [clean(x) for x in obj]
    if isinstance(obj, (pd.Timestamp,)):
        return obj.isoformat()
    if isinstance(obj, np.generic):
        return clean(obj.item())
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    if obj is pd.NA or obj is pd.NaT:
        return None
    return obj


@lru_cache(maxsize=4)
def read_indicators(path, stamp):
    return calculate_indicators(registered_history(path) if Path(path)==DATA["historical"] else pd.read_csv(path, parse_dates=["date"]))


def dataset(source):
    path = DATA[source]
    if not path.exists():
        raise ValueError("데이터가 없습니다. 시세 갱신 또는 기존 데이터 수집을 실행하세요.")
    stamp = (path.stat().st_mtime_ns, tuple((f.name,f.stat().st_mtime_ns) for f in registered_files()) if source=="historical" else ())
    return read_indicators(str(path), stamp)


def config(body):
    value = body["strategy"]
    validate_strategy(value)
    return value


def settings(body):
    return (body["start"], body["end"], float(body.get("capital",100000)),
            float(body.get("fee",.001)))


def account(body):
    port = int(body.get("port",8081))
    username = body["account"]
    if not 1024 <= port <= 65535 or not re.fullmatch(r"[A-Za-z0-9_-]{1,31}",username):
        raise ValueError("계좌 ID 또는 포트 오류")
    return port, username


def ensure_quotes():
    if QUOTES is None or HISTORY is None:
        raise ValueError("시세를 먼저 갱신하세요.")
    return HISTORY, QUOTES


def handle(action, b):
    global QUOTES, HISTORY
    if action == "symbol_lookup":
        return lookup_symbol(b["ticker"])
    if action == "symbol_register":
        with LOCK:
            result=register_symbol(b["ticker"],b["start"])
            QUOTES=HISTORY=None
            read_indicators.cache_clear()
            return result
    if action == "symbol_paper_enable":
        if b.get("confirmed") is not True:
            raise ValueError("전용 모의 서버 사용을 확인하세요.")
        port,username=account(b)
        ticker=str(b["ticker"]).strip().upper()
        with LOCK:
            table=registered_symbols()
            match=table[table.ticker==ticker]
            if match.empty:raise ValueError("먼저 종목을 등록하세요.")
            sid=int(match.iloc[0].stock_id)
            with TradingClient(port=port) as client:
                login(client,username)
                existing=client.command(f"price {sid}")
                if existing.startswith(f"Stock {sid} | Price: "):
                    return {"status":"exists","ticker":ticker,"stock_id":sid}
                if existing!="[ERROR] Stock not found":
                    raise ValueError(existing)
                if client.command("market status")!="Market: STOPPED":
                    raise ValueError("서버의 시장 시뮬레이션을 먼저 정지하세요.")
                from download_market_data import download_stock, clean_data
                from datetime import timedelta, datetime
                from latest_market import NY
                today=datetime.now(NY).date()
                bars=clean_data(download_stock(ticker,(today-timedelta(days=14)).isoformat(),today.isoformat()),sid,ticker)
                cents=int(bars.price_cents.iloc[-1])
                reply=client.command(f"addstock {sid} 100000 {cents}")
                if reply not in ("[addstock] success","[addstock] exists"):
                    raise ValueError(reply+" / 최신 C 서버를 make로 다시 빌드했는지 확인하세요.")
                return {"status":"enabled","ticker":ticker,"stock_id":sid,"price_cents":cents}
    if action == "framework_status":
        from webapp.frameworks import status
        return status()
    if action == "framework_run":
        from webapp.frameworks import run_framework
        if b["source"] not in ("historical","latest"):
            raise ValueError("실제 과거 데이터 필요")
        with LOCK:
            df=dataset(b["source"])
        return run_framework(b["kind"],df,b)
    if action == "ai_research":
        from ai_research import run_research
        if b["source"] not in ("historical","latest"):
            raise ValueError("AI 연구에는 충분한 실제 과거 데이터가 필요합니다.")
        with LOCK:
            df=dataset(b["source"])
        return run_research(df,b["tickers"],b["start"],b["end"],
            model=b.get("model","lightgbm"),allocation=b.get("allocation","equal_weight"),
            lookback=int(b.get("lookback",252)),horizon=int(b.get("horizon",21)),
            top_n=int(b.get("top_n",3)),capital=float(b.get("capital",100000)),
            fee=float(b.get("fee",.001)),reserve=float(b.get("reserve",.1)),cap=float(b.get("cap",.4)))
    if action == "meta":
        sources = {}
        for k,path in DATA.items():
            if path.exists():
                df = registered_history(path)[["date","ticker"]] if k=="historical" else pd.read_csv(path,usecols=["date","ticker"])
                sources[k] = {"start":str(df.date.min())[:10],"end":str(df.date.max())[:10],"tickers":sorted(df.ticker.unique()),"coverage":{t:{"start":str(g.date.min())[:10],"end":str(g.date.max())[:10]} for t,g in df.groupby("ticker")}}
        symbols = registered_symbols()
        return {"sources":sources,"strategy":create_strategy(),"indicators":INDICATORS,
                "boolean_fields":sorted(BOOLEAN_FIELDS),"methods":ALLOCATION_METHODS,"symbols":symbols}
    if action == "validate_strategy":
        config(b)
        return {"valid":True}
    if action == "market":
        df=dataset(b["source"])
        ticker=b["ticker"]
        series=df[df.ticker==ticker].tail(252)
        if series.empty:raise ValueError("해당 종목 데이터 없음")
        latest=df.sort_values("date").groupby("ticker").tail(1)[["ticker","date","close","return_1","return_20","return_60","rsi_14"]]
        return {"history":series[["date","close","adj_close","volume","sma_20","sma_60"]],
                "snapshot":latest,"date":series.date.max()}
    if action == "screen":
        df=dataset(b["source"])
        c=config(b)
        result=screen_stocks(df,b["date"],c["entry_conditions"],c["entry_logic"],c["universe"],
                             c["sort_by"],c["ascending"],c["max_positions"])
        cols=list(dict.fromkeys(["date","ticker","close","return_20","return_60","rsi_14",c["sort_by"]]+[x["field"] for x in c["entry_conditions"]]))
        return result[cols]
    if action == "backtest":
        df=dataset(b["source"])
        result=run_custom_backtest(df,config(b),*settings(b))
        return dict(result,regimes=regime_analysis(result,df))
    if action == "optimize":
        df=dataset(b["source"])
        start,end,capital,fee=settings(b)
        table,winner,result=parameter_search(df,config(b),start,b["split"],end,b["values"],b["field"],capital,fee)
        return {"table":table,"winner":winner,"result":dict(result,regimes=regime_analysis(result,df))}
    if action == "library":
        records,errors=list_strategies()
        return {"records":records,"errors":errors}
    if action == "save":
        return {"id":save(config(b),b.get("id"))}
    if action == "delete":
        delete(b["id"])
        return {"deleted":True}
    if action == "allocation":
        df=dataset(b["source"])
        c=config(b)
        start,end,capital,fee=settings(b)
        prices=common_prices(df,c["universe"],end).loc[start:end]
        if len(prices)<3:raise ValueError("데이터 부족")
        method=b.get("method","equal_weight")
        if method=="custom":
            weights=b["weights"]
        else:
            weights=optimize_portfolio(prices,method=method,risk_free_rate=c["risk_free_rate"],max_weight=float(b["cap"]))
        result=analyze_portfolio(prices,weights,c["risk_free_rate"],capital)
        for k in ("contributions","history"):
            result[k]=result[k].reset_index()
        for k in ("correlation","covariance"):
            result[k]=result[k].to_dict()
        return dict(result,weights=weights)
    if action == "validation":
        df=dataset(b["source"])
        c=config(b)
        start,end,capital,fee=settings(b)
        required=list(dict.fromkeys(c["universe"]+["SPY"]))
        prices=common_prices(df,required,end).loc[start:end]
        return compare_models(prices,c["universe"],mode=b["mode"],lookback=int(b["lookback"]),
                              rebalance_days=c["rebalance_days"],initial_cash=capital,risk_free_rate=c["risk_free_rate"],
                              max_weight=float(b["cap"]),fee_rate=fee,test_start=b["split"])
    if action == "refresh":
        with LOCK:
            h=refresh_history(force=bool(b.get("force",False)))
            q=fetch_quotes()
            HISTORY,QUOTES=h,q
            return {"quotes":q,"signal_date":h.date.max()}
    if action in ("preview","execute","paper_state","sync"):
        port,username=account(b)
        with LOCK:
            if action=="paper_state":return read_state(port,username)
            h,q=ensure_quotes()
            if action=="sync":
                if b.get("confirmed") is not True:raise ValueError("전용 모의 서버 확인 필요")
                with TradingClient(port=port) as client:
                    login(client,username)
                    available=q[q.stock_id.map(lambda sid:client.command(f"price {int(sid)}").startswith(f"Stock {int(sid)} | Price: "))].copy()
                    if available.empty:raise ValueError("모의 서버에 등록된 종목이 없습니다.")
                    check_quotes(available,h.date.max())
                    sync_prices(client,available)
                return {"synced":True}
            if action=="preview":return preview(port,username,config(b),h,q)
            if b.get("confirmed") is not True:raise ValueError("전용 모의 계좌 확인 필요")
            approved=b.get("approved")
            if approved is None and b.get("automatic") is not True:
                raise ValueError("주문 승인 또는 자동 모드 활성화 필요")
            return execute(port,username,config(b),h,q,approved)
    if action=="manual":
        port,username=account(b)
        command=b["command"]
        allowed=r"(?:show|balance|portfolio|history(?: [1-9]\d*)?|orders|price [1-9]\d*|orderbook [1-9]\d*|(?:deposit|withdraw|cancel) [1-9]\d*|(?:buy|sell) [1-9]\d* [1-9]\d*|(?:limitbuy|limitsell) [1-9]\d* [1-9]\d* [1-9]\d*)"
        with LOCK,TradingClient(port=port) as client:
            if command=="register":
                reply=client.command("register "+username)
            else:
                if not re.fullmatch(allowed,command) or len(command)>100:
                    raise ValueError("허용되지 않은 명령")
                login(client,username)
                reply=client.command(command)
            return {"reply":reply}
    if action=="baseline":
        result={}
        for k,filename in {"history":"data/backtest/portfolio_history.csv","summary":"data/backtest/strategy_summary.csv","risk":"data/analytics/performance_metrics.csv","drawdown":"data/analytics/drawdown_history.csv"}.items():
            path=ROOT/filename
            if path.exists():result[k]=pd.read_csv(path)
        if not result:raise ValueError("기본 전략 백테스트 및 성과 분석 스크립트를 먼저 실행하세요.")
        return result
    raise ValueError("알 수 없는 기능")


async def api(request):
    # Reject cross-origin requests, including requests from arbitrary external sites.
    origin=request.headers.get("origin")
    host=request.headers.get("host","")
    if host.split(":")[0] not in ("127.0.0.1","localhost"):
        return JSONResponse({"error":"로컬 접속만 허용됩니다."},status_code=403)
    if origin and origin not in ("http://127.0.0.1:5173","http://localhost:5173","http://"+host):
        return JSONResponse({"error":"허용되지 않은 출처"},status_code=403)
    try:
        b=await request.json()
        if not isinstance(b,dict):raise ValueError("잘못된 요청")
        value=await run_in_threadpool(handle,request.path_params["action"],b)
        return JSONResponse(clean(value))
    except Exception as exc:
        return JSONResponse({"error":str(exc)},status_code=400)


routes=[Route("/api/{action}",api,methods=["POST"])]
dist=ROOT/"frontend/dist"
if dist.exists():
    routes.append(Mount("/",StaticFiles(directory=dist,html=True),name="frontend"))
app=Starlette(routes=routes)
