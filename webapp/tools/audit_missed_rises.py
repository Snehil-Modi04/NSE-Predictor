"""Audit final closing forecasts on bundled history, without touching the forward ledger."""
import sys
from pathlib import Path
from collections import defaultdict
import numpy as np

def summarize(rows):
    a=np.asarray(rows,float)
    up=a[:,0]>0
    call=a[:,1]>0
    def rate(mask,values):
        return round(float(values[mask].mean()*100),2) if mask.any() else None
    result=dict(n=len(a),rise_recall=rate(up,call),other_recall=rate(~up,~call),
                rise_precision=rate(call,up),signed_error_pct=round(float((a[:,1]-a[:,0]).mean()*100),4))
    for name,mask in [('missed_rises',up&~call),('correct_flat_down',~up&~call)]:
        block=dict(count=int(mask.sum()))
        for k,key in enumerate(('prior_stock_change','prior_market_change','breadth','macd_hist'),2):
            block[key+'_pct']=rate(mask&np.isfinite(a[:,k]),a[:,k])
        result[name]=block
    return result

def main():
    import json
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    import app,engine
    u=app.seed_universe()
    groups=defaultdict(list)
    for sym in sys.argv[1:] or engine.BASKET:
        run=engine.path(u,sym,app.DATES,app.MODEL)
        f=run['features']
        c=app.history(None,sym,app.DATES)[:,3]
        for h in (1,2,3):
            ids=np.flatnonzero(run['valid'][:-h] & (np.array(app.DATES[:-h])>='2026-01-01'))
            actual=engine.observed(run,c,ids,h)
            for i,end in zip(ids,actual):
                if not np.isfinite(end) or c[i]<=0:continue
                estimate=round(float(c[i]*(1+run['values'][i,h-1,:3].sum())),2)
                row=[round(float(end),2)/c[i]-1,estimate/c[i]-1]
                row.extend(f[k][i] for k in ('stock1','market1','breadth','macd_hist'))
                groups[sym,h].append(row)
                groups['ALL',h].append(row)
    print(json.dumps({f'{sym} day {h}':summarize(v) for (sym,h),v in groups.items()},indent=2,allow_nan=False))

if __name__=='__main__':main()
