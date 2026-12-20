"""Paired event-window comparison against the unchanged v5 forecast."""
import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
from events import adjust,context,read_events,ROOT
from pipeline import load,estimate
from factors import Universe
from peers import radius

def baseline(z,dates,u=None):
    from session_model import live
    session=live(u if u is not None else Universe())
    a=z['a'];t=a[:,0].astype(int);days=z['days'].tolist()
    out=np.full((len(t),3,5),np.nan)
    for day,end in zip(dates,dates[1:]):
        ix=np.where((t>=days.index(day))&(t<days.index(end)))[0]
        f=dict(zip(z['names'],a[ix,11:].T))
        f.update({key:v[t[ix]] for key,v in session.items()})
        for k,m in enumerate(load(day+'.json')):
            parts,p,w=estimate(f,m)
            out[ix,k]=np.column_stack([parts.sum(1),p,w,np.full(len(ix),m['peer']['95']),np.full(len(ix),m['prob_slope'])])
    return out

def compare(file,base=None):
    z=np.load(file)
    a=z['a'];t,j=a[:,:2].astype(int).T;days=z['days'].tolist()
    dates=json.loads((ROOT/'model.json').read_text())['folds']
    if base is None:base=baseline(z,dates)
    rows=read_events([ROOT/'events.csv'])
    ctx=[context(d,rows) for d in days]
    shift=np.array([r['shift'] for r in ctx])[t]
    risk=np.array([r['risk'] for r in ctx])[t]
    vol=a[:,11+list(z['names']).index('vol20')].clip(.006,.08)
    report={}
    for k in range(3):
        h=k+1
        r,p,w,q,slope=base[:,k].T
        y=a[:,3*h-1]
        valid=np.isfinite(y+p)
        mask=np.zeros(len(y),bool)
        for d,e in zip(dates,dates[1:]):
            mask|=(t>=days.index(d))&(t+h<days.index(e))&valid
        new,correction=adjust(p,shift,vol,slope)
        move=r+correction
        width=np.zeros(len(t))
        err=abs(y-r)/w
        for stock in np.unique(j[valid]):
            ids=np.where((j==stock)&valid)[0]
            focus=ids[(risk[ids]>0)|(shift[ids]!=0)]
            for i in focus:
                past=ids[(t[ids]<=t[i]-h)&(t[ids]>=t[i]-h-503)][-250:]
                width[i]=w[i]*radius(err[past],q[i])
        def score(ix):
            def metrics(prob,price,margin):
                errors=abs(price[ix]-y[ix])
                miss=errors-margin[ix]
                return dict(hit=100*((prob[ix]>.5)==(y[ix]>0)).mean(),mae=100*errors.mean(),
                    brier=((prob[ix]-(y[ix]>0))**2).mean(),
                    coverage=100*(miss<=0).mean(),width=200*margin[ix].mean(),
                    intervalScore=100*(2*margin[ix]+40*miss.clip(min=0)).mean())
            return dict(dates=len(np.unique(t[ix])),n=int(ix.sum()),v5=metrics(p,r,width),
                        events=metrics(new,move,width*(1+risk)))
        report[h]={name:score(ix&mask) for name,ix in [('festival',shift!=0),('policy',risk>0)]}
        report[h]['all']={n:{key:row[key] for key in ('hit','mae','brier')} for n,row in score(mask).items() if isinstance(row,dict)}
        print(h,report[h],flush=True)
    (ROOT/'event_audit.json').write_text(json.dumps(report,indent=2,allow_nan=False))
if __name__=='__main__':compare(sys.argv[1])
