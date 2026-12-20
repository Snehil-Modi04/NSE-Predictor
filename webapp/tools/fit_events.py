"""Two pooled coefficients. Freeze at end-2024. Fit once per event, never per stock."""
from pathlib import Path
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from events import ROOT,read_events
from study_sessions import history,Universe
import pandas as pd,numpy as np

def fit(hist,rows):
    df=hist[hist.date<'2025-01-01'].reset_index(drop=True)
    dates=pd.to_datetime(df.date)
    rms=np.hypot(df.ret,df.disp).replace(0,np.nan)
    festivals=[];policy=[]
    for row in rows:
        if row['date']>='2024-12-01' or row['type']=='policy':continue
        days=(pd.Timestamp(row['date'])-dates).dt.days
        fest=row['type']=='diwali'
        ix=np.flatnonzero((df.date>=row['known_from'])&days.between(1 if fest else -3,5))
        if not len(ix) or ix[0]<65 or ix[-1]+3>=len(df):continue
        if fest:
            # Pool the three horizons. Use only settled pre-window observations as reference.
            diff=[df['up'+str(h)].iloc[ix].mean()-df['up'+str(h)].iloc[ix[0]-60-h:ix[0]-h].mean() for h in (1,2,3)]
            festivals.append(float(np.mean(diff)))
        else:
            ref=rms.iloc[ix[0]-60:ix[0]]
            policy.append(float(np.log(rms.iloc[ix+1]).mean()-np.log(ref).mean()))
    def shrunk(x,bound):
        x=[v for v in x if np.isfinite(v)]
        if len(x)<12:return 0.
        return float(np.clip(np.median(x)*len(x)/(len(x)+60),-bound,bound))
    return dict(deploy='2025-01-01',festival=shrunk(festivals,.02),policy=max(0.,shrunk(policy,.08)),
                festival_count=len(festivals),policy_count=len(policy))

if __name__=='__main__':
    out=fit(history(Universe()),read_events([ROOT/'events.csv']))
    print(out)
    (ROOT/'event_parameters.json').write_text(json.dumps(out,indent=2,allow_nan=False))
