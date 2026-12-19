import json
from pathlib import Path
import numpy as np
from pipeline import direction_prob

def thresholds(p,y,ret,t,prior):
    # Shared evidence requirement measured from the observed up base rate.
    # No quota and no test-period adjustment. A failed gate suppresses both sides.
    for edge in (.03,.04,.05,.06,.08,.10):
        high=max(.52,prior+edge)
        low=min(.48,prior-edge)
        passes=[]
        for side,mask in [(1,p>=high),(-1,p<=low)]:
            use=mask&(ret*side>0)
            if use.sum()<120 or len(np.unique(t[use]))<20:break
            hit=(y[use]*side>0).mean()
            passes.append(hit>=max(.51,(y*side>0).mean()+.015) and (y[use]*side).mean()>0)
        if len(passes)==2 and all(passes):return high,low
    return 2.,-1.

def choose(m,day,h,f,ret,p,y,t):
    # A single pre-existing challenger with a matching train cutoff. No future fold may substitute.
    m['high'],m['low']=thresholds(p,y,ret,t,m['prior'])
    m['direction_source']='tuned'
    if m['high']<=1:return
    candidate=json.loads(Path(__file__).with_name('previous_direction.json').read_text()).get(day)
    if not candidate:return
    rule=candidate[h-1]
    if rule['through']>=day:raise ValueError('Future direction model')
    q=direction_prob(f,rule)
    high,low=thresholds(q,y,ret,t,m['prior'])
    def loss(x):return float(np.mean((x-(y>0))**2))
    m['guard_brier']=[loss(p),loss(q)]
    if high<=1 and loss(q)<loss(p):
        m.update(active_direction=rule,high=high,low=low,direction_source='prior')

def calibrate_move(m,norm,cal,gate,y_cal,y_gate,cal_dates,gate_dates,gate_parts,gate_prob):
    """Fit a probability-derived return on past errors, then repeat the paired gate."""
    from pipeline import estimate
    if 'active_direction' in m:
        gate_prob=direction_prob(gate,m['active_direction'])
    parts,prob,width=estimate(cal,m)
    slope=float(np.diff(np.quantile(norm,[.4,.6]))[0]/.2)
    def blend(r,p,f,alpha):
        return (1-alpha)*r+alpha*f['vol20'].clip(.006,.08)*slope*(p-.5)
    grid=[0.,.25,.5,.75]
    errors=[float(np.mean(abs(y_cal-blend(parts.sum(1),prob,cal,u)))) for u in grid]
    alpha=grid[np.argmin(errors)]
    revised=blend(gate_parts.sum(1),gate_prob,gate,alpha)
    high,low=thresholds(gate_prob,y_gate,revised,gate_dates,m['prior'])
    if high>1 and m['high']<=1:
        high,low=m['high'],m['low']
        alpha=0.
    m.update(high=high,low=low,prob_weight=alpha,prob_slope=slope,blend_errors=errors)
    q=np.abs(y_cal-blend(parts.sum(1),prob,cal,alpha))/width
    def quantile(v):return float(np.sort(v)[int(np.ceil(.8*(len(v)+1)))-1])
    m['fallback']=quantile(q)
    states=cal['state']
    m['regime_width']={str(s):quantile(q[states==s]) for s in range(4)
        if len(np.unique(cal_dates[states==s]))>=10 and (states==s).sum()>=300}
