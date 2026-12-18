"""Retrospective evaluation. Compute each width before observing its future outcome."""
from pathlib import Path
import sys,zipfile,json
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from engine import path,interval
model=json.loads((ROOT/'model.json').read_text())
output={}
symbols=['RELIANCE','TCS','INFY','HDFCBANK','SBIN','ITC','MARUTI','HINDUNILVR','AXISBANK','BHARTIARTL']
with zipfile.ZipFile(ROOT/'daily.zip') as z:
    dates,names=json.loads(z.read('info'))
    for ticker in symbols:
        bars=np.frombuffer(z.read(str(list(names).index(ticker))),dtype='<i4').reshape(-1,4)/100
        run=path(bars,model)
        c,pred,scale,ok=run
        rows=[]
        for h in range(1,4):
            test=[]
            for t in range(len(c)-h):
                if dates[t+20]<'2025-01-01' or not ok[t] or c[t+h]<=0:continue
                w,n=interval(run,t,h,model)
                a=c[t+h]
                e=abs(a-round(pred[t,h-1],2))
                base=abs(a-c[t])
                test.append([e,base,e<=round(w,2),e/a*100,base/a*100])
            m=np.mean(test,axis=0).round(5)
            rows.append(dict(h=h,n=len(test),mae=m[0],flat_mae=m[1],coverage=m[2],mape=m[3],flat_mape=m[4]))
        output[ticker]=rows
for j in range(3):
 print(j+1,np.mean([[v[j][key] for key in ['mape','flat_mape','coverage']] for v in output.values()],axis=0))
print('RELIANCE',output['RELIANCE'])
(ROOT/'evaluation.json').write_text(json.dumps(output,indent=2))

