"""Three direct, pooled regressions. Every feature uses a window ending on the signal date."""
import numpy as np
from math import ceil
NAMES=['constant','r1','r2_5','r6_20','body','gap','location','range','mean_gap','vol','recent_vol','down_1','down_week','stretch','shock','relative_range']
def inputs(bars):
    # Aligned on exchange sessions. An unobserved bar is all zeros.
    bars=np.asarray(bars,dtype=float)
    if len(bars)<21: return np.empty((0,len(NAMES))),np.array([]),np.array([],bool)
    win=np.lib.stride_tricks.sliding_window_view(bars,21,axis=0)
    ok=(win.min(axis=(1,2))>0)
    o,h,l,c=np.maximum(win,1).transpose(1,0,2)
    r=c[:,1:]/c[:,:-1]-1
    vol=np.clip(np.sqrt(np.mean(r*r,axis=1)),.006,.08)
    ok &= (abs(r).max(axis=1)<.25)&(c[:,-1]>=10)&(h[:,-1]>l[:,-1])
    day=r[:,-1]/vol
    m=(c[:,-2]/c[:,-6]-1)/vol/2
    trend=(c[:,-6]/c[:,0]-1)/vol/np.sqrt(15)
    body=(c[:,-1]/o[:,-1]-1)/vol
    gap=(o[:,-1]/c[:,-2]-1)/vol
    pos=(c[:,-1]-l[:,-1])/np.maximum(h[:,-1]-l[:,-1],.01)-.5
    rng=(h-l)/o
    q=(c[:,-1]/c[:,-20:].mean(axis=1)-1)/vol/3
    v5=np.sqrt(np.mean(r[:,-5:]**2,axis=1))/vol
    x=np.column_stack([np.ones(len(day)),day,m,trend,body,gap,pos,rng[:,-1]/vol,q,vol*50,v5,
           np.minimum(day,0),np.minimum(m,0),abs(q),abs(day),rng[:,-1]/np.maximum(.001,rng[:,-20:].mean(axis=1))])
    return x.clip(-6,6),vol,ok

def path(bars,model):
    x,vol,ok=inputs(bars)
    if not len(x): return None
    c=np.asarray(bars,dtype=float)[20:,3]
    pred=c[:,None]*(1+vol[:,None]*(x@np.array(model['weights']).T).clip(-.75,.75))
    return c,pred,c*vol,ok

def interval(run,t,h,model):
    # At close t, the h-step error of t-h has just matured. Never read a later outcome.
    c,pred,scale,ok=run
    ids=np.arange(max(0,t-h-503),t-h+1)
    ids=ids[ok[ids] & (c[ids+h]>0)][-250:]
    err=np.abs(c[ids+h]-pred[ids,h-1])/scale[ids]
    k=ceil(.8*(len(ids)+1))
    q=np.partition(err,k-1)[k-1] if len(ids)>=60 else model['fallback'][h-1]
    return float(scale[t]*q),len(ids)

def forecast(bars,model):
    run=path(bars,model)
    if run is None or not run[3][-1]:
        raise ValueError('Needs 21 consecutive EQ closes, a price of at least ₹10, a non-flat latest bar and no 25% jump in the window. Check suspensions or corporate actions.')
    c,p,s,ok=run
    result=[]
    for h in (1,2,3):
        w,n=interval(run,len(c)-1,h,model)
        result.append(dict(step=h,estimate=round(float(p[-1,h-1]),2),margin=round(w,2),samples=n))
    return result
