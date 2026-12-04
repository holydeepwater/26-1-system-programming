"""Research-only cross-sectional forecasts and cost-aware walk-forward simulation.

Signals after close t; execution at close t+1. Labels measure t+1 to t+1+h
and are never used until their end date is observable. No broker connection.
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "portfolio"))
sys.path.insert(0, str(ROOT / "scripts"))
from symbol_registry import common_prices
from walk_forward import rebalance, calculate_metrics, run_benchmark

FEATURES = ["return_5", "return_20", "return_60", "sma_gap_20",
            "sma_gap_60", "rsi_14", "volatility_20", "volatility_60",
            "atr_pct", "volume_ratio_20", "bb_position", "drawdown"]


def fit_predict(train, test, method):
    x = train[FEATURES].to_numpy(float)
    y = train["target"].to_numpy(float)
    z = test[FEATURES].to_numpy(float)
    if method == "lightgbm":
        try:
            from lightgbm import LGBMRegressor
        except (ImportError, OSError) as exc:
            raise ValueError("LightGBM 설치 필요: python -m pip install lightgbm (WSL libgomp1 필요할 수 있음)") from exc
        model = LGBMRegressor(n_estimators=100, learning_rate=.05, num_leaves=15,
                              max_depth=4, min_child_samples=30, reg_lambda=1.,
                              random_state=42, n_jobs=2, verbosity=-1,
                              importance_type="gain")
        model.fit(train[FEATURES], y)
        pred = model.predict(test[FEATURES])
        importance = model.feature_importances_.astype(float)
    elif method == "ridge":
        mean, scale = x.mean(axis=0), x.std(axis=0)
        scale[scale < 1e-12] = 1.
        x, z = (x-mean)/scale, (z-mean)/scale
        coef = np.linalg.solve(x.T @ x + 10*np.eye(x.shape[1]), x.T @ (y-y.mean()))
        pred = y.mean() + z @ coef
        importance = np.abs(coef)
    else:
        raise ValueError("지원하지 않는 예측 모델")
    if not np.isfinite(pred).all():
        raise ValueError("모델 예측값 오류")
    return pred, importance / max(float(importance.sum()), 1e-12)


def weights_for(selected, prices, method, reserve, cap):
    weights = pd.Series(0., index=prices.columns)
    budget = min(1-reserve, len(selected)*cap)
    if method == "hrp" and len(selected)>1:
        try:
            from pypfopt import HRPOpt
        except (ImportError, OSError) as exc:
            raise ValueError("HRP 설치 필요: python -m pip install PyPortfolioOpt") from exc
        returns = prices[selected].tail(127).pct_change(fill_method=None).dropna()
        if len(returns)<60 or (returns.std()<=1e-12).any():
            raise ValueError("HRP 위험 추정에 필요한 유효 거래일 부족")
        raw = pd.Series(HRPOpt(returns=returns).optimize()).reindex(selected)
        if not np.isfinite(raw).all() or (raw<0).any() or raw.sum()<=0:
            raise ValueError("HRP 비중 오류")
        # Cap each position; excess stays in cash rather than violating the cap.
        weights.loc[selected] = (raw/raw.sum()*budget).clip(upper=cap)
    else:
        weights.loc[selected] = budget/len(selected)
    return weights


def make_panel(df, tickers, dates, prices, horizon):
    """Align all labels on the execution calendar, not each row's offset."""
    features = df[df.ticker.isin(tickers) & df.date.isin(dates)][["date","ticker"]+FEATURES].copy()
    target = prices.shift(-(horizon+1))/prices.shift(-1)-1
    target = target.rename_axis(index="date",columns="ticker").stack().rename("target").reset_index()
    features = features.merge(target,on=["date","ticker"],how="left",validate="one_to_one")
    end_dates = pd.Series(dates,index=dates).shift(-(horizon+1))
    features["label_end"] = features.date.map(end_dates)
    features[FEATURES] = features[FEATURES].replace([np.inf,-np.inf],np.nan)
    return features.sort_values(["date","ticker"]).reset_index(drop=True)


