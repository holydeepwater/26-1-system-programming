"""Optional Qlib and FinRL research worker. Run in separate local virtual environments."""
import argparse
import json
import sys
from pathlib import Path
import numpy as np
import pandas as pd

def clean(x):
    if isinstance(x,dict):return {str(k):clean(v) for k,v in x.items()}
    if isinstance(x,(list,tuple)):return [clean(v) for v in x]
    if isinstance(x,np.generic):return clean(x.item())
    if isinstance(x,float) and not np.isfinite(x):return None
    if isinstance(x,pd.Timestamp):return x.isoformat()
    return x

def qlib_run(df,b,work):
    import qlib
    from qlib.data import D
    from qlib.contrib.data.loader import Alpha158DL
    from lightgbm import LGBMRegressor
    tickers=b["tickers"]
    dates=pd.DatetimeIndex(sorted(df.date.unique()))
    # Qlib local binary format: first float is calendar start offset.
    provider=work/"provider"
    for folder in ("calendars","instruments","features"):
        (provider/folder).mkdir(parents=True,exist_ok=True)
    (provider/"calendars/day.txt").write_text("\n".join(dates.strftime("%Y-%m-%d"))+"\n")
    (provider/"instruments/all.txt").write_text("".join(f"{t}\t{dates[0]:%Y-%m-%d}\t{dates[-1]:%Y-%m-%d}\n" for t in tickers))
    for t in tickers:
        g=df[df.ticker==t].set_index("date").reindex(dates)
        ratio=g.adj_close/g.close
        dest=provider/"features"/t.lower()
        dest.mkdir(exist_ok=True)
        for field,values in {"open":g.open*ratio,"high":g.high*ratio,"low":g.low*ratio,"close":g.adj_close,"volume":g.volume/ratio}.items():
            np.r_[0,values.to_numpy(float)].astype("<f4").tofile(dest/(field+".day.bin"))
    qlib.init(provider_uri=str(provider),region="us",kernels=1,expression_cache=None,dataset_cache=None)
    # Yahoo daily OHLCV has no actual VWAP; exclude that feature, do not fabricate it.
    expressions,names=Alpha158DL.get_feature_config({"kbar":{},"price":{"windows":[0],"feature":["OPEN","HIGH","LOW"]},"rolling":{}})
    factors=D.features(tickers,expressions,start_time=str(dates[0].date()),end_time=str(dates[-1].date()),freq="day")
    factors.columns=names
    factors=factors.reset_index().rename(columns={"instrument":"ticker","datetime":"date"})
    factors.date=pd.to_datetime(factors.date)
    factors[names]=factors[names].replace([np.inf,-np.inf],np.nan)
    prices=df.pivot(index="date",columns="ticker",values="adj_close").reindex(index=dates,columns=tickers)
    horizon=int(b["horizon"])
    target=(prices.shift(-horizon-1)/prices.shift(-1)-1).rename_axis(index="date",columns="ticker").stack().rename("target").reset_index()
    panel=factors.merge(target,on=["date","ticker"],how="left")
    label_end=pd.Series(dates,index=dates).shift(-horizon-1)
    panel["label_end"]=panel.date.map(label_end)
    start=pd.Timestamp(b["start"]);end=pd.Timestamp(b["end"])
    first=dates.searchsorted(start)
    if first<252+horizon+62:raise ValueError("Qlib: 학습용 선행 데이터 부족")
    outputs=[];importance=[];windows=[]
    for i in range(first,len(dates),horizon):
        signal=dates[i-1]
        if dates[i]>end:break
        last=i-horizon-2
        lo=dates[last-251];hi=dates[last]
        train=panel[(panel.date>=lo)&(panel.date<=hi)&(panel.label_end<=signal)].dropna(subset=["target"])
        test=panel[panel.date==signal].sort_values("ticker")
        if len(train)<252*len(tickers)*.9 or len(test)!=len(tickers):raise ValueError("Qlib 데이터 부족")
        model=LGBMRegressor(n_estimators=80,num_leaves=15,max_depth=4,learning_rate=.05,n_jobs=2,verbosity=-1,random_state=42,importance_type="gain")
        model.fit(train[names],train.target)
        pred=model.predict(test[names])
        ranked=test.assign(prediction=pred).sort_values(["prediction","ticker"],ascending=[False,True])
        for rank,row in enumerate(ranked.itertuples(index=False),1):
            outputs.append(dict(date=str(signal.date()),ticker=row.ticker,rank=rank,prediction=float(row.prediction),actual_return=float(row.target) if pd.notna(row.target) else None))
        gain=model.feature_importances_.astype(float);importance.append(gain/max(gain.sum(),1e-12))
        windows.append(dict(date=str(signal.date()),training_start=str(lo.date()),training_end=str(hi.date()),last_label_end=str(train.label_end.max().date()),rows=len(train)))
    if not outputs:raise ValueError("검증 구간 없음")
    out=pd.DataFrame(outputs)
    scores=[]
    for day,g in out.groupby("date"):
        if g.actual_return.notna().all():
            scores.append(dict(date=day,rank_ic=g.prediction.rank().corr(g.actual_return.rank()),rmse=float(np.sqrt(((g.prediction-g.actual_return)**2).mean()))))
    return dict(framework="Microsoft Qlib",factor_count=len(names),factor_names=names,forecasts=outputs,windows=windows,scores=scores,importance=[dict(feature=n,importance=float(v)) for n,v in sorted(zip(names,np.mean(importance,axis=0)),key=lambda x:-x[1])],factor_sample=factors.tail(10)[["date","ticker"]+names[:8]].to_dict("records"))

