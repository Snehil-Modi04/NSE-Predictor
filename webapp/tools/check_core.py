"""Matched, settled walk-forward replay for the core and the optional overnight update."""
import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
from factors import ROOT,Universe
from check_events import baseline,context,read_events
from check_path import paired_interval
from trajectory import direct,market_inputs,project
from forecast_core import ensemble,experts,world,stack
from engine import BASKET

def audit(file,fit=False,latest=False):
    z=np.load(file);a=z['a']
    t,j=a[:,:2].astype(int).T
    if latest:
        import app
        u=app.universe(app.DB,tuple(d for d in z['days'].tolist() if d>=app.DATES[0]))
    else:u=Universe()
    assert u.days==list(z['days']) and list(u.idx)==list(z['syms'])
    folds=json.loads((ROOT/'model.json').read_text())['folds']
    b=baseline(z,folds,u)
    events=read_events([ROOT/'events.csv'])
    offset=np.array([context(d,events)['shift'] for d in u.days])
    mask=t>=u.days.index(folds[0])
    t,j=t[mask],j[mask]
    b=b[mask]
    a=a[mask]
    f=dict(zip(z['names'],a[:,11:].T))
    names=np.array(folds)[np.searchsorted(folds,z['days'][t],side='right')-1]
    vol=f['vol20'].clip(.006,.08)
    p=np.zeros((len(t),3));moves=p.copy();ok=np.zeros_like(p,dtype=bool)
    for day,end in zip(folds,folds[1:]+[None]):
        ix=names==day
        cutoff=u.days.index(end) if end else len(u.days)
        ok[ix]=t[ix,None]+np.arange(1,4)<cutoff
        if end is None:continue
        scores=direct(day,{k:v[ix] for k,v in f.items()},market_inputs(u)[t[ix]])
        p[ix],base,event=project(day,b[ix,:,1],b[ix,:,0],vol[ix],b[ix,:,4][0],scores,offset[t[ix]])
        moves[ix]=base+event
    actual=a[:,[2,5,8]]
    ok&=np.isfinite(actual)
    result=ensemble.apply(u,t,j,f,p,names,b[:,:,4],vol)
    if fit:
        stack.train(folds,u.days,t,stack.predictors(f,p,result),result,p,moves,actual,u.raw_close[t,j],latest)
    stack.blend(f,p,result,names)
    if latest:return
    q=result['new'];change=moves+result['change']
    W=world.data(u)
    pp,dm=ensemble.overnight(W,t,f['beta'],q,result['unit'])
    price=u.raw_close[t,j]
    def arrows(m):
        return np.sign(np.diff(np.rint(100*price[:,None]*(1+m)),axis=1,prepend=np.rint(100*price[:,None])))
    truth=arrows(actual)
    def metrics(mask,prob,m,old,previous_prob):
        res=[]
        pred=arrows(m)
        prev=arrows(old)
        for h in range(3):
            i=mask&ok[:,h]
            if not i.any():res.append(None);continue
            y=actual[i,h]>0; yhat=prob[i,h]>.5
            arrow=(pred[i,h]>0)==(truth[i,h]>0)
            before=(prev[i,h]>0)==(truth[i,h]>0)
            def pct(v):return round(100*float(v.mean()),4) if len(v) else None
            past=(previous_prob[i,h]>.5)==y
            res.append(dict(n=int(i.sum()),dates=len(np.unique(t[i])),hit=pct(y==yhat),
              upRecall=pct(yhat[y]),otherRecall=pct(~yhat[~y]),mae=pct(abs(m[i,h]-actual[i,h])),
              brier=round(float(((y-prob[i,h])**2).mean()),7),binaryArrow=pct(arrow),
              baseline=pct(truth[i,h]<=0),exactArrow=pct(pred[i,h]==truth[i,h]),
              gain95pp=paired_interval(t[i],arrow.astype(float)-before),
              directionGain95pp=paired_interval(t[i],(y==yhat).astype(float)-past),
              arrowVsBaseline95pp=paired_interval(t[i],arrow.astype(float)-(truth[i,h]<=0)),
              meanWeights=np.round(result['weights'][i,h].mean(0),4).tolist()))
        return res
    report={}
    liquid=result['bucket']
    later=t>=u.days.index('2026-01-01')
    for name,ix in [('2025',~later),('2026',later),('basket',np.isin(z['syms'][j],BASKET)),
        ('mapped',np.isin(j,list(u.groups))),('overnight',later&W['active'][t]),
        *[(name,liquid==i) for i,name in enumerate(experts.BUCKETS)]]:
        report[name]=dict(v7=metrics(ix,p,moves,moves,p),core=metrics(ix,q,change,moves,p),
                          activeFraction=float(result['enabled'][ix&ok[:,0]].mean()))
        if name=='overnight':report[name]['preopen']=metrics(ix,pp,change+dm,change,q)
    # Compare the stack before the benchmark-specific serving decision.
    from engine import path
    for symbol in BASKET:
        rows=np.where((j==u.idx[symbol])&ok.all(1))[0]
        if not len(rows):continue
        live=path(u,symbol,u.days,dict(folds=folds))
        core=live['core']
        positions=np.searchsorted(core['t'],t[rows])
        np.testing.assert_array_equal(core['t'][positions],t[rows])
        np.testing.assert_allclose(core['stack_probability'][positions],q[rows],atol=1e-6)
        np.testing.assert_allclose(core['stack_levels'][positions],change[rows],atol=1e-7)
    (ROOT/'core_audit.json').write_text(json.dumps(report,indent=2,allow_nan=False))
if __name__=='__main__':audit(sys.argv[1],fit='--fit' in sys.argv,latest='--latest' in sys.argv)
