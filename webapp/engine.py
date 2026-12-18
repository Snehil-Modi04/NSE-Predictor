"""Point-in-time forecast series. Only use the fold deployed as of the selected close."""
from math import ceil
import numpy as np
from factors import Universe
from pipeline import load,estimate,labels

BASKET='RELIANCE TCS INFY HDFCBANK SBIN ITC MARUTI HINDUNILVR AXISBANK BHARTIARTL'.split()

def path(u,sym,days,model):
    j=u.idx[sym]
    f,ok=u.features(j)
    n=len(days)
    start=u.days.index(days[0])
    assert u.days[start:start+n]==days
    valid=ok[start:start+n].copy()
    valid[:np.searchsorted(days,model['folds'][0])]=False
    series=np.full((n,3,5),np.nan)
    limits=np.zeros((n,3,3))
    versions=['']*n
    for day in model['folds']:
        lo=int(np.searchsorted(days,day))
        if lo==n:break
        hi=next((int(np.searchsorted(days,d)) for d in model['folds'] if d>day),n)
        versions[lo:hi]=[day]*(hi-lo)
        ids=np.where(valid[lo:hi])[0]+lo
        if not len(ids):continue
        inputs={k:v[start+ids] for k,v in f.items()}
        for h,m in enumerate(load(day+'.json')):
            assert m['through']<day
            parts,p,w=estimate(inputs,m)
            series[ids,h]=np.column_stack([parts,p,w])
            limits[ids,h]=[m['high'],m['low'],m['fallback']]
    return dict(values=series,limits=limits,valid=valid,versions=versions,
                sector=u.groups.get(j),rank=f['ranker5'][start:start+n],official=u.official[start:start+n],nifty=u.nifty[start:start+n],
                volume=u.a[start:start+n,j,4],delivery=u.a[start:start+n,j,5],
                regime=f['trend_regime'][start:start+n],risk=f['risk_regime'][start:start+n])

def interval(run,c,t,h):
    k=h-1
    ids=np.arange(max(0,t-h-503),t-h+1)
    ids=ids[run['valid'][ids]&(c[ids+h]>0)][-250:]
    past=run['values'][ids,k]
    errors=abs(c[ids+h]/c[ids]-1-past[:,:3].sum(1))/past[:,4]
    q=run['limits'][t,k,2]
    if len(ids)>=60:
        index=ceil(.8*(len(ids)+1))-1
        q=np.partition(errors,index)[index]
    return float(c[t]*run['values'][t,k,4]*q),len(ids)

def forecast(run,c,t):
    if not run['valid'][t]:
        raise ValueError('Needs a close from 2025 onward, 21 consecutive EQ bars, a price of at least ₹10, a non-flat last bar and no 25% jump in the window.')
    steps=[]
    for k,(market,sector,stock,p,scale) in enumerate(run['values'][t]):
        move=market+sector+stock
        high,low,_=run['limits'][t,k]
        signal=str(labels(move,p,dict(high=high,low=low)))
        reason='Passed the historical probability and return checks.'
        if signal=='No clear signal':
            if move==0:reason='No improvement from a nonzero move in tuning.'
            elif (move>0)!=(p>.5):reason='Projected move and direction probability disagree.'
            elif (high>1 if move>0 else low<0):reason='No qualifying threshold in validation.'
            else:reason='Below the validation cutoff for this direction.'
        width,n=interval(run,c,t,k+1)
        steps.append(dict(step=k+1,estimate=round(float(c[t]*(1+move)),2),margin=round(width,2),
              samples=n,move=float(move*100),up=float(p),signal=signal,reason=reason,
              market=float(market*100),sector=float(sector*100),stock=float(stock*100),
              high=float(high) if high<=1 else None,low=float(low) if low>=0 else None))
    return steps
