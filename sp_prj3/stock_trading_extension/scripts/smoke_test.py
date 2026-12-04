"""Network-free smoke test of the existing API/engine on deterministic synthetic data."""
import json
import sys
from pathlib import Path
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.generate_demo_data import main
main()
from webapp.api import handle,clean
meta=handle("meta",{})
assert "sample" in meta["sources"]
cfg=json.loads((ROOT/"examples/momentum.json").read_text())
assert handle("validate_strategy",{"strategy":cfg})["valid"]
df=pd.read_csv(ROOT/"data/processed/demo_market_data.csv")
dates=sorted(df.date.unique())
r=handle("backtest",{"source":"sample","strategy":cfg,"start":dates[300],"end":dates[-1],"capital":100000,"fee":.001})
assert r["summary"]["trading_days"]>100
assert np.isfinite(r["summary"]["final_equity"])
assert (r["history"].equity>0).all()
assert (r["history"].transaction_cost>=0).all()
assert (r["trades"].signal_date<r["trades"].date).all()
json.dumps(clean(r),allow_nan=False)
print("PASS: sample meta, strategy validation, backtest, costs, signal chronology, JSON")
