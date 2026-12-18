"""Compare rolling forecasts to the original model on matched dates and tickers."""
import sys,json
from pathlib import Path
import numpy as np
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import engine,app,legacy
from pipeline import estimate,labels,load
def metrics(y,r,p,s):
    called=s!='No clear signal'
    return dict(n=len(y),positive_pct=100*(r>0).mean(),actual_up_pct=100*(y>0).mean(),
        direction_accuracy=100*((p>.5)==(y>0)).mean(),brier=((p-(y>0))**2).mean(),
        return_mae_pct=100*abs(y-r).mean(),flat_mae_pct=100*abs(y).mean(),
        calls=int(called.sum()),call_accuracy=100*((s[called]=='Bullish')&(y[called]>0)|
            (s[called]=='Bearish')&(y[called]<0)).mean() if called.any() else None)

def audit(u):
    bars={s:app.history(None,s,app.DATES) for s in engine.BASKET}
    old=json.loads((app.ROOT/'tools/legacy.json').read_text())
    mv=legacy.market_vol([v[:,3] for v in bars.values()])
    rows=[[] for _ in range(3)]
    for sym,b in bars.items():
        run=engine.path(u,sym,app.DATES,app.MODEL)
        prior=legacy.path(b,old,mv)
        c=b[:,3]
        for k in range(3):
            h=k+1
            ix=np.flatnonzero(run['valid'][:-h]&(c[h:]>0))
            ix=ix[prior[-1][ix-20]]
            for t in ix:
                s=engine.forecast(run,c,t)[k]
                ret=c[t+h]/c[t]-1
                rows[k].append([ret,s['estimate']/c[t]-1,s['up'],s['signal'],
                    prior[1][t-20,k].round(2)/c[t]-1,prior[3][t-20,k],
                    abs(c[t+h]-s['estimate'])<=s['margin']+1e-8,200*s['margin']/c[t]])
    results=[]
    for row in rows:
        y,r,p,s,v,q,inside,width=map(np.array,zip(*row))
        results.append(dict(v3=metrics(y,r,p,s),v2=metrics(y,v,q,np.full(len(q),'No clear signal')),
            coverage=inside.mean()*100,width_pct=width.mean()))
        results[-1]['v2'].pop('calls');results[-1]['v2'].pop('call_accuracy')
    return results

def snapshot(u):
    rows=[]
    for s in app.NAMES:
        f,ok=u.features(u.idx[s])
        if ok[-1]:rows.append([v[-1] for v in f.values()])
    x=dict(zip(f,np.array(rows).T))
    res=[]
    for m in load(app.MODEL['folds'][-1]+'.json'):
        parts,p,w=estimate(x,m)
        r=parts.sum(1)
        res.append(dict(n=len(r),positive=int((r>0).sum()),median_move=100*np.median(r),
                        signals=Counter(labels(r,p,m)),probability_range=[p.min(),p.max()]))
    return res
if __name__=='__main__':
    u=engine.Universe()
    result=dict(as_of=app.DATES[-1],tickers=engine.BASKET,matched=audit(u))
    print(json.dumps(result),flush=True)
    result['snapshot']=snapshot(u)
    print(result['snapshot'],flush=True)
    (app.ROOT/'evaluation.json').write_text(json.dumps(result,indent=2))
