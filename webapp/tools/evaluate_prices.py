"""Retrospective, rolling-origin audit on the original ten names. No model refit."""
from pathlib import Path
import sys,json
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app,engine
bars={k:app.history(None,k,app.DATES) for k in engine.BASKET}
mv=engine.market_vol([b[:,3] for b in bars.values()])
output={}
for ticker,b in bars.items():
    run=engine.path(b,app.MODEL,mv)
    c,p,scale,prob,ok=run
    rows=[]
    for j in range(3):
        h=j+1
        i=np.flatnonzero(ok[:-h]&(c[h:]>0)&(np.array(app.DATES[20:-h])>='2025-01-01'))
        w=np.array([round(engine.interval(run,t,h,app.MODEL)[0],2) for t in i])
        a=c[i+h]; base=c[i]; up=a>base
        q=prob[i,j]; e=abs(a-p[i,j].round(2))
        signals=np.array([engine.checked_signal(run,t,h) for t in i])!='No clear signal'
        hit=(q>.5)==up
        rows.append(dict(h=h,n=len(i),mae=e.mean(),flat_mae=abs(a-base).mean(),
            mape=(100*e/a).mean(),flat_mape=(100*abs(a-base)/a).mean(),
            return_mae_pct=(100*e/base).mean(),zero_return_mae_pct=(100*abs(a-base)/base).mean(),
            width_pct=(200*w/base).mean(),coverage=(e<=w+1e-8).mean(),
            up_accuracy=hit.mean(),always_up=up.mean(),brier=((q-up)**2).mean(),
            signals=int(signals.sum()),correct_signals=int(hit[signals].sum())))
    output[ticker]=rows
for j in range(3):
    print({k:round(float(np.mean([r[j][k] for r in output.values()])),5) for k in output[ticker][j]})
(app.ROOT/'evaluation.json').write_text(json.dumps(output,indent=2))
