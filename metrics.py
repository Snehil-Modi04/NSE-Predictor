"""All evaluation is by trading date. Costs are user-adjustable scenarios, not execution quotes."""
import numpy as np
import pandas as pd
from scipy.stats import rankdata
from panel import groups

def correlations(x,y):
    # Spearman per column, exactly on the observed pairs.
    rx=rankdata(x,axis=0)
    ry=rankdata(y)
    rx-=rx.mean(0)
    ry-=ry.mean()
    denom=np.sqrt(np.sum(rx*rx,axis=0)*np.dot(ry,ry))
    return np.divide(ry@rx,denom,out=np.zeros_like(denom),where=denom>0)

def ic_table(keys,scores):
    """Daily Spearman. A flat forecast earns zero. Skip dates with no dispersion in outcomes."""
    if len(keys)!=len(scores) or not np.isfinite(scores).all():
        raise ValueError('Invalid predictions')
    y=keys.y5_bp.to_numpy(float)
    dates=keys.date.to_numpy(dtype='datetime64[D]')
    bounds=groups(keys.sid.to_numpy())
    rows=[]; days=[]
    for i,j in zip(bounds[:-1],bounds[1:]):
        v=np.isfinite(y[i:j])
        if v.sum()<20 or np.ptp(y[i:j][v])==0:
            continue
        rows.append(correlations(scores[i:j][v],y[i:j][v]))
        days.append(dates[i])
    return pd.DataFrame(np.array(rows),index=pd.DatetimeIndex(days,name='date'))

def hac_interval(z,lag=10):
    """Approximate 95% Newey-West interval for the mean, accounting for repeated horizons."""
    v=np.asarray(z,dtype=float)
    m=v.mean()
    d=v-m
    n=len(v)
    var=np.dot(d,d)
    for k in range(1,min(lag+1,n)):
        var+=2*(1-k/(lag+1))*np.dot(d[k:],d[:-k])
    half=1.96*np.sqrt(max(var,0))/n
    return float(m-half),float(m+half)

def basket(keys,scores,k=20):
    """Top k on one fixed non-overlapping offset. Missing returns contribute zero to the proxy.
    Never filter the cohort on outcome availability. Charge turnover at both ends.
    """
    keys=keys.reset_index(drop=True)
    sid=keys.sid.to_numpy()
    date=keys.date.to_numpy(dtype='datetime64[D]')
    exits=keys.exit_5_date.to_numpy(dtype='datetime64[D]')
    asset=keys.asset.to_numpy()
    y=keys.y5_bp.to_numpy(float)
    bounds=groups(sid)
    rows=[]; prev={}; last=None
    for i,j in zip(bounds[:-1],bounds[1:]):
        if sid[i]%5 or np.isnat(exits[i]) or j-i<k:
            continue
        # Deterministic tie break by asset. No use of label or exit availability for stock selection.
        top=np.lexsort((asset[i:j],-scores[i:j]))[:k]+i
        now={s:1/k for s in asset[top]}
        if last is not None and sid[i]!=last+5:
            rows[-1]['traded']+=1
            prev={}
        traded=sum(abs(now.get(s,0)-prev.get(s,0)) for s in now.keys()|prev.keys())
        returns=np.nan_to_num(y[top],nan=0.0)
        gross=returns.mean()
        # Drift in portfolio weights by next scheduled rebalance.
        end_value=1+returns/10000
        prev=dict(zip(asset[top],end_value/end_value.sum()))
        last=sid[i]
        rows.append(dict(date=str(date[i]),exit=str(exits[i]),traded=float(traded),
                         gross_bp=float(gross),universe_bp=float(np.nan_to_num(y[i:j]).mean()),
                         missing_top=int(np.isnan(y[top]).sum()),k=k))
    if not rows:
        raise ValueError('No complete basket horizons')
    rows[-1]['traded']+=1
    df=pd.DataFrame(rows)
    for cost in (20,50):
        df[f'net_{cost}_bp']=df.gross_bp-cost*df.traded
    return df

def basket_stats(b):
    net=b.net_20_bp.to_numpy()/10000
    nav=np.r_[1.,np.cumprod(1+net)]
    return dict(rebalances=len(b),top20_gross_bp=b.gross_bp.mean(),
                top20_net20_bp=b.net_20_bp.mean(),top20_net50_bp=b.net_50_bp.mean(),
                universe_gross_bp=b.universe_bp.mean(),mean_traded=b.traded.mean(),
                unobserved_selected=int(b.missing_top.sum()),
                max_drawdown_net20=float((nav/np.maximum.accumulate(nav)-1).min()))

