"""Causal corrections to consecutive closes. All selection uses settled paths."""
import numpy as np
from . import business, disclosures

def regime(trend, fast, slow):
    if not np.isfinite([trend, fast, slow]).all(): return 'Unknown'
    if fast > 1.4 * slow: return 'High volatility'
    if abs(trend) <= .015: return 'Sideways'
    return 'Bull' if trend > 0 else 'Bear'

def evidence(symbol, day):
    clock = business.stamp(day+'T15:30:00+05:30')
    values = np.zeros(6)
    rows = business.asof(symbol, clock)
    if rows:
        r = rows[-1]
        capital = r['debt'] + r['equity']
        if capital > 0:
            values[:4] = np.clip([r['ebit']/capital, (r['cfo']-r['capex'])/capital,
                                   r['debt']/capital, (r['cfo']-r['profit'])/capital], -1, 1)
            values[4] = 1
    news = disclosures.snapshot(symbol, clock)
    values[5] = np.clip(sum(x['tone'] * .7**x['age'] for x in news if x['age'] < 7), -1, 1)
    return values

def arrows(levels):
    return np.diff(levels,axis=1,prepend=0)>0

def choose(base, candidate, actual):
    """Use only preceding validation rows, with a 42-session half-life."""
    w = .5**(np.arange(len(base))[::-1]/42)
    def loss(x):
        return np.average(np.column_stack(((arrows(x)!=arrows(actual)).mean(1),
                           ((x>0)!=(actual>0)).mean(1),abs(x-actual).mean(1))),axis=0,weights=w)
    prior = loss(base)
    best, weight = prior, 0.
    for alpha in (.1,.2,.3):
        score = loss(base + alpha*(candidate-base))
        if score[0] < best[0]-.002 and score[1] <= prior[1] and score[2] <= prior[2]:
            best, weight = score, alpha
    return weight

def revise(days, origins, close, f, levels, unit, symbol, large):
    n = len(days)
    modes = np.array([regime(*v) for v in zip(f['market20'],f['mktvol5'],f['mktvol60'])])
    result, weights = levels.copy(), np.zeros(n)
    if n < 190: return result, modes, weights
    context = np.array([evidence(symbol,d) for d in days])
    x = np.column_stack([np.ones(n), levels/unit, f['breadth']-.5, f['beta'],
                         f['relative5']*10, f['stock1']*20, f['bank_excess']*10, context])
    x = np.nan_to_num(x).clip(-3,3)
    actual = np.full_like(levels,np.nan)
    # close includes a timestamp index so gaps in eligible origins cannot compress horizons.
    c = close
    for i,t in enumerate(origins):
        if t+3 < len(c) and c[t]>0:
            actual[i] = c[t+1:t+4]/c[t]-1
    settled = np.isfinite(actual).all(1)
    target = arrows(actual).astype(float)-.5
    # Refit monthly in trading time. Disjoint fit, validation and deployment blocks.
    for start in range(189,n,21):
        stop = min(start+21,n)
        prior = np.flatnonzero(settled & (np.arange(n)<start-3))
        if len(prior)<176: continue
        val = prior[-63:]
        fit = prior[prior<val[0]-3][-315:]
        if len(fit)<110: continue
        def train(ids, penalty):
            a = x[ids]
            return np.linalg.solve(a.T@a+np.eye(a.shape[1])*penalty,a.T@target[ids])
        shared = train(fit,30)
        ids = np.r_[val,start:stop]
        score = x[ids]@shared
        for mode in ('Bull','Bear','Sideways','High volatility'):
            subset = fit[modes[fit]==mode]
            if len(subset)<35: continue
            mask = modes[ids]==mode
            score[mask] = .5*(score[mask]+x[ids[mask]]@train(subset,45))
        candidate = np.cumsum(score.clip(-.2,.2)*unit[ids,:1],axis=1)
        if large:
            # Compare a market-sensitive, lower-amplitude path separately on each benchmark name.
            candidate = .65*candidate + .35*levels[ids,:1]
        alpha = choose(levels[val],candidate[:63],actual[val])
        weights[start:stop] = alpha
        result[start:stop] += alpha*(candidate[63:]-levels[start:stop])
    return result, modes, weights
