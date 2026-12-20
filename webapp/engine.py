"""Point-in-time forecast series. Only use the fold deployed as of the selected close."""
from math import ceil
import events,trajectory
from forecast_core import monitor
import numpy as np
from peers import predict,radius
from scipy.special import logit
from factors import Universe
from pipeline import load,estimate,labels,attribution
from context_features import STATE,SECTORS

BASKET='RELIANCE TCS INFY HDFCBANK SBIN ITC MARUTI HINDUNILVR AXISBANK BHARTIARTL'.split()

def path(u,sym,days,model):
    j=u.idx[sym]
    f,ok=u.features(j)
    n=len(days)
    start=u.days.index(days[0])
    assert u.days[start:start+n]==days
    valid=ok[start:start+n].copy()
    valid[:np.searchsorted(days,model['folds'][0])]=False
    series=np.full((n,3,5),np.nan)
    limits=np.zeros((n,3,3))
    skew=np.zeros((n,3))
    blend=np.zeros((n,3))
    extra=np.full((n,3,4),np.nan)
    shifts=np.zeros((n,3))
    calendar=[events.snapshot(d) for d in days]
    offsets=np.array([row['shift'] for row in calendar])
    event_move=np.zeros((n,3))
    base_move=np.full((n,3),np.nan)
    raw_prob=np.full((n,3),np.nan)
    previous=np.full((n,3,2),np.nan)
    path_shift=np.zeros((n,3))
    path_move=np.zeros((n,3))
    versions=['']*n
    slope_map=np.zeros((n,3))
    for day in model['folds']:
        lo=int(np.searchsorted(days,day))
        if lo==n:break
        hi=next((int(np.searchsorted(days,d)) for d in model['folds'] if d>day),n)
        versions[lo:hi]=[day]*(hi-lo)
        ids=np.where(valid[lo:hi])[0]+lo
        if not len(ids):continue
        inputs={k:v[start+ids] for k,v in f.items()}
        models=load(day+'.json')
        for h,m in enumerate(models):
            assert m['through']<day
            parts,p,w,before=estimate(inputs,m,details=True)
            base_move[ids,h]=parts.sum(1)
            raw_prob[ids,h]=p
            p,change=events.adjust(p,offsets[ids],inputs['vol20'].clip(.006,.08),m['prob_slope'])
            event_move[ids,h]=change
            parts[:,0]+=change
            shifts[ids,h]=p-before
            if 'peer' in m:
                peer=m['peer']
                rise,beat=predict(inputs,peer)
                base=(before-peer['weight']*rise)/(1-peer['weight'])
                extra[ids,h]=np.column_stack([rise,beat,base,np.full(len(ids),peer['95'])])
            series[ids,h]=np.column_stack([parts,p,w])
            vol=inputs['vol20'].clip(.006,.08)
            alpha=m.get('prob_weight',0.)
            skew[ids,h]=(1-alpha)*vol*m['median_adjustment']
            blend[ids,h]=alpha*vol*m.get('prob_slope',0.)*(before-.5)
            limits[ids,h]=[m['high'],m['low'],m['fallback']]
            for state,q in m.get('regime_width',{}).items():
                limits[ids[inputs['state']==int(state)],h,2]=q
        # The previous model remains the historical comparator and confidence gate.
        block=series[ids]
        previous[ids,:,0]=block[:,:,:3].sum(2)
        previous[ids,:,1]=block[:,:,3]
        scores=trajectory.direct(day,inputs,trajectory.market_inputs(u)[start+ids])
        slopes=np.array([m['prob_slope'] for m in models])
        slope_map[ids]=slopes
        # Use pre-event probabilities directly, including when the old forecast saturated.
        prob=raw_prob[ids]
        final,center,festival=trajectory.project(day,prob,base_move[ids],vol,slopes,scores,offsets[ids])
        path_shift[ids]=final-previous[ids,:,1]
        path_move[ids]=center+festival-previous[ids,:,0]
        series[ids,:,2]+=path_move[ids]
        series[ids,:,3]=final
        shifts[ids]+=path_shift[ids]
        base_move[ids]=center
        event_move[ids]=festival
    core=monitor.run_models(u,j,f,start,valid,versions,series,base_move,path_move,path_shift,shifts,slope_map,sym,sym in BASKET,previous)
    section=slice(start,start+n)
    invalid=~np.isfinite(u.a[section,j,3])
    release={}
    for label,table in [('filing',u.ext.own),('valuation',u.ext.pe)]:
        if sym not in table:continue
        stamps=table[sym][0]
        ix=np.searchsorted(stamps,u.ext.dates[section],side='right')-1
        release[label]=np.where(ix>=0,stamps[ix].astype(str),'')
    return dict(core=core,path_move=path_move,path_shift=path_shift,previous=previous,calendar=calendar,base_move=base_move,event_move=event_move,shifts=shifts,extra=extra,features={k:v[section] for k,v in f.items()},release=release,
                mult=u.mult[section,j],bad_count=np.cumsum(invalid),flags=u.quality[section,j],values=series,skew=skew,blend=blend,limits=limits,valid=valid,versions=versions,
                sector=u.groups.get(j),rank=f['ranker5'][start:start+n],official=u.official[start:start+n],nifty=u.nifty[start:start+n],
                volume=u.a[start:start+n,j,4],delivery=u.a[start:start+n,j,5],
                regime=f['trend_regime'][start:start+n],risk=f['risk_regime'][start:start+n])