def run_research(df, tickers, start, end, model="lightgbm", allocation="equal_weight",
                 lookback=252, horizon=21, top_n=3, capital=100000., fee=.001,
                 reserve=.1, cap=.4, rf=.02):
    if not isinstance(tickers,list) or len(set(tickers))!=len(tickers) or not 3<=len(tickers)<=30:
        raise ValueError("3~30개 서로 다른 투자 종목을 선택하세요.")
    if model not in ("lightgbm","ridge") or allocation not in ("equal_weight","hrp"):
        raise ValueError("지원하지 않는 모델/배분 방식")
    if not 126<=lookback<=756 or not 5<=horizon<=63 or not 1<=top_n<=len(tickers):
        raise ValueError("학습 126~756일, 예측/재선정 5~63일, 보유 종목 수 확인")
    if not all(np.isfinite([capital,fee,reserve,cap,rf])) or capital<=0 or not 0<=fee<=.05 or not 0<=reserve<1 or not 0<cap<=1:
        raise ValueError("자본, 비용, 투자 비중 설정 오류")
    if pd.Timestamp(start)>pd.Timestamp(end):
        raise ValueError("검증 시작일이 종료일보다 늦습니다.")
    df = df.copy()
    df["date"] = pd.to_datetime(df.date)
    common = common_prices(df,list(dict.fromkeys(tickers+["SPY"])),end)
    prices = common[tickers]
    dates = prices.index
    first = dates.searchsorted(pd.Timestamp(start))
    if first < lookback+horizon+62 or len(dates)-first < horizon+2:
        raise ValueError("과거 학습 기간이 부족합니다. 학습창+예측기간+60일 이상의 선행 일봉 및 충분한 검증 기간이 필요합니다.")
    if len(dates)-first>2500:
        raise ValueError("검증 기간은 최대 2,500거래일입니다.")
    panel = make_panel(df,tickers,dates,prices,horizon)
    strategies = ("model","momentum")
    shares = {k:np.zeros(len(tickers)) for k in strategies}
    cash = {k:float(capital) for k in strategies}
    histories = {k:[dict(date=dates[first-1],equity=capital,cash=capital,
                    market_value=0.,transaction_cost=0.,turnover=0.,rebalanced=False)] for k in strategies}
    forecasts, windows, importances, scores = [], [], [], []
    for i in range(first,len(dates)):
        scheduled = (i-first)%horizon==0
        px = prices.iloc[i].to_numpy(float)
        if scheduled:
            signal = dates[i-1]
            # Last label available at signal close is from signal-horizon-1.
            last_train = i-horizon-2
            lower = dates[last_train-lookback+1]
            upper = dates[last_train]
            train = panel[(panel.date>=lower)&(panel.date<=upper)&(panel.label_end<=signal)].dropna(subset=FEATURES+["target"])
            test = panel[panel.date==signal].sort_values("ticker").dropna(subset=FEATURES)
            if train.date.nunique()!=lookback or len(train)!=lookback*len(tickers) or len(test)!=len(tickers):
                raise ValueError("학습/예측 팩터 결측 또는 거래일 부족: 시작일, 종목, 데이터 범위를 확인하세요.")
            prediction, importance = fit_predict(train,test,model)
            ranked = test.assign(prediction=prediction).sort_values(["prediction","ticker"],ascending=[False,True])
            mom = test.sort_values(["return_60","ticker"],ascending=[False,True])
            picks = {"model":ranked.ticker.head(top_n).tolist(),"momentum":mom.ticker.head(top_n).tolist()}
            weights = {k:weights_for(picks[k],prices.iloc[:i],allocation,reserve,cap).to_numpy(float) for k in strategies}
            actual = ranked.dropna(subset=["target"])
            if len(actual)==len(tickers):
                ic = actual.prediction.rank().corr(actual.target.rank())
                scores.append(dict(date=signal,rank_ic=ic,
                    rmse=float(np.sqrt(np.mean((actual.prediction-actual.target)**2))),
                    top_return=float(actual.target.head(top_n).mean()),
                    universe_return=float(actual.target.mean())))
            for rank,row in enumerate(ranked.itertuples(index=False),1):
                forecasts.append(dict(signal_date=signal,date=dates[i],ticker=row.ticker,rank=rank,
                   prediction=float(row.prediction),actual_return=float(row.target) if pd.notna(row.target) else None,
                   label_end=row.label_end,selected=rank<=top_n,
                   target_weight=float(weights["model"][tickers.index(row.ticker)])))
            windows.append(dict(date=dates[i],signal_date=signal,training_start=lower,training_end=upper,
                                last_label_end=train.label_end.max(),training_rows=len(train)))
            importances.append(importance)
        for k in strategies:
            cost=turnover=0.
            if scheduled:
                shares[k],cash[k],cost,turnover=rebalance(shares[k],cash[k],px,weights[k],fee)
            mv=float(shares[k]@px)
            histories[k].append(dict(date=dates[i],equity=cash[k]+mv,cash=cash[k],market_value=mv,
                 transaction_cost=cost,turnover=turnover,rebalanced=scheduled))
    results={}
    for k in strategies:
        h=pd.DataFrame(histories[k])
        h["daily_return"]=h.equity.pct_change().fillna(0.)
        h["cumulative_return"]=h.equity/capital-1
        h["drawdown"]=h.equity/h.equity.cummax()-1
        results[k]=dict(history=h,summary=calculate_metrics(h,rf))
    results["benchmark"]=run_benchmark(common["SPY"],dates[first],capital,rf,fee)
    importance=np.mean(importances,axis=0)
    score_frame=pd.DataFrame(scores)
    return dict(results=results,forecasts=pd.DataFrame(forecasts),windows=pd.DataFrame(windows),
                importance=pd.DataFrame({"feature":FEATURES,"importance":importance}).sort_values("importance",ascending=False),
                scores=score_frame,mean_rank_ic=float(score_frame.rank_ic.mean()) if not score_frame.empty else None,
                mean_rmse=float(score_frame.rmse.mean()) if not score_frame.empty else None,
                config=dict(tickers=tickers,start=start,end=end,model=model,allocation=allocation,lookback=lookback,
                    horizon=horizon,top_n=top_n,capital=capital,fee=fee,reserve=reserve,cap=cap,rf=rf),
                actual_start=dates[first],actual_end=dates[-1])
