"""Fixed random stock subsample for fitting, retain every available session per stock."""
from pathlib import Path
import sys,numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from factors import Universe
from quality import target
from engine import BASKET
if '--latest' in sys.argv:
    import app,sqlite3
    from contextlib import closing
    app.init()
    with closing(sqlite3.connect(app.DB)) as db:
        days=tuple(app.calendar(db))
    if days[-1]<=app.MODEL['folds'][-1]:
        raise SystemExit('No new completed sessions for the next fit.')
    u=app.universe(app.DB,days)
else:
    u=Universe()
rng=np.random.default_rng(434)
rows=[]
ids=sorted(set(rng.choice(len(u.idx),850,replace=False))|set(u.groups)|{u.idx[k] for k in BASKET})
for j in ids:
    c=u.a[:,j,3]
    if np.isfinite(c).sum()<21:continue
    f,ok=u.features(j)
    for k in range(1,4):f.pop("session"+str(k),None)
    t=np.where(ok&(np.arange(len(c))>=252))[0]
    if len(t)==0:continue
    sec=u.sector.get(u.groups.get(j),np.zeros_like(c))
    targets=[]
    for h in range(1,4):
        end=np.minimum(t+h,len(c)-1)
        y=target(c,h)[t]
        targets.extend([y,np.cumsum(u.market)[end]-np.cumsum(u.market)[t],np.cumsum(sec)[end]-np.cumsum(sec)[t]])
    rows.append(np.column_stack([t,np.full(len(t),j),*targets,*[x[t] for x in f.values()]]).astype('f'))
    if len(rows)%200==0:print(len(rows),flush=True)
a=np.vstack(rows)
print(a.shape,flush=True)
np.savez(sys.argv[1],a=a,nifty500=u.ext.nifty500,names=list(f),days=u.days,syms=list(u.idx),context=list(u.context))