def explain(run,t):
    row={k:v[t] for k,v in run['features'].items()}
    features=['india_vix','repo_pct','inr_per_usd','n50_pe','earnings_yield','ranker5',
              'rank_change5','sector_index','vol_percentile','breadth10','promoter','fii','dii',
              'promoter_change','fii_change','dii_change']
    context={k:float(row[k]) if np.isfinite(row[k]) else None for k in features}
    context.update({k:str(v[t]) for k,v in run['release'].items()})
    context['state']=STATE[int(row['state'])]
    context['sectorName']=SECTORS.get(run['sector'])
    models=load(run['versions'][t]+'.json')
    context['explanations']=[dict(attribution(row,m),source=m.get('direction_source','tuned')) for m in models]
    for k,item in enumerate(context['explanations']):
        if 'peer' not in models[k]:continue
        p=float(run['values'][t,k,3])
        change=float(logit(p)-logit(item['probability']))
        market_effect=float(logit(p)-logit(p-run["shifts"][t,k]))
        delta=float(logit(p)-logit(p-run['path_shift'][t,k]))
        item.update(probability=p,pathEffect=delta,sessionEffect=market_effect-delta,peerEffect=change-market_effect,other=item['other']+change,source='ensemble')
    return context

def observed(run,c,ids,h):
    """Compare both closes in the share units in force at each origin."""
    ids=np.asarray(ids,int)
    same=run['bad_count'][ids+h]==run['bad_count'][ids]
    adjusted=c[ids+h]*(run['mult'][ids+h]/run['mult'][ids])
    return np.where(same & (c[ids+h]>0),adjusted,np.nan)

def interval(run,c,t,h,level=.95):
    k=h-1
    ids=np.arange(max(0,t-h-503),t-h+1)
    ids=ids[run['valid'][ids]&np.isfinite(observed(run,c,ids,h))][-250:]
    past=run['values'][ids,k]
    # Use settled, pre-event path residuals for rolling width calibration.
    center=run['base_move'][ids,k] if 'base_move' in run else past[:,:3].sum(1)
    errors=abs(observed(run,c,ids,h)/c[ids]-1-center)/past[:,4]
    q=run['limits'][t,k,2]
    if 'extra' in run and np.isfinite(run['extra'][t,k,3]):
        pooled=run['extra'][t,k,3] if level==.95 else q
        q=radius(errors,pooled,level)
    elif len(ids)>=60:
        if 'features' in run:
            states=run['features']['state']
            same=errors[states[ids]==states[t]]
            if len(same)>=40:
                q_state=np.partition(same,ceil(.8*(len(same)+1))-1)[ceil(.8*(len(same)+1))-1]
                weight=len(same)/(len(same)+80)
            else:weight=0.
        else:weight=0.
        index=ceil(.8*(len(ids)+1))-1
        q=np.partition(errors,index)[index]
        if weight:q=q*(1-weight)+q_state*weight
    return float(c[t]*run['values'][t,k,4]*q),len(ids)

