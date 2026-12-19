"""Compare saved model outputs on matched stock-day pairs and corrected outcomes."""
import json,sys
from pathlib import Path
import numpy as np
from evaluate_prices import app,labels

def stats(y,r,p,signals):
    bull=signals=='Bullish'
    bear=signals=='Bearish'
    called=bull|bear
    pos=y>0
    hit=(p>.5)==pos
    def pct(mask):
        return round(float(mask.mean()*100),4) if len(mask) else None
    def mean(x):return float(np.mean(x)) if len(x) else None
    return dict(n=len(y),actual_up=pct(pos),prob_up=pct(p>.5),positive_move=pct(r>0),accuracy=pct(hit),
        balanced_accuracy=(pct(hit[pos])+pct(hit[~pos]))/2,
        brier=mean((p-pos)**2),return_mae=mean(abs(y-r)*100),flat_mae=mean(abs(y)*100),
        up_probability_bias_pp=mean((p-pos)*100),mean_signed_error_pp=mean((r-y)*100),
        signal_coverage=pct(called),bulls=int(bull.sum()),bears=int(bear.sum()),
        bearish_share=pct(bear[called]),bull_hit=pct(y[bull]>0),bear_hit=pct(y[bear]<0),
        call_hit=pct(((bull&pos)|(bear&(y<0)))[called]),always_decline_called=pct(y[called]<0))

def rows(folder,folds,h):
    blocks=[]
    for day in app.MODEL['folds'][:4]:
        z=np.load(folder/f'{day}-{h}.npz')
        m=json.loads((folds/(day+'.json')).read_text())[h-1]
        s=labels(z['r'],z['p'],m)
        key=z['j'].astype('int64')*100000+z['t']
        blocks.append((key,z['y'],z['r'],z['p'],s))
    return [np.concatenate(items) for items in zip(*blocks)]

def compare(before,folds,after):
    out=[]
    for h in (1,2,3):
        a=rows(before,folds,h)
        b=rows(after,app.ROOT/'folds',h)
        both,i,j=np.intersect1d(a[0],b[0],return_indices=True)
        y=b[1][j].astype(float)
        out.append(dict(h=h,stocks=len(np.unique(both//100000)),
            before=stats(y,*[x[i] for x in a[2:]]),after=stats(y,*[x[j] for x in b[2:]])))
    return out
if __name__=='__main__':
    out=compare(*map(Path,sys.argv[1:4]))
    print(json.dumps(out,indent=2))
    (app.ROOT/'phase2_comparison.json').write_text(json.dumps(out,indent=2))
