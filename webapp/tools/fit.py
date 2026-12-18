"""Optional offline refit from NSE_Ranker/data. Never reads its test partition."""
from pathlib import Path
import json,sys
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from engine import inputs,NAMES
DATA=Path(sys.argv[1])
def batches(name):
    cols=['asset','sid','eligible','series','open_paise','high_paise','low_paise','close_paise']
    df=pd.read_parquet(DATA/(name+'.parquet'),columns=cols)
    df=df[df.series.eq('EQ')].sort_values(['asset','sid'])
    for a,d in df.groupby('asset',sort=False):
        if len(d)<25 or not d.eligible.any(): continue
        sid=d.sid.to_numpy()-d.sid.iloc[0]
        b=np.zeros((sid[-1]+1,4))
        b[sid]=d[cols[-4:]].to_numpy()/100
        mask=np.zeros(len(b),bool)
        mask[sid]=d.eligible.to_numpy()
        x,s,ok=inputs(b)
        c=b[20:,3]
        for h in (1,2,3):
            v=ok[:-h]&mask[20:-h]&(c[h:]>0)
            if v.any():
                yield h-1,x[:-h][v],(c[h:][v]/c[:-h][v]-1)/s[:-h][v]
M=len(NAMES)
G=np.zeros((3,M,M));B=np.zeros((3,M));counts=np.zeros(3,int)
for i,x,y in batches('train'):
    G[i]+=x.T@x; B[i]+=x.T@y.clip(-4,4);counts[i]+=len(y)
W=np.linalg.solve(G+np.eye(M)*3000,B[...,None])[...,0]
print('trained',counts,W,flush=True)
errors=[[] for _ in range(3)]
for i,x,y in batches('validation'):
    errors[i].append(abs(y-(x@W[i]).clip(-.75,.75)))
q=[float(np.quantile(np.concatenate(v),.8,method='higher')) for v in errors]
print('fallback',q)
(ROOT/'model.json').write_text(json.dumps(dict(version='ridge-3d-v1',features=NAMES,weights=W.tolist(),
    train_rows=counts.tolist(),train_end='2017-12-29',fallback=q,calibration_end='2023-12-31'),indent=2))