def load_finrl_environment():
    """Load the installed official FinRL environment without finrl.__init__.

    The stock environment is standalone; the package initializer imports
    unrelated broker and market-data integrations with conflicting dependencies.
    """
    from importlib.metadata import distribution
    from importlib.util import spec_from_file_location, module_from_spec
    dist = distribution("finrl")
    source = Path(dist.locate_file("finrl/meta/env_stock_trading/env_stocktrading.py"))
    if not source.is_file():
        raise ImportError("FinRL StockTradingEnv source not found: " + str(source))
    name = "_quant_lab_finrl_stocktrading"
    spec = spec_from_file_location(name, source)
    if spec is None or spec.loader is None:
        raise ImportError("Cannot load official FinRL stock environment")
    module = module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(name, None)
        raise
    return module.StockTradingEnv


def finrl_run(df,b,work):
    StockTradingEnv = load_finrl_environment()
    from stable_baselines3 import PPO,SAC
    import torch
    torch.set_num_threads(2)
    tickers=sorted(b["tickers"]);n=len(tickers)
    features=["return_5","return_20","rsi_14","volatility_20","sma_gap_20"]
    # FinRL trades at the current close; lag every indicator by one day.
    df=df.sort_values(["ticker","date"]).copy()
    for c in features:df[c]=df.groupby("ticker")[c].shift(1)
    df["close"]=df.adj_close
    df=df.dropna(subset=features)
    df=df[df.ticker.isin(tickers)]
    counts=df.groupby("date").ticker.nunique()
    df=df[df.date.isin(counts[counts==n].index)]
    df=df.rename(columns={"ticker":"tic"})
    df.date=df.date.dt.strftime("%Y-%m-%d")
    split=b["start"];end=b["end"]
    train=df[df.date<split];test=df[(df.date>=split)&(df.date<=end)]
    if train.date.nunique()<252 or test.date.nunique()<30:raise ValueError("FinRL: 학습 252일 및 검증 30일 이상 필요")
    def env(frame):
        frame=frame.sort_values(["date","tic"]).copy()
        frame.index=pd.factorize(frame.date)[0]
        return StockTradingEnv(df=frame,stock_dim=n,hmax=100,initial_amount=float(b["capital"]),num_stock_shares=[0]*n,buy_cost_pct=[float(b["fee"])]*n,sell_cost_pct=[float(b["fee"])]*n,reward_scaling=1e-4,state_space=1+2*n+len(features)*n,action_space=n,tech_indicator_list=features,make_plots=False,print_verbosity=100000)
    algorithm=b["algorithm"]
    train_env=env(train)
    cls={"ppo":PPO,"sac":SAC}[algorithm]
    kwargs={"n_steps":256,"batch_size":64} if algorithm=="ppo" else {"learning_starts":100,"batch_size":64,"buffer_size":50000}
    model=cls("MlpPolicy",train_env,seed=42,device="cpu",verbose=0,**kwargs)
    model.learn(total_timesteps=int(b["steps"]))
    evaluation=env(test)
    obs,_=evaluation.reset(seed=42)
    equity=[dict(date=evaluation.date_memory[0],equity=float(evaluation.asset_memory[0]),transaction_cost=0.)]
    actions=[]
    while True:
        action,_=model.predict(obs,deterministic=True)
        old_cost=float(evaluation.cost)
        obs,reward,done,truncated,_=evaluation.step(action)
        if done or truncated:break
        equity.append(dict(date=evaluation.date_memory[-1],equity=float(evaluation.asset_memory[-1]),transaction_cost=float(evaluation.cost)-old_cost))
        actions.append(dict(date=evaluation.date_memory[-2],**{t:int(v) for t,v in zip(tickers,evaluation.actions_memory[-1])}))
    h=pd.DataFrame(equity)
    h["drawdown"]=h.equity/h.equity.cummax()-1
    ret=h.equity.pct_change().dropna()
    spy=pd.read_csv(work/"spy.csv").set_index("date").adj_close.reindex(h.date)
    if spy.isna().any():raise ValueError("SPY 거래일 불일치")
    h["benchmark"]=float(b["capital"])/(1+float(b["fee"]))*spy.to_numpy()/float(spy.iloc[0])
    return dict(framework="FinRL",algorithm=algorithm,training_start=train.date.min(),training_end=train.date.max(),test_start=test.date.min(),test_end=test.date.max(),actual_steps=model.num_timesteps,history=h.to_dict("records"),actions=actions,summary=dict(total_return=float(h.equity.iloc[-1]/float(b["capital"])-1),benchmark_return=float(h.benchmark.iloc[-1]/float(b["capital"])-1),max_drawdown=float(h.drawdown.min()),sharpe_ratio=float((ret.mean()*252-.02)/(ret.std()*np.sqrt(252))) if ret.std()>0 else None,total_transaction_cost=float(h.transaction_cost.sum()),trades=int(evaluation.trades)))

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("kind",choices=["qlib","finrl"])
    parser.add_argument("directory")
    args=parser.parse_args()
    work=Path(args.directory).resolve()
    b=json.loads((work/"config.json").read_text())
    df=pd.read_csv(work/"input.csv",parse_dates=["date"])
    result=(qlib_run if args.kind=="qlib" else finrl_run)(df,b,work)
    (work/"result.json").write_text(json.dumps(clean(result),allow_nan=False),encoding="utf-8")
