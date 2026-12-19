"""Offline reconstruction from source history and the 38 archived full NSE files."""
import sys,zipfile,json
from pathlib import Path
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import market

def build(src,raw):
    cols='date sid asset symbol series open_paise high_paise low_paise close_paise adj_factor action_review volume delivery_bp turnover_inr fund_hint'.split()
    frame=pd.read_parquet(src,columns=cols,filters=[('sid','>=',5157),('sid','<=',5409)])
    with zipfile.ZipFile(ROOT/'daily.zip') as archive:
        ds,_=json.loads(archive.read('info'))
    dates=sorted(frame.date.astype(str).unique())
    assert len(dates)==253 and dates[-1]=='2026-10-26'
    patch=dict(market.parse(f.read_bytes()) for f in raw.glob('archives*full*.csv'))
    assert sorted(patch)==ds[ds.index(dates[-1])+1:]
    # Align historical changes by asset. Continue each series under its last known name.
    last=frame.sort_values('sid').drop_duplicates('asset',keep='last')
    keys=last.set_index('asset').symbol
    keys=keys[~keys.duplicated(keep='last')]
    frame=frame[frame.asset.isin(keys.index)]
    symbols=sorted(set(keys)|set().union(*(d.keys() for d in patch.values())))
    index={k:i for i,k in enumerate(symbols)}
    days=dates+sorted(patch)
    n=len(symbols)
    a=np.full((len(days),n,8),np.nan)
    c=np.full(a.shape[:2],np.nan)
    flag=np.zeros(c.shape,bool)
    i=frame.sid.to_numpy(int)-5157
    j=frame.asset.map(keys).map(index).to_numpy()
    assert not pd.DataFrame({'i':i,'j':j}).duplicated().any()
    a[i,j,:4]=frame[cols[5:9]].to_numpy()
    a[i,j,4]=frame.volume
    a[i,j,5]=frame.delivery_bp/10000
    a[i,j,6]=frame.turnover_inr
    c[i,j]=frame.close_paise/frame.adj_factor*frame.asset.map(last.set_index('asset').adj_factor)
    flag[i,j]=frame.action_review
    fund=last.set_index('asset').fund_hint.reindex(keys.index)
    banned=keys[fund].tolist()
    # Only the last historical day is used as a signal in the parity audit.
    mask=frame.series.ne('EQ')&(i==252)
    a[i[mask],j[mask],:4]=np.nan
    for k,d in enumerate(sorted(patch),253):
        for s,row in patch[d].items():
            a[k,index[s]]=row
        c[k]=a[k,:,3]
    # Drop columns unnecessary before the lookback for daily indicators.
    a[:231,:,:]=np.nan
    np.savez_compressed(ROOT/'rank_seed.npz',days=days,syms=symbols,a=a,c=c,flag=flag,banned=banned)
if __name__=='__main__':build(*map(Path,sys.argv[1:]))
