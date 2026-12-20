"""Aggregate date-separated predictions from train.py without crossing fold boundaries."""
import numpy as np,json,sys
from pathlib import Path
from evaluate_prices import metrics,load,labels,app
rows=[]
for h in [1,2,3]:
    batches=[]
    for day in app.MODEL['folds'][:-1]:
        z=np.load(Path(sys.argv[1])/f'{day}-{h}.npz')
        m=json.loads((app.ROOT/'folds'/(day+'.json')).read_text())[h-1]
        batches.append((z['y'],z['r'],z['p'],labels(z['r'],z['p'],m),z['j']))
    y,r,p,s,j=map(np.concatenate,zip(*batches))
    result=metrics(y,r,p,s)
    result.update(symbols=len(np.unique(j)),always_flat_or_down=100*(y<=0).mean())
    rows.append(result)
print(json.dumps(rows,indent=2,default=float))
(app.ROOT/'walk_forward.json').write_text(json.dumps(rows,indent=2,default=float))
