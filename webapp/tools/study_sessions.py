"""Fit a model for the common market component with one observation per date."""
import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from session_model import ROOT,inputs,summarize,score
from factors import Universe
import numpy as np,pandas as pd

def fit(x,y,cut,h):
    ok=(np.arange(len(y))+h<cut)&np.isfinite(y)
    mu=np.nanmean(x[ok],0);sd=np.nanstd(x[ok],0).clip(.000001)
    z=np.nan_to_num((x[ok]-mu)/sd).clip(-4,4)
    w=np.linalg.solve(z.T@z+2000*np.eye(z.shape[1]),z.T@(y[ok]-y[ok].mean()))
    return dict(avg=mu.tolist(),std=sd.tolist(),coef=w.tolist())

def history(u):
    early=pd.read_csv(ROOT/'tools'/'early_sessions.csv')
    now=summarize(u)
    c=u.a[:,:,3]
    for h in (1,2,3):
        valid=np.isfinite(c)
        ok=np.lib.stride_tricks.sliding_window_view(valid,h+1,axis=0).all(2)
        now['up'+str(h)]=np.r_[np.nanmean(np.where(ok,c[h:]>c[:-h],np.nan),axis=1),np.full(h,np.nan)]
    return pd.concat([early,now],ignore_index=True)
if __name__=='__main__':
    hist=history(Universe())
    hist.to_csv(sys.argv[1],index=False)

def model(x,y,cut,h):
    if h==1:
        import lightgbm as lgb
        ix=(np.arange(len(y))+h<cut)&np.isfinite(y)
        args=dict(num_threads=2,verbosity=-1,learning_rate=.055,num_leaves=6,
            min_data_in_leaf=125,objective='regression',force_col_wise=True,seed=59,max_bin=31)
        booster=lgb.train(args,lgb.Dataset(x[ix],label=y[ix]-y[ix].mean()),num_boost_round=65)
        return dict(tree=booster.model_to_string(),weight=1.)
    return dict(fit(x,y,cut,h),weight=.8)

def compare(hist,dates):
    from session_model import apply
    m,c=inputs(hist)
    days=hist.date.to_list()
    report={}
    for name,x in [('market',m),('calendar',c),('both',np.c_[m,c])]:
        out=np.zeros((len(hist),3))
        for day in dates:
            cut=days.index(day)
            for h in (1,2,3):
                y=hist['up'+str(h)].to_numpy()
                rule=model(x,y,cut,h)
                out[cut:,h-1]=apply(x[cut:],rule)
        report[name]=out
    return report
