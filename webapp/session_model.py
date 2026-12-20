"""Aggregate stocks once per session. Targets never enter this module."""
from pathlib import Path
import numpy as np,pandas as pd
ROOT=Path(__file__).resolve().parent

def summarize(u):
    r=u.ret
    o,h,l,c=(u.a[:,:,i] for i in range(4))
    body=c/o-1
    def fraction(b):
        x=np.where(np.isfinite(r),b,np.nan)
        return np.nansum(x,axis=1)/np.maximum(1,np.isfinite(x).sum(axis=1))
    return pd.DataFrame(dict(date=u.days,ret=u.market,breadth=u.context['breadth'],disp=u.context['dispersion'],
        intraday=fraction(body),location=fraction((c-l)/np.maximum(h-l,.01)),
        winners=fraction(r>.03),losers=fraction(r<-.03),green=fraction(body>0)))

def inputs(df):
    dates=pd.DatetimeIndex(df.date)
    a=df[['ret','breadth','disp','intraday','location','winners','losers','green']].copy()
    a['gap']=a.ret-a.intraday
    a['stress']=np.maximum(.5-a.breadth,0)
    a['extreme']=abs(a.breadth-.5)
    a['imbalance']=a.winners-a.losers
    a['divergence']=a.breadth-a.green
    m=pd.concat([a,*[a.rolling(n).mean().add_suffix('_'+str(n)) for n in [3,10,40]],
        a[['ret','breadth']].shift(1).add_suffix('_lag')],axis=1)
    d=dates.day
    cal=pd.DataFrame({'weekday'+str(i):(dates.weekday==i)*1. for i in range(5)})
    cal['first']=d<=3
    cal['last']=dates.days_in_month-d<=3
    cal['break']=np.diff(dates.to_numpy(),prepend=dates[0].to_datetime64()).astype('timedelta64[D]').astype(int)>1
    return m.to_numpy(float).round(7),cal.to_numpy(float)

def score(x,m):
    z=np.nan_to_num((x-m['avg'])/m['std']).clip(-4,4)
    return (z@m['coef']).clip(-.10,.10)

def apply(x,m):
    if 'tree' in m:
        from pipeline import predict_tree
        raw=predict_tree(m['tree'],x)
    else:
        raw=score(x,m)
    return raw.clip(-.12,.12)*m['weight']

def adjustments(days,features,models):
    market,calendar=features
    full=np.column_stack([market,calendar])
    out=np.zeros((len(days),3))
    for day,entries in sorted(models.items()):
        lo=np.searchsorted(days,day)
        if lo>=len(days):break
        for k,entry in enumerate(entries):
            if entry['h']!=k+1 or entry['through']>=day:
                raise ValueError('Invalid session model date or horizon')
            x=full if entry['calendar'] else market
            out[lo:,k]=apply(x[lo:],entry)
    return {'session'+str(k+1):out[:,k] for k in range(3)}

def live(u):
    import json
    models=json.loads((ROOT/'session_models.json').read_text())
    return adjustments(u.days,inputs(summarize(u)),models)
