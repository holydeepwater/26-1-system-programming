"""Refresh completed daily history and delayed intraday quotes for local paper trading."""
from pathlib import Path
from datetime import datetime, timedelta, time
from zoneinfo import ZoneInfo
from tempfile import NamedTemporaryFile
import os
import pandas as pd
import yfinance as yf
from download_market_data import download_stock, clean_data
from symbol_registry import symbols as registered_symbols

ROOT = Path(__file__).resolve().parents[1]
HISTORY = ROOT / "data/processed/latest_market_data.csv"
SYMBOLS = ROOT / "data/symbols.csv"
NY = ZoneInfo("America/New_York")


def refresh_history(force=False):
    symbols = registered_symbols()
    now = datetime.now(NY)
    today = now.date()
    if HISTORY.exists() and not force:
        modified = datetime.fromtimestamp(HISTORY.stat().st_mtime, NY).date()
        if modified == today:
            cached = pd.read_csv(HISTORY, parse_dates=["date"])
            if set(zip(cached.ticker,cached.stock_id)) == set(zip(symbols.ticker,symbols.stock_id)):
                return cached
    frames = []
    for row in symbols.itertuples(index=False):
        raw = download_stock(row.ticker, "2020-01-01", today.isoformat())
        data = clean_data(raw, row.stock_id, row.ticker)
        data["date"] = pd.to_datetime(data.date)
        data = data[data.date.dt.date < today]
        if data.empty:
            raise ValueError(f"일봉 데이터 없음: {row.ticker}")
        frames.append(data)
    df = pd.concat(frames, ignore_index=True).sort_values(["date","stock_id"])
    # Selected strategy calendars are validated before execution.
    HISTORY.parent.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=HISTORY.parent,
                                delete=False) as f:
            tmp = Path(f.name)
            df.to_csv(f, index=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, HISTORY)
    finally:
        if tmp and tmp.exists():
            tmp.unlink()
    return df


def fetch_quotes():
    """Use the last completed regular-session 5-minute bar, not a live NBBO."""
    rows = []
    symbols = registered_symbols()
    for row in symbols.itertuples(index=False):
        h = yf.Ticker(row.ticker).history(period="5d", interval="5m",
                                         auto_adjust=False, prepost=False)
        if h.empty or h.index.tz is None:
            raise ValueError(f"시세 없음: {row.ticker}")
        h = h.sort_index()
        now = pd.Timestamp.now(tz=NY)
        idx = h.index.tz_convert(NY)
        valid = (idx + pd.Timedelta(minutes=5) <= now)
        valid &= (idx.time >= time(9,30)) & (idx.time < time(16))
        h = h.loc[valid].dropna(subset=["Close"])
        if h.empty:
            raise ValueError(f"완료된 시세 없음: {row.ticker}")
        stamp = h.index[-1].tz_convert(NY)
        price = int(round(float(h.Close.iloc[-1]) * 100))
        if not 1 <= price <= 2147483647:
            raise ValueError("가격 범위 오류")
        previous = h.index.tz_convert(NY)
        prior_dates = sorted(set(d for d in previous.date if d < stamp.date()))
        rows.append(dict(ticker=row.ticker, stock_id=int(row.stock_id),
                         price_cents=price, timestamp=stamp.isoformat(),
                         previous_session=prior_dates[-1].isoformat() if prior_dates else ""))
    return pd.DataFrame(rows)


def check_quotes(quotes, signal_date=None):
    now = pd.Timestamp.now(tz=NY)
    if now.weekday() >= 5 or not time(9,35) <= now.time() < time(16):
        raise ValueError("미국 정규장 중에만 전략 주문을 실행합니다.")
    stamps = [pd.Timestamp(v).tz_convert(NY) for v in quotes.timestamp]
    if any(s.date() != now.date() or not timedelta(minutes=5) <= now-s <= timedelta(minutes=25) for s in stamps):
        raise ValueError("시세가 지연되었거나 장이 열리지 않았습니다.")
    if len(set(stamps)) != 1:
        raise ValueError("종목별 시세 시점 불일치")
    if signal_date is not None:
        day = pd.Timestamp(signal_date).date().isoformat()
        if not quotes.previous_session.eq(day).all():
            raise ValueError("최신 완료 거래일 일봉과 시세가 일치하지 않습니다.")
