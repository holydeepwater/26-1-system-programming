"""Long synthetic data for reproducible demos, never overwrite downloaded prices."""
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "data/processed/demo_market_data.csv"

def main():
    if DEST.is_file():
        return
    rng = np.random.default_rng(42)
    dates = pd.bdate_range("2021-01-01", periods=1000)
    market = rng.normal(.00025, .009, len(dates))
    records = []
    for row in pd.read_csv(ROOT / "data/symbols.csv").itertuples(index=False):
        price = 100.0 + 10 * row.stock_id
        drift = .0001 + row.stock_id * .00002
        for i, day in enumerate(dates):
            op = price
            price *= np.exp(drift + .65 * market[i] + rng.normal(0,.008))
            high = max(op,price)*(1+rng.uniform(0,.008))
            low = min(op,price)*(1-rng.uniform(0,.008))
            records.append(dict(date=day.strftime("%Y-%m-%d"),stock_id=row.stock_id,ticker=row.ticker,currency="USD",open=op,high=high,low=low,close=price,adj_close=price,volume=int(rng.integers(100000,1000000)),price_cents=round(price*100),daily_return=price/op-1))
    DEST.parent.mkdir(parents=True,exist_ok=True)
    tmp=DEST.with_suffix(".tmp")
    pd.DataFrame(records).sort_values(["date","stock_id"]).to_csv(tmp,index=False)
    tmp.replace(DEST)
    print("Synthetic demo generated:", DEST)
if __name__=="__main__":
    main()
