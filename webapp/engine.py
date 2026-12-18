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

BASKET='RELIANCE TCS INFY HDFCBANK SBIN ITC MARUTI HINDUNILVR AXISBANK BHARTIARTL'.split()

def market_vol(closes):
    """Trailing five-session RMS of an equal-weight large stock basket."""
    a=np.asarray(closes,float)
    r=a[:,1:]/np.maximum(a[:,:-1],1)-1
    valid=(a[:,1:]>0)&(a[:,:-1]>0)&(abs(r)<.25)
    daily=np.where(valid,r,0).sum(0)/valid.sum(0).clip(1)
    daily[valid.sum(0)<5]=.01
    return np.sqrt(np.convolve(np.r_[np.full(5,.01),daily]**2,np.ones(5)/5,'valid'))

def design(bars,market=None):
    x,v,ok=inputs(bars)
    mv=np.full(len(x),.01) if market is None else market[20:]
    return np.column_stack((x,mv*100)),v,ok
from functools import lru_cache
import lightgbm as lgb

@lru_cache(maxsize=12)
def booster(raw):
    return lgb.Booster(model_str=raw)

def path(bars,model,market=None):
    x,vol,ok=design(bars,market)
    if not len(x):return None
    c=np.asarray(bars,dtype=float)[20:,3]
    predictions=[];scales=[];probs=[]
    for m in model['models']:
        linear=x@np.array(m['ridge'])
        tree=booster(m['point']).predict(x,num_threads=1)
        features=np.column_stack((x,abs(linear-tree)))
        width=booster(m['width']).predict(features,num_threads=1).clip(.1)
        raw=booster(m['direction']).predict(x,raw_score=True,num_threads=1)
        a,b=m['platt']
        probs.append(1/(1+np.exp(-(a*raw+b))))
        predictions.append(c*(1+vol*(linear+tree)/2))
        scales.append(c*vol*width)
    return c,np.array(predictions).T,np.array(scales).T,np.array(probs).T,ok

def interval(run,t,h,model):
    c,pred,scale,_,ok=run
    j=h-1
    ids=np.arange(max(0,t-h-503),t-h+1)
    ids=ids[ok[ids] & (c[ids+h]>0)][-250:]
    err=np.abs(c[ids+h]-pred[ids,j])/scale[ids,j]
    k=ceil(.8*(len(ids)+1))
    q=np.partition(err,k-1)[k-1] if len(ids)>=60 else model['models'][j]['fallback']
    return float(scale[t,j]*q),len(ids)

def signal(move,prob):
    if prob>=.60 and move>0:return 'Bullish'
    if prob<=.40 and move<0:return 'Bearish'
    return 'No clear signal'

def checked_signal(run,t,h):
    """Require historical skill against a flat 50% and observed base rate."""
    c,p,_,probs,ok=run
    j=h-1
    candidate=signal(p[t,j]-c[t],probs[t,j])
    if candidate=='No clear signal':return candidate
    ids=np.arange(max(0,t-h-503),t-h+1)
    ids=ids[ok[ids] & (c[ids+h]>0)][-250:]
    if len(ids)>=100:
        y=c[ids+h]>c[ids]
        if np.mean((probs[ids,j]-y)**2)<np.var(y):
            return candidate
    return 'No clear signal'

def forecast(bars,model,market=None):
    run=path(bars,model,market)
    if run is None or not run[-1][-1]:
        raise ValueError('Needs 21 consecutive EQ closes, a price of at least ₹10, a non-flat latest bar and no 25% jump in the window. Check suspensions or corporate actions.')
    c,p,_,probs,ok=run
    result=[]
    for j in range(3):
        w,n=interval(run,len(c)-1,j+1,model)
        move=float(p[-1,j]/c[-1]-1)*100
        prob=float(probs[-1,j])
        result.append(dict(step=j+1,estimate=round(float(p[-1,j]),2),margin=round(w,2),samples=n,
                           move=move,up=prob,signal=checked_signal(run,len(c)-1,j+1)))
    return result
