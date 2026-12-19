"""Build dated stock, index and position data without copying any target columns."""
from pathlib import Path
import sys,sqlite3,json
import pandas as pd
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import daily_rank,app,board
from panel import digest

def build(src):
    days=np.load(ROOT/'market_panel.npz')['days'].tolist()
    cols='date symbol asset quarter_end filing_day filing_quality promoter_bp fii_bp dii_bp nifty_50 nifty_500 nifty_bank india_vix n50_pe n50_pb n50_div_yield repo_pct repo_obs inr_per_usd fx_obs'.split()
    d=pd.read_parquet(src,columns=cols,filters=[('sid','>=',3700),('series','=','EQ')])
    m=d.drop_duplicates('date')[['date']+cols[9:]].sort_values('date')
    for k in ('repo_obs','fx_obs'):
        assert (m[k]<=m.date).all()
    m.to_csv(ROOT/'macro.csv',index=False)
    x=d.loc[d.filing_day.notna()&(d.filing_day<d.date)&(d.quarter_end<=d.filing_day),cols[:9]]
    x=x.sort_values(['symbol','date']).drop_duplicates(['symbol','asset','quarter_end','filing_day']+cols[6:9])
    x=x[x.filing_quality.isin([1,2])]
    x=x.drop_duplicates(['symbol','date'],keep='last')
    x.to_parquet(ROOT/'ownership.parquet',compression='zstd',index=False)
    print(len(x),len(m),x.filing_quality.value_counts(),flush=True)
    with sqlite3.connect(':memory:') as db:
        db.execute('create table prices(sym text)')
        hist=daily_rank.History(db,app.DATES)
        frames=[hist.features(i) for i in range(daily_rank.FIRST,len(hist.days))]
        _,fingerprint=daily_rank.score_frames(frames)
        assert fingerprint==digest(board.ROOT/'reference/frozen.json')
    ranks=pd.concat([df.assign(percentile=df.score.rank(pct=True)-.5)[['date','symbol','percentile']] for df in frames])
    assert sorted(ranks.date.astype(str).unique())==[d for d in days if d>'2026-10-26']
    ranks.to_parquet(ROOT/'rank_bridge.parquet',compression='zstd',index=False)
    print(len(ranks))
if __name__=='__main__':build(sys.argv[1])
