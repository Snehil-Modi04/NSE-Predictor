"""Compare matched rolling arrays and audit calibration per market state."""
import sys,json
from pathlib import Path
import numpy as np
from bias_check import compare,rows,stats,app
from context_features import STATE

def reliability(p,y):
    buckets=[]
    for i in np.unique(np.floor(p*20)):
        ix=np.floor(p*20)==i
        buckets.append(dict(lower=float(i/20),n=int(ix.sum()),predicted=float(p[ix].mean()),
                            observed=float((y[ix]>0).mean())))
    return dict(bins=buckets,ece=sum(b['n']*abs(b['observed']-b['predicted']) for b in buckets)/len(p))

def report(old,models,new):
    result=compare(old,models,new)
    for h,item in enumerate(result,1):
        a=rows(old,models,h)
        b=rows(new,app.ROOT/'folds',h)
        assert np.array_equal(a[0],b[0]) and np.array_equal(a[1],b[1])
        for name,x in [('before',a),('after',b)]:
            item[name]['calibration']=reliability(x[3],x[1])
        states=np.concatenate([np.load(new/f'{d}-{h}.npz')['state'] for d in app.MODEL['folds'][:4]])
        item['by_regime']={name:stats(*[v[states==i] for v in b[1:]]) for i,name in enumerate(STATE) if (states==i).any()}
        m=json.loads((app.ROOT/'folds/2026-12-18.json').read_text())[h-1]
        item['tuned_tree']=m['diagnostics']
        item['experimental_full_tree']=m['full_feature_check']
        item['latest_direction']=m['direction_source']
        item['latest_blend_weight']=m['prob_weight']
    (app.ROOT/'phase3_comparison.json').write_text(json.dumps(result,allow_nan=False,indent=2))
if __name__=='__main__':report(*map(Path,sys.argv[1:4]))
