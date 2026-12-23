"""Collect final served forecasts and matched outcomes on the bundled history."""
from pathlib import Path
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app,engine

FIELDS='stock1 market1 breadth market5 market20 ranker5 turnover_rank vol20 location rel_volume5 rsi14 macd_hist gap body relative5 beta'.split()

def build(output):
    u=app.seed_universe()
    choices=sorted(set(u.idx).intersection(app.INDEX)-set(engine.BASKET))
    names=engine.BASKET+list(np.random.default_rng(434).choice(choices,200,replace=False))
    rows=[]
    for j,sym in enumerate(names):
        run=engine.path(u,sym,app.DATES,app.MODEL)
        c=app.history(None,sym,app.DATES)[:,3]
        i=np.flatnonzero(run['valid'][:-3])
        if not len(i):continue
        y=np.column_stack([engine.observed(run,c,i,h) for h in (1,2,3)])
        m=run['values'][i,:,:3].sum(2)
        p=run['values'][i,:,3]
        x=np.column_stack([run['features'][key][i] for key in FIELDS])
        rows.append(np.column_stack((i,np.full(len(i),j),c[i],y,m,p,x)))
        if j%25==9:print(j+1,flush=True)
    np.savez_compressed(output,rows=np.vstack(rows),days=app.DATES,names=names,fields=FIELDS)
if __name__=='__main__':build(sys.argv[1])
