"""Causal, cross-sectional and sequence experts shared by training and inference."""
from functools import lru_cache
from pathlib import Path
import json
import numpy as np
import pandas as pd
from scipy.special import expit

ROOT=Path(__file__).resolve().parents[1]
BUCKETS=('Thin','Regular','Liquid')
NAMES=('Path','Liquidity','Sector','Peer network','Temporal network')
KEYS='rank1 rank5 rank20 rank60 rank120 turnover_rank delivery_rank beta sector_beta sector1 body gap location range stock1 residual1 relative5 vol20 rel_volume5 signed_volume20 drawdown20 rsi14 market1 market5 market20 breadth breadth10 dispersion trend_strength vol_percentile india_vix vix5 bank_excess ranker5'.split()

def prepare(u):
    if hasattr(u,'expert_panel'):return u.expert_panel
    def trailing(x,n):
        return pd.DataFrame(x).rolling(n,min_periods=n).mean().to_numpy(dtype='f')
    # Same-day turnover ranks use only stocks observed that day.
    flow=trailing(u.ranks['turnover_rank'],20)
    bucket=np.where(np.isfinite(flow),np.digitize(flow,[-.2,.2]),-1)
    market=u.market[:,None]
    r=u.ret
    ids=np.array(sorted(u.groups))
    # Rebuild the graph every 21 trading sessions using the preceding 120.
    residual=r-market
    graph=np.full_like(r,np.nan,dtype='f')
    strength=graph.copy()
    links={}
    for i in range(120,len(r),21):
        z=residual[i-120:i]
        n=np.isfinite(z).sum(0)
        z=np.nan_to_num(z-np.nansum(z,0)/np.maximum(1,n))
        z/=np.maximum(1e-8,np.sqrt((z*z).sum(0)))
        corr=z.T@z[:,ids]
        corr[n<90]=0
        corr[:,n[ids]<90]=0
        corr[ids,np.arange(len(ids))]=0
        top=np.argpartition(corr,-5,axis=1)[:,-5:]
        weights=np.take_along_axis(corr,top,axis=1)
        weights=np.where(weights>.15,weights,0)
        neighbours=ids[top]
        links[i]=(neighbours,weights)
        rr=residual[i:i+21,neighbours]
        total=(np.isfinite(rr)*weights).sum(2)
        graph[i:i+21]=np.nansum(rr*weights,2)/np.where(total>0,total,np.nan)
        strength[i:i+21]=total/5
    u.expert_panel=(bucket,graph,trailing(graph,5),strength,links)
    return u.expert_panel

def neighbours(u,t,j):
    links=prepare(u)[-1]
    key=t-(t-120)%21
    if key not in links:return []
    ids,w=links[key]
    names=list(u.idx)
    return [names[i] for v,i in sorted(zip(w[j],ids[j]),reverse=True) if v>0]

def features(u,t,j,f):
    bucket,peer,peer5,strength,_=prepare(u)
    x=np.column_stack([f[k] for k in KEYS]).astype('f')
    g=np.column_stack([peer[t,j],peer5[t,j],strength[t,j],
                       peer[t,j]-f['residual1'],peer[t,j]*f['beta']])
    # Six causal windows compress the preceding 60 sessions for a joint neural net.
    channels=[u.ret,u.ranks['rank1'],u.ranks['turnover_rank'],u.ranks['delivery_rank'],peer]
    seq=[]
    for a in channels:
        p=np.vstack((np.zeros((1,a.shape[1])),np.nancumsum(a.astype(float),axis=0)))
        for lo,hi in zip([0,1,3,7,15,30],[1,3,7,15,30,60]):
            seq.append(((p[t+1-lo,j]-p[np.maximum(0,t+1-hi),j])/(hi-lo)).astype('f'))
    groups=np.array([u.groups.get(k,'') for k in range(len(u.idx))])
    return x,g.astype('f'),np.column_stack(seq),bucket[t,j],groups[j]

def normal(x,s):
    return np.nan_to_num((x-np.asarray(s[0],'f'))/np.asarray(s[1],'f'),posinf=0,neginf=0).clip(-4,4)

def design(x,g,seq,scale):
    a,b,c=[normal(v,s) for v,s in zip((x,g,seq),scale)]
    return np.c_[a,np.ones(len(a),'f')],np.c_[a,b,np.ones(len(a),'f')],np.c_[c,a[:,[0,1,12,17,22,25,29]]]

def network(x,m):
    a,b,c,d=[np.array(p,'f') for p in m]
    return expit(np.tanh(x@a+b)@c+d)

@lru_cache(maxsize=1)
def models():
    return json.loads((ROOT/'expert_models.json').read_text())

def score(m,values):
    x,g,z,bucket,sector=values
    a,b,c=design(x,g,z,m['scale'])
    out=np.full((len(x),3,4),np.nan)
    for k,groups in enumerate((bucket,sector)):
        for key in np.unique(groups):
            coef=m['groups'][k].get(str(key))
            if coef is None:continue
            ix=groups==key
            out[ix,:,k]=a[ix]@np.asarray(coef)
    ok=np.isfinite(g[:,0])
    out[ok,:,2]=b[ok]@np.asarray(m['graph'])
    out[:,:,3]=network(c,m['temporal'])
    raw=out.clip(.1,.9)
    return (.5+(raw-.5)*np.array(m['temperature'])+np.array(m['bias'])).clip(.1,.9)

def rolling_sum(x,t,j,delay,span):
    # Prefix sums within each stock. Training and inference use identical session lags.
    first=np.r_[0,1+np.flatnonzero(j[1:]!=j[:-1])]
    ends=np.r_[first[1:],len(t)]
    prefix=np.vstack((np.zeros((1,x.shape[1])),np.cumsum(x,0,dtype=float)))
    result=np.empty_like(x,dtype=float)
    for i,e in zip(first,ends):
        d=t[i:e]
        last=d-delay
        result[i:e]=prefix[i+np.searchsorted(d,last,'right')]-prefix[i+np.searchsorted(d,last-span,'right')]
    return result

def combine(p,experts,target,t,j,span=126):
    """Give each challenger weight only from past, paired, settled Brier gains."""
    w=np.zeros((len(t),3,5))
    for k in range(3):
        alt=experts[:,k]
        base=p[:,k,None]
        truth=target[:,k,None]
        gain=(base-truth)**2-(alt-truth)**2
        hist=rolling_sum(np.c_[np.nan_to_num(gain),np.isfinite(gain)],t,j,k+1,span)
        total,count=np.split(hist,2,1)
        # Shrink small samples, never let challengers take over the whole path.
        evidence=np.maximum(0,total/(count+60))
        stake=np.where((count>=45)&np.isfinite(alt),np.minimum(.20,22*evidence),0.)
        stake/=np.maximum(1,stake.sum(1,keepdims=True)/.40)
        w[:,k,1:]=stake
        w[:,k,0]=1-stake.sum(1)
    return p+np.sum(w[:,:,1:]*np.nan_to_num(experts-p[:,:,None]),axis=2),w

def predict(u,t,j,f,p,days,truth):
    values=features(u,t,j,f)
    preds=np.full((len(t),3,4),np.nan)
    for day in np.unique(days):
        m=models()[str(day)]
        if m['through']>=day:raise ValueError('Future expert labels')
        ix=days==day
        preds[ix]=score(m,[v[ix] for v in values])
    combined,weights=combine(p,preds,truth,t,j)
    return combined,weights,values[3],preds
