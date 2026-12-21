"""Walk-forward event study using only the first observed version of each cluster."""
from contextlib import closing
from datetime import datetime
import numpy as np
import market
import news_engine

def observations(db,u):
    cutoffs=np.array([datetime.fromisoformat(d+'T15:30:00+05:30').timestamp() for d in u.days])
    seen=set()
    for row in db.execute("SELECT * FROM story WHERE priority=1 ORDER BY available,id"):
        sym=row['symbol']
        if sym not in u.idx or row['cluster'] in seen:continue
        seen.add(row['cluster'])
        i=int(np.searchsorted(cutoffs,row['available'],side='right'))
        if not i or i+3>=len(cutoffs):continue
        if row['published'] and cutoffs[i]-row['published']>4*86400:continue
        c=u.a[i:i+4,u.idx[sym],3]
        market_return=np.cumprod(1+u.nifty[i+1:i+4])-1
        if not np.isfinite(market_return).all() or not np.isfinite(c).all() or min(c)<=0:continue
        yield i,sym,row['category'],row['tone'],c[1:]/c[0]-1-market_return

def study(rows):
    # Combine overlapping company events on the same origin into one observation.
    groups={}
    for i,sym,kind,tone,y in rows:
        x,target=groups.setdefault((i,sym),(np.zeros(6),y))
        x[0]=1
        x[1]+=tone
        x[2:]=np.maximum(x[2:],[kind==k for k in ('Approval','Results','Order or contract','Credit risk')])
    if not groups:return {'settled':0}
    t=np.array([k[0] for k in groups])
    x=np.array([v[0] for v in groups.values()]).clip(-1,1)
    y=np.array([v[1] for v in groups.values()])
    results=[]
    for day in np.unique(t):
        train=t+3<day
        if train.sum()<500 or len(np.unique(t[train]))<120:continue
        X=x[train]
        coef=np.linalg.solve(X.T@X+50*np.eye(X.shape[1]),X.T@y[train])
        actual=y[t==day]
        pred=x[t==day]@coef
        results.append([abs(actual).mean(0),abs(actual-pred).mean(0)])
    report=dict(settled=len(groups),tested_dates=len(results))
    if results:
        base,model=np.mean(results,axis=0)
        report.update(zero_excess_mae=base.tolist(),ridge_mae=model.tolist())
    return report

if __name__=='__main__':
    import app,sqlite3
    app.init()
    with closing(sqlite3.connect(app.DB)) as db:
        days=tuple(app.calendar(db))
    with closing(news_engine.connect()) as db:
        print(study(observations(db,app.universe(app.DB,days))))
