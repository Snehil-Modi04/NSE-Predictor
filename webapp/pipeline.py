"""Shared, portable V3 inference. All serialized parameters are data, never pickle."""
import numpy as np
import lightgbm as lgb
from scipy.special import expit
from functools import lru_cache
import json
from factors import ROOT

def standard(x,m):
    return np.nan_to_num((x-m['mu'])/m['sd']).clip(-5,5)

def linear(x,m):
    return standard(x,m)@m['w']+m['b']

@lru_cache(maxsize=80)
def tree(raw):
    return lgb.Booster(model_str=raw)

def predict_tree(raw,x):
    return tree(raw).predict(x,num_threads=1)

def cat(raw,x):
    # Symmetric CatBoost trees exported as numeric splits and leaves.
    y=np.zeros(len(x))
    for levels,values in raw['trees']:
        idx=np.zeros(len(x),int)
        for n,(k,b) in enumerate(levels):
            idx+=(x[:,k]>b).astype(int)<<n
        y+=np.asarray(values)[idx]
    return y*raw['scale']+raw['bias']

def components(f,m):
    def matrix(keys):return np.column_stack([f[k] for k in keys]).astype('f')
    market=linear(matrix(m['market_keys']),m['market'])*f['beta']
    sector=linear(matrix(m['sector_keys']),m['sector'])*f['sector_beta']
    return market,sector

def candidates(x,m):
    return np.column_stack([linear(x,m['ridge']),predict_tree(m['tree'],x),
        cat(m['cat'],standard(x,m['ridge']))])

def classifiers(x,m):
    x=x[:,m['direction_cols']]
    return np.column_stack([linear(x,m['logit']),tree(m['binary']).predict(x,raw_score=True,num_threads=1)])

def estimate(f,m,details=False):
    x=np.column_stack([f[k] for k in m['keys']]).astype('f')
    scale=np.clip(f['vol20'],.006,.08)
    mk,sec=components(f,m)
    preds=candidates(x,m)
    parts=np.column_stack([mk,sec,scale*preds[:,m['choice']]])
    parts*=m['shrink']
    parts[:,2]+=scale*m['median_adjustment']
    if 'active_direction' in m:
        prob=direction_prob(f,m['active_direction'])
    else:
        prob=expit(linear(classifiers(x,m),m['cal']))
    if 'peer' in m:
        from peers import predict
        alternative,_=predict(f,m['peer'])
        weight=m['peer']['weight']
        prob=(1-weight)*prob+weight*alternative
    if m.get('prob_weight',0):
        parts*=1-m['prob_weight']
        parts[:,2]+=m['prob_weight']*scale*m['prob_slope']*(prob-.5)
    w=predict_tree(m['quantile'],np.column_stack([x,preds.std(1)])).clip(.1)*scale
    before=prob
    if 'session' in m:
        sm=m['session']
        prob=(before+f['session'+str(sm['h'])]).clip(.01,.99)
        parts[:,0]+=sm['move_weight']*scale*m['prob_slope']*(prob-before)
    if details:return parts,prob,w,before
    return parts,prob,w

def labels(y,p,m):
    return np.where((y>0)&(p>=m['high']),'Bullish',np.where((y<0)&(p<=m['low']),'Bearish','No clear signal'))

@lru_cache(maxsize=10)
def load_v4(name):
    models=json.loads((ROOT/'folds'/name).read_text())
    file=ROOT/'peers'/name
    if not file.exists():
        raise ValueError('Missing peer forecasts for '+name[:10]+'. Complete the model fit or restore the peers folder.')
    if file.exists():
        for h,(m,peer) in enumerate(zip(models,json.loads(file.read_text()),strict=True),1):
            if peer['h']!=h or peer['through']!=m['through'] or peer['through']>=name[:10]:
                raise ValueError('Mismatched peer model')
            m.update(peer=peer,prob_weight=peer['alpha'],high=peer['high'],low=peer['low'],
                     fallback=peer['80'],regime_width={})
    return models

@lru_cache(maxsize=10)
def load(name):
    models=load_v4(name)
    entries=json.loads((ROOT/'session_models.json').read_text())[name[:10]]
    result=[]
    for h,(m,s) in enumerate(zip(models,entries,strict=True),1):
        if s['through']!=m['through'] or s['h']!=h or s['through']>=name[:10]:
            raise ValueError('Mismatched market session model')
        result.append(dict(m,session=s,peer=dict(m['peer'],**{'95':s['95'],'80':s['80']}),
                           fallback=s['80'],high=s['high'],low=s['low']))
    return result

def direction_prob(f,rule):
    x=np.column_stack([f[k] for k in rule['keys']]).astype('f')
    logits=np.column_stack([linear(x,rule['logit']),tree(rule['binary']).predict(x,raw_score=True,num_threads=1)])
    return expit(linear(logits,rule['cal']))

def attribution(row,m):
    """Decompose calibrated up log-odds. Native TreeSHAP and linear effects share a baseline."""
    if 'active_direction' in m:
        m=m['active_direction']
        keys=m['keys']
    else:
        keys=[m['keys'][i] for i in m['direction_cols']]
    x=np.array([[row[k] for k in keys]],dtype='f')
    shap=tree(m['binary']).predict(x,pred_contrib=True,num_threads=1)[0]
    linear_part=standard(x,m['logit'])[0]*m['logit']['w']
    raw=np.array([m['logit']['b'],shap[-1]])
    effects=np.stack([linear_part,shap[:-1]])
    cal=m['cal']
    scaled=(raw+effects.sum(1)-cal['mu'])/cal['sd']
    weights=np.array(cal['w'])/cal['sd']
    # Keep any saturation from standard() explicit, separate from feature effects.
    clip=float((scaled.clip(-5,5)-scaled)@cal['w'])
    base=float(cal['b']+((raw-cal['mu'])*weights).sum())
    contributions=weights@effects
    top=np.argsort(-np.abs(contributions))[:5]
    return dict(base=base,clipping=clip,other=float(contributions.sum()-contributions[top].sum()),
        terms=[dict(key=keys[i],value=float(contributions[i]),observed=bool(np.isfinite(x[0,i]))) for i in top],
        probability=float(expit(base+contributions.sum()+clip)))
