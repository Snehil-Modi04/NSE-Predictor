"""Settled forecast diagnostics, including class imbalance."""
import numpy as np

def direction_metrics(actual,prob):
    a,p=np.asarray(actual),np.asarray(prob)
    mask=np.isfinite(a)&np.isfinite(p)
    y=a[mask]>0
    q=p[mask]
    if not len(y):return {"n":0}
    if np.any((q<0)|(q>1)):raise ValueError("Invalid probability")
    pred=q>.5
    return dict(n=len(y),accuracy=float(np.mean(pred==y)),
                baseline=float(max(y.mean(),1-y.mean())),
                up_recall=float(pred[y].mean()) if y.any() else None,
                down_recall=float((~pred[~y]).mean()) if (~y).any() else None,
                brier=float(np.mean((q-y)**2)),predicted_up=float(pred.mean()))

def conformal_radius(errors,coverage=.95):
    x=np.sort(np.abs(np.asarray(errors,float)))
    x=x[np.isfinite(x)]
    if not 0<coverage<1:raise ValueError("Invalid coverage")
    k=int(np.ceil((len(x)+1)*coverage))
    return float(x[k-1]) if 0<k<=len(x) else float("inf")
