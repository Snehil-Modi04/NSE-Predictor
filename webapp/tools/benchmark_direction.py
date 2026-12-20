"""Development replay. Compare identical eligible paths in adjusted price units."""
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app, engine
from forecast_core.adaptive import arrows

def measure(paths, actual):
    return np.array([(arrows(paths)==arrows(actual)).mean(),
                     ((paths>0)==(actual>0)).mean(),abs(paths-actual).mean()])*100

def main():
    u=app.seed_universe()
    groups={}
    for sym in engine.BASKET+['GAIL','FILATEX','UNOMINDA','ICICIGI','TATAPOWER','BEL','BHEL','HAL','DLF','CIPLA']:
        r=engine.path(u,sym,app.DATES,app.MODEL)
        core=r['core']
        i=core['index']
        c=u.a[:,u.idx[sym],3]
        t=core['t']
        keep=(np.array(app.DATES)[i]>='2026-01-01') & (t+3<len(c))
        t=t[keep]
        actual=c[t[:,None]+np.arange(1,4)]/c[t,None]-1
        final=r['values'][i[keep],:,:3].sum(2)
        old=r['previous'][i[keep],:,0]
        base=core['stack_levels'][keep]
        valid=np.isfinite(actual).all(1)
        rows=np.stack([actual,old,base,final],axis=1)[valid]
        groups.setdefault('benchmark' if sym in engine.BASKET else 'other',[]).append(rows)
        print(sym,len(rows),int((core['adaptive'][keep]>0).sum()),flush=True)
    for name,batch in groups.items():
        a=np.concatenate(batch)
        print(name,len(a),'arrow / origin / MAE (%)')
        for k,label in enumerate(['v6','stack','adaptive'],1):
            print(label,measure(a[:,k],a[:,0]))
if __name__=='__main__':main()
