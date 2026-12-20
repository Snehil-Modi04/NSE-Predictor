"""Audit origin-relative probabilities and visible consecutive arrows separately."""
import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
from check_events import baseline,adjust,context,read_events
from engine import BASKET
from factors import Universe,ROOT
from trajectory import direct,project,market_inputs

def paired_interval(dates,difference,block=10,draws=4000):
    """Resample moving blocks of forecast dates, keeping contemporaneous stocks together."""
    _,idx=np.unique(dates,return_inverse=True)
    counts=np.bincount(idx)
    sums=np.bincount(idx,weights=difference)
    n=len(counts)
    if n<block*2:return None
    rng=np.random.default_rng(141)
    starts=rng.integers(n,size=(draws,(n+block-1)//block))
    ix=(starts[:,:,None]+np.arange(block)).reshape(draws,-1)[:,:n]%n
    gains=100*sums[ix].sum(1)/counts[ix].sum(1)
    return np.quantile(gains,[.025,.975]).round(4).tolist()

def audit(file,base=None,signals=None):
    z=np.load(file)
    a=z['a'];t,j=a[:,:2].astype(int).T;days=z['days'].tolist()
    dates=json.loads((ROOT/'model.json').read_text())['folds']
    if base is None:base=baseline(z,dates)
    u=Universe()
    assert u.days==days and list(u.idx)==list(z['syms'])
    prices=u.raw_close[t,j]
    rows=read_events([ROOT/'events.csv'])
    event=np.array([context(d,rows)['shift'] for d in days])[t]
    vol=a[:,11+list(z['names']).index('vol20')].clip(.006,.08)
    r,p,_,_,slopes=base.transpose(2,0,1)
    old,correction=adjust(p,event[:,None],vol[:,None],slopes)
    move=r+correction
    new=np.full_like(old,np.nan);path=np.full_like(old,np.nan)
    masks=np.zeros_like(old,bool)
    for day,end in zip(dates,dates[1:]):
        ix=np.where((t>=days.index(day))&(t<days.index(end)))[0]
        f=dict(zip(z['names'],a[ix,11:].T))
        steps=direct(day,f,market_inputs(u)[t[ix]]) if signals is None else signals[ix]
        new[ix],central,delta=project(day,p[ix],r[ix],vol[ix],slopes[ix[0]],steps,event[ix])
        path[ix]=central+delta
        masks[ix]=t[ix,None]+np.arange(1,4)<days.index(end)
    totals=a[:,[2,5,8]]
    masks&=np.isfinite(totals)
    def cents(x):return np.rint(100*prices[:,None]*(1+x))
    def differences(x):return np.diff(x,axis=1,prepend=np.rint(prices*100)[:,None])
    actual=differences(cents(totals))
    def report(prob,moves):
        change=differences(cents(moves))
        data={}
        for key,category in [('2025',t<days.index('2026-01-01')),('2026',t>=days.index('2026-01-01')),
             ('all',np.ones(len(t),bool)),('basket',np.isin(z['syms'][j],BASKET))]:
            data[key]=[]
            for k in range(3):
                mask=masks[:,k]&category
                up=totals[:,k]>0
                predicted=prob[:,k]>.5
                def avg(v,subset=mask):return round(float(np.mean(v[subset])*100),5)
                pred=change[:,k]>0
                rise=actual[:,k]>0
                data[key].append(dict(n=int(mask.sum()),dates=len(np.unique(t[mask])),
                    hit=avg(predicted==up),upRecall=avg(predicted,mask&up),downRecall=avg(~predicted,mask&~up),
                    priceDisagreement=avg(predicted!=(moves[:,k]>0)),mae=avg(abs(totals[:,k]-moves[:,k])),
                    brier=avg((prob[:,k]-up)**2)/100,
                    stepHit=avg(pred==rise),stepBaseline=avg(~rise),stepUpRecall=avg(pred,mask&rise),
                    stepDownRecall=avg(~pred,mask&~rise),exact=avg(np.sign(change[:,k])==np.sign(actual[:,k]))))
        return data
    result=dict(previous=report(old,move),path=report(new,path))
    # Use the later period to check whether apparent improvements survive date clustering.
    prior_arrows=differences(cents(move))
    path_arrows=differences(cents(path))
    for k,entry in enumerate(result['path']['2026']):
        ix=masks[:,k]&(t>=days.index('2026-01-01'))
        truth=actual[ix,k]>0
        score=((path_arrows[ix,k]>0)==truth).astype(float)
        previous=(prior_arrows[ix,k]>0)==truth
        entry['stepGainVsPrevious95pp']=paired_interval(t[ix],score-previous)
        entry['stepGainVsBaseline95pp']=paired_interval(t[ix],score-(~truth))
    (ROOT/'path_audit.json').write_text(json.dumps(result,indent=2,allow_nan=False))
if __name__=='__main__':audit(sys.argv[1])
