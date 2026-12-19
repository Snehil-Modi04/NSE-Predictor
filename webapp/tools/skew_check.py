"""Compare the same rolling predictions with and without the median correction."""
from pathlib import Path
import json,sys
import numpy as np

ROOT=Path(__file__).resolve().parents[1]

def audit(sample,folder):
    z=np.load(sample)
    a=z['a']
    v=a[:,11+z['names'].tolist().index('vol20')].astype('f').clip(.006,.08)
    ids=a[:,1].astype('int64')*100000+a[:,0].astype('int64')
    order=ids.argsort()
    keys=ids[order]
    out=[]
    for h in (1,2,3):
        blocks=[]
        for day in json.loads((ROOT/'model.json').read_text())['folds'][:4]:
            m=json.loads((ROOT/'folds'/(day+'.json')).read_text())[h-1]
            with np.load(folder/f'{day}-{h}.npz') as result:
                test=result['j'].astype('int64')*100000+result['t']
                ix=order[keys.searchsorted(test)]
                assert np.array_equal(ids[ix],test)
                adj=(1-m.get('prob_weight',0.))*v[ix]*m['median_adjustment']
                blocks.append((result['y'],result['r'],result['r']-adj))
        y,current,raw=map(np.concatenate,zip(*blocks))
        def report(move):
            return dict(positive_pct=float(100*(move>0).mean()),mae_pct=float(100*np.mean(abs(move-y))),
                 bias_pp=float(100*np.mean(move-y)),sign_accuracy=float(100*((move>0)==(y>0)).mean()))
        out.append(dict(h=h,n=len(y),with_adjustment=report(current),without_adjustment=report(raw)))
    (ROOT/'skew_comparison.json').write_text(json.dumps(out,indent=2))

if __name__=='__main__':audit(Path(sys.argv[1]),Path(sys.argv[2]))
