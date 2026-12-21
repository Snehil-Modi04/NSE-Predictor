"""Direct one-session targets at three leads. All labels settle before deployment."""
import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
from factors import ROOT,Universe
from peers import design
from study_sessions import fit,inputs,history
from fit_peers import train

def targets(a):
    totals=a[:,[2,5,8]].astype(float)
    prev=np.column_stack([np.zeros(len(a)),totals[:,:2]])
    return (totals-prev)/(1+prev)

def main(sample,latest=False):
    z=np.load(sample)
    a=z['a']
    t=a[:,0].astype(int)
    days=z['days'].tolist()
    if latest:
        import app
        u=app.universe(app.DB,tuple(d for d in days if d>=app.DATES[0]))
    else:u=Universe()
    assert u.days==days
    hist=history(u)
    dates=json.loads((ROOT/'model.json').read_text())['folds']
    x=np.column_stack(inputs(hist))
    local=design(dict(zip(z['names'],a[:,11:].T)))
    returns=targets(a)
    dest=ROOT/'path_models.json'
    models=json.loads(dest.read_text()) if latest else {}
    for day in (dates[-1:] if latest else dates):
        cut=days.index(day)
        entries=[]
        for k in range(3):
            h=k+1
            iy=returns[:,k]
            ix=np.where((t>=cut-950)&(t+h<cut)&np.isfinite(iy))[0]
            tree,prior=train(local,(iy>0).astype(float),t,ix)
            # up1 at t+k is the share rising from t+k to t+k+1.
            market=fit(x,hist.up1.shift(-k).to_numpy(),hist.date.tolist().index(day),h)
            entries.append(dict(lead=h,tree=tree,prior=prior,market=market,
                through=days[int(t[ix].max())+h],rows=len(ix)))
            print(day,h,prior,flush=True)
        models[day]=entries
    dest.with_suffix('.tmp').write_text(json.dumps(models,allow_nan=False))
    dest.with_suffix('.tmp').replace(dest)
if __name__=='__main__':main(sys.argv[1],'--latest' in sys.argv)
