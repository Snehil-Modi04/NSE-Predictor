"""Specialist candidates and validation-only selection."""
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import brier_score_loss

def liquidity(turnover):
    return np.select([turnover<1e8,turnover<1e9],["thin","regular"],default="liquid")

def fit_specialists(x,y,groups,min_rows=1000):
    x,y,groups=np.asarray(x),np.asarray(y),np.asarray(groups)
    def fit(mask):
        return HistGradientBoostingClassifier(max_iter=100,max_leaf_nodes=15,
                  l2_regularization=5,random_state=42).fit(x[mask],y[mask])
    models={"global":fit(np.ones(len(y),bool))}
    for group in np.unique(groups):
        mask=groups==group
        if mask.sum()>=min_rows and len(np.unique(y[mask]))==2:
            models[str(group)]=fit(mask)
    return models

def choose_weight(y,baseline,candidate,dates,min_days=60):
    y,b,c,d=map(np.asarray,(y,baseline,candidate,dates))
    valid=np.isfinite(y)&np.isfinite(b)&np.isfinite(c)
    y,b,c,d=(a[valid] for a in (y,b,c,d))
    if len(np.unique(d))<min_days:return 0.
    # Equal weight per date rather than per listed stock.
    def loss(w):
        err=(y-(b*(1-w)+c*w))**2
        return np.mean([err[d==day].mean() for day in np.unique(d)])
    return min((0.,.1,.25,.5),key=loss)

def coherent_path(close,step_log_returns):
    steps=np.asarray(step_log_returns,float)
    if steps.shape[-1]!=3 or close<=0:raise ValueError("Expected three log returns and positive close")
    return close*np.exp(np.cumsum(steps,axis=-1))
