"""Rolling diagnostics use only observations settled by each forecast origin."""
import numpy as np
from . import experts,world,ensemble

def run_models(u,j,f,start,valid,versions,series,base,move,shift,shifts,slopes,symbol,large,legacy):
    idx=np.flatnonzero(valid)
    if not len(idx):return dict(index=idx)
    t=start+idx
    symbols=np.full(len(t),j)
    prob=series[idx,:,3].copy()
    rows={k:v[t] for k,v in f.items()}
    dates=np.array(versions)[idx]
    from . import stack
    r=ensemble.apply(u,t,symbols,rows,prob,dates,slopes[idx],rows['vol20'].clip(.006,.08))
    stack.blend(rows,prob,r,dates)
    from . import adaptive
    levels=series[idx,:,:3].sum(2)+r['change']
    stack_levels=levels.copy()
    stack_probability=r['new'].copy()
    if large:
        levels=legacy[idx,:,0]
    revised,modes,weights=adaptive.revise([u.days[i] for i in t],t,u.a[:,j,3],rows,levels,r['unit'],symbol,large)
    candidate_weights=weights.copy()
    if not large:
        # The extra correction failed to beat the stack outside the diagnostic basket.
        revised=levels
        weights=np.zeros_like(weights)
    update=(revised-levels)/r['unit']
    if large:
        r['new']=legacy[idx,:,1].copy()
        r['change']=levels-series[idx,:,:3].sum(2)
        r['enabled'][:]=False
    final=(r['new']+update).clip(.01,.99)
    increment=revised-levels
    if large:
        mismatch=(final>.5)!=(revised>0)
        final[mismatch]=(.5+revised/r['unit']).clip(.01,.99)[mismatch]
    r['change']+=increment
    r['new']=final
    delta=r['new']-prob
    series[idx,:,3]=r['new']
    series[idx,:,2]+=r['change']
    shift[idx]+=delta
    shifts[idx]+=delta
    move[idx]+=r['change']
    base[idx]+=r['change']
    prev=np.full_like(series[:,:,3],np.nan)
    prev[idx]=prob
    return dict(stack_probability=stack_probability,candidate_weights=candidate_weights,stack_levels=stack_levels,modes=modes,adaptive=weights,large=large,increment=increment,index=idx,t=t,previous=prev,unit=r['unit'],enabled=r['enabled'],
                bucket=r['bucket'],weights=r['weights'],scores=r['expert'],changes=r['change'])

def reliability(run,c,i):
    from engine import observed
    diagnostics=[]
    for k in range(3):
        h=k+1
        ids=np.flatnonzero(run['valid'][:max(0,i-h+1)])
        ids=ids[np.isfinite(observed(run,c,ids,h))][-180:]
        if len(ids)<30:
            diagnostics.append(dict(n=len(ids),status='Limited history'))
            continue
        p=run['values'][ids,k,3]
        y=observed(run,c,ids,h)>c[ids]
        errors=(p-y)**2
        prev=run['core']['previous'][ids,k]
        change=None
        if len(ids)>=120:
            change=float(errors[-40:].mean()-errors[:-40].mean())
        status='Watch drift' if change is not None and change>.025 else 'Below baseline' if ((p>.5)==y).mean()<(~y).mean() else 'Above or at baseline'
        bin_id=np.digitize(p,[.4,.45,.5,.55,.6])
        ece=sum(abs((p[bin_id==b]-y[bin_id==b]).sum()) for b in np.unique(bin_id))/len(y)
        diagnostics.append(dict(n=len(y),status=status,brier=round(float(errors.mean()),4),
            priorBrier=round(float(((prev-y)**2).mean()),4),ece=round(float(ece),4),drift=change))
    return diagnostics

def snapshot(u,run,sym,c,i,day):
    r=run['core']
    a=np.searchsorted(r['index'],i)
    t=int(r['t'][a]);j=u.idx[sym]
    W=world.data(u)
    beta=run['features']['beta'][i:i+1]
    step=run['values'][i]
    p=step[:,3]
    pre,delta=ensemble.overnight(W,np.array([t]),beta,p[None,:],r['unit'][a:a+1])
    def info(key):
        return {k:round(float(v),4) for k,v in zip(world.FIELDS,W[key][t]) if np.isfinite(v)}
    estimates=step[:,:3].sum(1)
    after=W['active'][t]
    prior=r['previous'][i]
    members=experts.neighbours(u,t,j)
    bucket=int(r['bucket'][a])
    scores=r['scores'][a,0]
    return dict(liquidity=experts.BUCKETS[bucket] if bucket>=0 else 'Missing turnover',
        enabled=bool(r['enabled'][a]),peers=members,diagnostics=reliability(run,c,i),
        models=[dict(name=k,weight=round(float(w),4),up=float(prob) if np.isfinite(prob) else None)
                for k,w,prob in zip(experts.NAMES,r['weights'][a,0],np.r_[prior[0],scores])],
        market=info('observed'),overnight=info('overnight'),
        asof=W['clock'][t].strftime('%d %b %Y, %H:%M IST'),
        marketGap=round(float(100*(W['close'][t,3]+W['pre'][t,3])),3) if after else None,
        preopen=[round(float(c[i]*(1+v)),2) for v in estimates+delta[0]] if after else None,
        preopenUp=pre[0].tolist() if after else None)
