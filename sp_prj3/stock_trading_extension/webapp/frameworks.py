"""Local framework adapters. No credentials or generated code are passed through the web API."""
import json
import subprocess
import tempfile
from pathlib import Path
import pandas as pd
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
ENVS=Path.home()/"venvs"
RUNTIME=ROOT/"runtime"/"framework_research"

def status():
    return {k:(ENVS/("quant_"+k)/"bin"/("rdagent" if k=="rdagent" else "python")).is_file() for k in ("qlib","finrl","rdagent")}

def run_framework(kind,df,b):
    from symbol_registry import common_prices
    if kind not in ("qlib","finrl"):raise ValueError("지원하지 않는 프레임워크")
    python=ENVS/("quant_"+kind)/"bin"/"python"
    if not python.is_file():raise ValueError(f"별도 환경 ~/venvs/quant_{kind} 설치 필요")
    tickers=b["tickers"]
    if not isinstance(tickers,list) or not 3<=len(tickers)<=15 or len(set(tickers))!=len(tickers) or any(not isinstance(t,str) for t in tickers):raise ValueError("3~15개 종목 선택")
    start=pd.Timestamp(b["start"]);end=pd.Timestamp(b["end"])
    if start>=end:raise ValueError("검증 기간 확인")
    df=df.copy();df.date=pd.to_datetime(df.date)
    common=common_prices(df,list(dict.fromkeys(tickers+["SPY"])),end)
    if len(common)>2500:raise ValueError("전체 데이터 최대 2500거래일")
    cfg=dict(tickers=tickers,start=str(start.date()),end=str(end.date()),horizon=int(b.get("horizon",21)),algorithm=b.get("algorithm","ppo"),steps=int(b.get("steps",2048)),capital=float(b.get("capital",100000)),fee=float(b.get("fee",.001)))
    if not 5<=cfg["horizon"]<=63 or cfg["algorithm"] not in ("ppo","sac") or not 1024<=cfg["steps"]<=20000 or not np.isfinite([cfg["capital"],cfg["fee"]]).all() or cfg["capital"]<=0 or not 0<=cfg["fee"]<=.05:raise ValueError("연구 설정 범위 오류")
    RUNTIME.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=RUNTIME) as tmp:
        work=Path(tmp)
        df[df.ticker.isin(tickers)&df.date.isin(common.index)].to_csv(work/"input.csv",index=False)
        common[["SPY"]].rename(columns={"SPY":"adj_close"}).to_csv(work/"spy.csv",index_label="date",date_format="%Y-%m-%d")
        (work/"config.json").write_text(json.dumps(cfg))
        try:
            subprocess.run([str(python),str(ROOT/"strategies/framework_worker.py"),kind,str(work)],cwd=work,check=True,capture_output=True,text=True,timeout=900)
        except subprocess.CalledProcessError as exc:
            raise ValueError(f"{kind} 실행 오류: "+(exc.stderr or exc.stdout or "")[-2500:]) from exc
        except subprocess.TimeoutExpired as exc:
            raise ValueError("연구 실행 제한 시간 초과") from exc
        return json.loads((work/"result.json").read_text())

def rdagent_report():
    # Read only explicitly exported text log; never execute arbitrary agent-generated files.
    path=RUNTIME/"rdagent"/"run.log"
    if not path.is_file():return {"available":False,"log":"","artifacts":[]}
    with path.open("rb") as f:
        f.seek(max(0,path.stat().st_size-24000));log=f.read().decode("utf-8",errors="replace")
    import re
    log=re.sub(r"(?i)(?:sk-[A-Za-z0-9_-]{12,}|(?:api[_ -]?key|authorization)\s*[:=]\s*\S+)","[REDACTED]",log)
    return {"available":True,"log":log,"artifacts":["run.log"],"modified":path.stat().st_mtime}
