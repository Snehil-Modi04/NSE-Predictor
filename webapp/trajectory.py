"""Reconcile direct one-step signals with cumulative forecasts from the same close."""
from functools import lru_cache
import json
import numpy as np
from pipeline import ROOT,predict_tree
from peers import design
from session_model import score,inputs,summarize

@lru_cache(maxsize=1)
def models():
    return json.loads((ROOT/'path_models.json').read_text())

def market_inputs(u):
    if not hasattr(u,'trajectory_inputs'):
        u.trajectory_inputs=np.column_stack(inputs(summarize(u)))
    return u.trajectory_inputs

def direct(day,f,market):
    entries=models()[day]
    if len(entries)!=3:raise ValueError('Missing lead models')
    x=design(f)
    result=[]
    for h,m in enumerate(entries,1):
        if m['through']>=day or m['lead']!=h:raise ValueError('Invalid path model cutoff')
        p=m['prior']+predict_tree(m['tree'],x)+.8*score(market,m['market'])
        result.append(p.clip(.01,.99))
    return np.column_stack(result)

# Lower triangular map from three changes in units of the origin close to levels.
C=np.tril(np.ones((3,3)))
def reconcile(prob,move,scale,slopes,steps,weight=1.,mix=.75):
    """Solve a weighted least-squares problem with one path per stock."""
    # Match both estimated cumulative moves and direct daily increments.
    implied=slopes*(prob-.5)
    cumulative=mix*implied+(1-mix)*move/scale[:,None]
    daily=slopes[0]*(steps-.5)
    precision=np.diag([1.,.5,1./3])
    normal=C.T@precision@C+weight*np.eye(3)
    changes=(cumulative@precision@C+weight*daily)@np.linalg.inv(normal)
    levels=changes@C.T
    return (.5+levels/slopes).clip(.01,.99),levels*scale[:,None]

def project(day,prob,move,scale,slopes,steps,event):
    # Reduce the historical class imbalance in the direct heads without
    # setting a quota for the number of rising stocks.
    prior=np.array([m['prior'] for m in models()[day]])
    adjusted=steps+.75*(.5-prior)
    q,levels=reconcile(prob,move,scale,slopes,adjusted)
    # Feed the festival probability offset through the same price mapping.
    final=(q+event[:,None]).clip(.01,.99)
    event_move=(final-q)*slopes*scale[:,None]
    return final,levels,event_move