def forecast(run,c,t):
    if not run['valid'][t]:
        if 'flags' in run and run['flags'][t]&4:
            raise ValueError('This instrument is flagged as a fund. Individual equity forecasts are unavailable.')
        if 'flags' in run and np.any(run['flags'][max(0,t-20):t+1]&1):
            raise ValueError('An unresolved price discontinuity affects this window. Verify corporate actions or wait for a clean window.')
        raise ValueError('Needs a close from 2025 onward, 21 consecutive EQ bars, a price of at least ₹10, a non-flat last bar and no 25% jump in the window.')
    steps=[]
    for k,(market,sector,stock,p,scale) in enumerate(run['values'][t]):
        move=market+sector+stock
        high,low,_=run['limits'][t,k]
        signal=str(labels(move,p,dict(high=high,low=low)))
        reason='Both the earlier model and the combined path pass the earlier validation thresholds.'
        reference=run['previous'][t,k]
        prior_signal=str(labels(reference[0],reference[1],dict(high=high,low=low)))
        if signal!='No clear signal' and signal!=prior_signal:
            signal='No clear signal'
            reason='The earlier model did not confirm this move.'
        elif signal=='No clear signal':
            reason='Below the validation cutoff for this direction.'
            if move==0:reason='No improvement from a nonzero move in tuning.'
            elif (move>0)!=(p>.5):reason='Projected move and direction probability disagree.'
            elif (high>1 if move>0 else low<0):reason='Paired validation failed. This horizon has no active signals.'
            else:reason='Below the validation cutoff for this direction.'
        width,n=interval(run,c,t,k+1)
        ix=np.searchsorted(run['core']['index'],t)
        steps.append(dict(adaptiveMove=float(100*run['core']['increment'][ix,k]),
              stackMove=float(100*(run['core']['changes'][ix,k]-run['core']['increment'][ix,k])),
              stackShift=float(p-run['core']['previous'][t,k]),pathMove=float(100*run['path_move'][t,k]),pathShift=float(run['path_shift'][t,k]),step=k+1,estimate=round(float(c[t]*(1+move)),2),margin=round(width,2),
              samples=n,move=float(move*100),up=float(p),signal=signal,reason=reason,
              market=float(market*100),sector=float(sector*100),stock=float(stock*100),skew=float(run['skew'][t,k]*100),probMove=float(run['blend'][t,k]*100),
              high=float(high) if high<=1 else None,low=float(low) if low>=0 else None))
        if 'extra' in run and np.isfinite(run['extra'][t,k,3]):
            rise,beat,base,_=run['extra'][t,k]
            past=np.arange(max(0,t-k-1-503),t-k)
            past=past[run['valid'][past]&np.isfinite(observed(run,c,past,k+1))][-250:]
            actual=observed(run,c,past,k+1)>c[past]
            hit=((run['values'][past,k,3]>.5)==actual)
            risk=run['calendar'][t]['risk']
            steps[-1].update(eventMove=float(run['event_move'][t,k])*100,
                scenarioMargin=round(width*(1+risk),2) if risk else None,
                coverage=95,margin80=round(interval(run,c,t,k+1,.8)[0],2),
                sessionShift=float(run["shifts"][t,k]),peerUp=float(rise),baseUp=float(base),beat500=float(beat),
                recentHit=float(hit.mean()) if len(hit)>=30 else None,
                recentDown=float(1-actual.mean()) if len(hit)>=30 else None)
    return steps
