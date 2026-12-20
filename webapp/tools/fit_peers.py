"""Fit date-centred models using base forecasts frozen before each deployment."""
import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np,pandas as pd,lightgbm as lgb
from pipeline import ROOT,estimate
from peers import design
from guard import thresholds

def train(x,label,t,ix):
    ix=ix[np.isfinite(label[ix])]
    counts=np.bincount(t[ix])
    means=np.bincount(t[ix],weights=label[ix])/counts.clip(1)
    centered=label[ix]-means[t[ix]]
    params=dict(objective='regression',learning_rate=.065,num_leaves=14,
        min_data_in_leaf=650,max_bin=63,verbosity=-1,num_threads=3,
        force_col_wise=True,seed=45)
    model=lgb.train(params,lgb.Dataset(x[ix],label=centered),num_boost_round=70)
    return model.model_to_string(),float(label[ix].mean())

def main(sample,dest):
    z=np.load(sample)
    a=z['a']
    days=list(z['days'])
    t=a[:,0].astype(int)
    f=dict(zip(z['names'],a[:,11:].T))
    x=design(f)
    levels=z["nifty500"] if "nifty500" in z else pd.concat([pd.read_csv(ROOT/n) for n in ['macro.csv','indices.csv']]).set_index('date').nifty_500.reindex(days).to_numpy()
    dates=json.loads((ROOT/'model.json').read_text())['folds']
    dest.mkdir(exist_ok=True)
    for day in (dates[-1:] if '--latest' in sys.argv else dates):
        cut=days.index(day)
        result=[]
        for h,m in enumerate(json.loads((ROOT/'folds'/(day+'.json')).read_text()),1):
            y=a[:,3*h-1]
            def block(lo,hi):
                return np.where((t>=lo)&(t+h<hi)&np.isfinite(y))[0]
            train_ix=block(cut-950,cut-160)
            cal=block(cut-160,cut-100)
            gate=block(cut-100,cut)
            bench=levels[(t+h).clip(max=len(days)-1)]/levels[t]-1
            peer=dict(through=days[cut-1],fit_end=days[cut-161],h=h)
            for key,label in [('rise',(y>0).astype(float)),('beat',np.where(np.isfinite(bench),y>bench,np.nan))]:
                peer[key],peer[key+'_base']=train(x,label,t,train_ix)
            def inputs(ix):return {k:v[ix] for k,v in f.items()}
            # Fixed blend. Preserve the base return model, increase reliance on the
            # probability-implied median if this improves earlier absolute error.
            m['peer']=peer
            peer['weight']=.5
            fc=inputs(cal)
            raw,p,w=estimate(fc,dict(m,prob_weight=0))
            implied=fc['vol20'].clip(.006,.08)*m['prob_slope']*(p-.5)
            choices=[.25,.5,.75]
            errors=[abs(y[cal]-(1-alpha)*raw.sum(1)-alpha*implied) for alpha in choices]
            peer['alpha']=choices[np.argmin([e.mean() for e in errors])]
            m['prob_weight']=peer['alpha']
            err=errors[choices.index(peer['alpha'])]/w
            for coverage in [.80,.95]:
                peer[str(int(coverage*100))]=float(np.sort(err)[int(np.ceil(coverage*(1+len(err))))-1])
            parts,p,_=estimate(inputs(gate),m)
            peer['high'],peer['low']=thresholds(p,y[gate],parts.sum(1),t[gate],(peer['rise_base']+peer['beat_base'])/2)
            result.append(peer)
            print(day,h,peer['alpha'],peer['high'],flush=True)
        out=dest/(day+'.json')
        out.with_suffix('.tmp').write_text(json.dumps(result,allow_nan=False))
        out.with_suffix('.tmp').replace(out)
if __name__=='__main__':main(sys.argv[1],ROOT/'peers')
