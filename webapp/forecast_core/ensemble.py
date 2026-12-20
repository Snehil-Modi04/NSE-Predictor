"""All price and probability updates use the same volatility-scaled conversion."""
import numpy as np
from . import experts,world

def settle(u,t,j):
    out=np.full((len(t),3),np.nan)
    c=u.a[:,:,3]
    valid=np.isfinite(c[t,j])
    for k in range(3):
        end=t+1+k
        valid&=(end<len(c))&np.isfinite(c[end.clip(max=len(c)-1),j])
        out[valid,k]=c[end[valid],j[valid]]>c[t[valid],j[valid]]
    return out

def apply(u,t,j,f,p,dates,slope,vol):
    prob,w,buckets,preds=experts.predict(u,t,j,f,p,dates,settle(u,t,j))
    global_data=world.data(u)
    macro=world.adjustment(global_data,t,f['beta'])
    new=(prob+macro).clip(.01,.99)
    unit=slope*vol[:,None]
    return dict(new=new,change=(new-p)*unit,weights=w,bucket=buckets,expert=preds,
                globalShift=macro,unit=unit)

def overnight(world_data,t,beta,p,unit):
    delta=world_data['pre'][t]
    shift=(.65*delta[:,:3]*beta[:,None].clip(.25,1.6)).clip(-.08,.08)
    prob=(p+shift).clip(.01,.99)
    return prob,(prob-p)*unit
