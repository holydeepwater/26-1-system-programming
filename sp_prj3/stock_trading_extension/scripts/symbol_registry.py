"""Local, append-only symbol registry. One atomic CSV per added ticker."""
import os
import re
import fcntl
from pathlib import Path
from tempfile import NamedTemporaryFile
from datetime import date
from zoneinfo import ZoneInfo
from datetime import datetime
import pandas as pd
import yfinance as yf
from download_market_data import download_stock, clean_data

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "data/symbols.csv"
DIR = ROOT / "data/processed/registered"
FIELDS = ["stock_id", "ticker", "name", "asset_class", "currency"]
MAX_SYMBOLS = 30


def files():
    return sorted(DIR.glob("*.csv"))


def symbols():
    base = pd.read_csv(BASE)
    rows = [base[FIELDS]]
    for path in files():
        rows.append(pd.read_csv(path, usecols=FIELDS, nrows=1))
    result = pd.concat(rows, ignore_index=True)
    if result.empty or result.stock_id.duplicated().any() or result.ticker.duplicated().any():
        raise ValueError("종목 ID 또는 티커 중복: 등록 목록 확인 필요")
    return result.sort_values("stock_id").reset_index(drop=True)


def normalize(ticker):
    if not isinstance(ticker, str):
        raise ValueError("티커를 입력하세요.")
    ticker = ticker.strip().upper()
    if not re.fullmatch(r"[A-Z][A-Z0-9-]{0,11}", ticker):
        raise ValueError("미국 주식 또는 ETF 티커를 입력하세요. 예: TSLA, BRK-B")
    return ticker


def lookup(ticker):
    ticker = normalize(ticker)
    existing = symbols()
    row = existing[existing.ticker == ticker]
    if not row.empty:
        return dict(row.iloc[0].to_dict(), registered=True)
    info = yf.Ticker(ticker).get_info()
    kind = info.get("quoteType")
    if (kind not in ("EQUITY", "ETF") or info.get("currency") != "USD"
            or info.get("exchangeTimezoneName") != "America/New_York"
            or info.get("exchange") not in ("NMS","NGM","NCM","NYQ","ASE","PCX","BTS","BATS","CBOE","NYE","NAS","NYS","AMEX")):
        raise ValueError("지원되는 미국 거래소의 USD 주식/ETF로 확인되지 않았습니다.")
    return {"ticker":ticker, "name":str(info.get("longName") or info.get("shortName") or ticker),
            "asset_class":"Equity" if kind=="EQUITY" else "ETF", "currency":"USD",
            "exchange":str(info.get("fullExchangeName") or info["exchange"]), "registered":False}


def register(ticker, start):
    ticker = normalize(ticker)
    try:
        day = date.fromisoformat(start)
    except (ValueError, TypeError):
        raise ValueError("수집 시작일은 YYYY-MM-DD 형식이어야 합니다.")
    today = datetime.now(ZoneInfo("America/New_York")).date()
    if day < date(1990,1,1) or day >= today:
        raise ValueError("수집 시작일은 1990년 이후, 오늘 이전이어야 합니다.")
    DIR.mkdir(parents=True, exist_ok=True)
    with (DIR/".lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        existing = symbols()
        if ticker in existing.ticker.values:
            raise ValueError("이미 등록된 종목입니다.")
        if len(existing) >= MAX_SYMBOLS:
            raise ValueError(f"현재 시스템은 최대 {MAX_SYMBOLS}종목까지 등록할 수 있습니다.")
        info = lookup(ticker)
        sid = int(existing.stock_id.max()) + 1
        if sid > 100:
            raise ValueError("종목 ID 한도 초과")
        raw = download_stock(ticker, day.isoformat(), today.isoformat())
        df = clean_data(raw,sid,ticker)
        if len(df) < 3:
            raise ValueError("완료 일봉 데이터가 3개 미만입니다.")
        for k in ("name","asset_class","currency"):
            df[k] = info[k]
        path = DIR/f"{ticker}.csv"
        tmp = None
        try:
            with NamedTemporaryFile(mode="w",encoding="utf-8",dir=DIR,delete=False) as f:
                tmp = Path(f.name)
                df.to_csv(f,index=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp,path)
        finally:
            if tmp and tmp.exists():tmp.unlink()
        return dict(info,stock_id=sid,registered=True,start=df.date.min(),end=df.date.max(),rows=len(df),
                    price_cents=int(df.price_cents.iloc[-1]))


def historical(base_path):
    """Keep the original research period unchanged. Append registered ticker histories."""
    base = pd.read_csv(base_path,parse_dates=["date"])
    lo,hi = base.date.min(),base.date.max()
    frames = [base]
    for path in files():
        df = pd.read_csv(path,parse_dates=["date"])
        df = df[(df.date>=lo)&(df.date<=hi)]
        if not df.empty:
            frames.append(df.reindex(columns=base.columns))
    result = pd.concat(frames,ignore_index=True)
    if result.duplicated(["date","ticker"]).any() or result.duplicated(["date","stock_id"]).any():
        raise ValueError("기존 데이터와 등록 데이터의 종목 중복")
    return result.sort_values(["date","stock_id"]).reset_index(drop=True)


def common_prices(df, tickers, end=None):
    """Allow listing-date differences, but not holes after the common start."""
    pivot = df[df.ticker.isin(tickers)].pivot(index="date",columns="ticker",values="adj_close").sort_index()
    if not set(tickers).issubset(pivot.columns):
        raise ValueError("선택한 데이터에 없는 종목이 있습니다.")
    pivot = pivot[tickers]
    if end is not None:
        pivot = pivot.loc[:pd.Timestamp(end)]
    first = [pivot[t].first_valid_index() for t in tickers]
    if any(x is None for x in first):
        raise ValueError("선택 기간에 데이터가 없는 종목이 있습니다.")
    pivot = pivot.loc[max(first):]
    if pivot.empty or pivot.isna().any().any():
        raise ValueError("공통 시작일 이후 종목별 거래일 누락이 있습니다.")
    return pivot
