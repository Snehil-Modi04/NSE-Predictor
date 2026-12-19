"""Only apply share-unit changes as of their effective session."""
from pathlib import Path
import numpy as np
import csv
from datetime import date
ROOT=Path(__file__).resolve().parent
CUTOFF='2026-10-26'

def overrides(days,source=None):
    """Optional end-of-day, verified split or bonus factors. Never infer from a drop."""
    path=source or ROOT/'local'/'actions.csv'
    if not path.exists():return {}
    out={}
    seen=set()
    with path.open(encoding='utf-8-sig') as file:
        reader=csv.DictReader(file)
        if not {'date','symbol','shares_after','shares_before'}<=set(reader.fieldnames or []):
            raise ValueError('Expected date,symbol,shares_after,shares_before in actions.csv')
        for row in reader:
            day=(row['date'] or '').strip()
            symbol=(row['symbol'] or '').strip().upper()
            after,before=float(row['shares_after'] or 0),float(row['shares_before'] or 0)
            key=(day,symbol)
            if (date.fromisoformat(day).isoformat()!=day or day<=CUTOFF or not symbol
                    or not 0<after<np.inf or not 0<before<np.inf or not 0<after/before<np.inf
                    or after==before or key in seen or (day<=days[-1] and day not in days)):
                raise ValueError('Invalid or duplicate share adjustment: '+str(key))
            seen.add(key)
            if day in days:out[key]=after/before
    return out

def apply(a,ratios,flags):
    """Raw price times factor and volume divided by factor preserve turnover."""
    mult=np.cumprod(ratios,axis=0)
    a[:,:,:4]*=mult[:,:,None]
    a[:,:,4]/=mult
    a[:,:,5][(flags&2)!=0]=np.nan
    a[(flags&5)!=0]=np.nan
    return mult

def clean(a,days,idx,extra):
    with np.load(ROOT/'quality.npz') as z:
        ratios=z['factor'];flags=z['flags']
        if z['syms'].tolist()!=list(idx) or z['days'].tolist()!=days[:len(flags)]:
            raise ValueError('Quality metadata does not match market_panel.npz')
    if extra:
        ratios=np.pad(ratios,((0,len(extra)),(0,0)),constant_values=1)
        tail=np.tile(flags[-1]&4,(len(extra),1))
        for t,(_,rows) in enumerate(extra):
            for sym,*row in rows:
                if sym in idx and len(row)>6 and row[6] is not None:
                    j=idx[sym]
                    if abs(row[6]/100-a[len(flags)+t-1,j,3])>.0101:tail[t,j]|=1
        flags=np.vstack([flags,tail])
    # After the source adjustment archive ends, quarantine unverified discontinuities.
    start=max(1,np.searchsorted(days,CUTOFF,side='right'))
    abrupt=np.abs(a[start:,:,3]/a[start-1:-1,:,3]-1)>=.25
    flags[start:]|=abrupt.astype(np.uint8)
    for (day,sym),factor in overrides(days).items():
        if sym in idx:
            k=(days.index(day),idx[sym])
            previous=a[k[0]-1,k[1],3]
            current=a[k[0],k[1],3]
            if np.isfinite(previous) and previous>0 and abs(current*factor/previous-1)>=.25:
                raise ValueError(f'Unresolved adjusted jump for {sym} on {day}. Check shares_after and shares_before.')
            ratios[k]=factor
            flags[k]&=254
    return apply(a,ratios,flags),flags

def target(c,h):
    """Require an observable clean path. Do not select labels by future gain/loss."""
    y=np.full(len(c),np.nan)
    ok=np.isfinite(c)&(c>0)
    complete=np.lib.stride_tricks.sliding_window_view(ok,h+1).all(1)
    i=np.flatnonzero(complete)
    y[i]=c[i+h]/c[i]-1
    return y
