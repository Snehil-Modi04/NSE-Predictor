"""Fit the stack on predictions made by earlier deployments only."""
import numpy as np
import json
from functools import lru_cache
from .experts import ROOT,BUCKETS

def predictors(f,p,r):
    q=r['expert']
    # Use paired rolling performance to modulate residuals. Missing experts are neutral.
    gaps=np.where(np.isfinite(q),q-p[:,:,None],0)
    adjusted=gaps*(1+4*r['weights'][:,:,1:])
    shared=np.column_stack([f['rank1'],f['rank5'],f['rank20'],f['ranker5'],f['turnover_rank'],
        f['delivery_rank'],f['location']-.5,f['rsi14']-.5,f['vol_percentile']-.5,
        f['breadth']-.5,f['pe_vs_market'],f['fii_change'],f['promoter_change']])
    shared=np.nan_to_num(shared).clip(-1,1)
    return np.column_stack([p-.5,adjusted.reshape(len(p),-1),r['new']-p,shared])

def correction(m,x):
    dev=(x-np.array(m['avg']))/np.array(m['std'])
    return (dev.clip(-3,3)@np.asarray(m['coef'])+m['offset']).clip(-.045,.045)

def regression(x,y):
    mid=x.mean(0)
    scale=x.std(0).clip(.015)
    z=((x-mid)/scale).clip(-3,3)
    offset=y.mean(0)*.4
    coef=np.linalg.solve(z.T@z+.6*len(x)*np.eye(z.shape[1]),z.T@(y-offset))
    return dict(avg=mid.tolist(),std=scale.tolist(),coef=coef.tolist(),offset=offset.tolist())

def diagnostics(p,m,actual,prices):
    def steps(values):
        cents=np.rint(100*prices[:,None]*(1+values))
        return np.diff(cents,axis=1,prepend=np.rint(prices[:,None]*100))>0
    up=actual>0
    return dict(brier=float(np.mean((p-up)**2)),accuracy=float(np.mean((p>.5)==up)),
                arrow=float(np.mean(steps(m)==steps(actual))),mae=float(np.mean(abs(m-actual))))

def train(dates,days,t,x,r,p,m,actual,prices,latest=False):
    file=ROOT/'stack.json'
    table=json.loads(file.read_text()) if latest else {}
    for d in (dates[-1:] if latest else dates):
        end=days.index(d)
        ok=(t+3<end)&np.isfinite(actual).all(1)&np.isfinite(x).all(1)
        table[d]={}
        for i,name in enumerate(BUCKETS):
            rows=ok&(r['bucket']==i)
            fit=rows&(t+3<end-85)
            val=rows&(t>=end-85)
            if len(np.unique(t[fit]))<100 or val.sum()<500:continue
            model=regression(x[fit],(actual[fit]>0)-p[fit])
            update=correction(model,x[val])
            before=diagnostics(p[val],m[val],actual[val],prices[val])
            after=diagnostics(p[val]+update,m[val]+update*r['unit'][val],actual[val],prices[val])
            accept=(after['brier']<before['brier'] and after['accuracy']>=before['accuracy']
                    and after['arrow']>=before['arrow'] and after['mae']<=before['mae']+.00002)
            table[d][name]=dict(model,enabled=accept,fitEnd=days[max(t[fit])+3],
                through=days[max(t[val])+3],prior=before,candidate=after,rows=int(val.sum()))
    file.with_suffix('.tmp').write_text(json.dumps(table,allow_nan=False))
    file.with_suffix('.tmp').replace(file)
    fitted.cache_clear()

@lru_cache(maxsize=1)
def fitted():
    return json.loads((ROOT/'stack.json').read_text())

def blend(f,p,r,dates):
    x=predictors(f,p,r)
    delta=np.zeros_like(p)
    enabled=np.zeros(len(p),bool)
    for d in np.unique(dates):
        for i,name in enumerate(BUCKETS):
            model=fitted()[str(d)].get(name)
            if not model or not model['enabled']:continue
            if model['through']>=d:raise ValueError('Invalid stack deployment date')
            ix=(dates==d)&(r['bucket']==i)
            delta[ix]=correction(model,x[ix])
            enabled[ix]=True
    q=(p+delta).clip(.01,.99)
    r.update(challenger=r['new'],enabled=enabled,new=q,change=(q-p)*r['unit'])
    return r
