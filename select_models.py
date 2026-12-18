"""Two-stage validation. Both stack and performance weights come from training OOF data."""
import os
for key in ['OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','VECLIB_MAXIMUM_THREADS']:
    os.environ[key]='1'
from pathlib import Path
import shutil,json
import pandas as pd
import numpy as np
from metrics import ic_table,basket,basket_stats,hac_interval
from panel import ROOT,DATA,OUT,ranks,groups,digest
from models import SPECS,features
from develop import WORK

# Preregistered model pools. Every pool is tried under all three combination methods.
POOLS={
'compact':'elastic lgb_full',
'trees':'cat lgb_full',
'linear_tree':'ridge elastic cat lgb_full',
'rank_mix':'elastic lgb_full cat lambda',
'nonlinear':'cat lgb_full mlp',
'diverse':'elastic lgb_full cat mlp',
'context':'elastic lgb_context cat mlp',
'price':'ridge lgb_price cat mlp',
'lean':'ridge lgb_lean lambda',
'transfer':'elastic lgb_full lgb_broad cat',
'five':'elastic lgb_full cat lambda mlp',
'six':'ridge elastic lgb_full cat lambda mlp',
'full_mix':'ridge elastic lgb_full lgb_context lgb_broad cat lambda mlp',
'all':' '.join(SPECS)
}
METHODS=['single','equal','performance','stacking']
TIE=.001
PENALTY=.002
CUTOFF='2021-01-01'

def choose(scores):
    """Keep the best individual if it leads. Prefer the stack for a near tie among blends."""
    ens={m:scores[m] for m in METHODS[1:]}
    best=max(ens,key=ens.get)
    if scores['single']>ens[best]:
        return 'single'
    if max(ens.values())-min(ens.values())<=TIE+1e-12 and ens['stacking']>=scores['single']:
        return 'stacking'
    return best

def matrix(tag):
    return np.column_stack([np.load(WORK/(m+'_'+tag+'.npy'),allow_pickle=False) for m in SPECS])

def blend_weights(keys,preds):
    # Daily balanced ridge. No val/test examples or in-sample fitted scores are used.
    model_names=list(SPECS)
    ic=ic_table(keys,preds)
    ic.columns=model_names
    ic.mean().rename('train_oof_ic').to_csv(OUT/'train_forward_ic.csv')
    bounds=groups(keys.sid.to_numpy())
    v=keys.y5_bp.notna().to_numpy()
    y=ranks(keys.y5_bp.to_numpy(float),bounds)[v].astype(float)
    c=np.add.reduceat(v.astype(int),bounds[:-1])
    w=np.repeat(1/np.maximum(1,c),np.diff(bounds))[v]
    w/=w.sum()
    x=preds[v].astype(float)
    x-=w@x
    y-=w@y
    gram=x.T@(x*w[:,None])
    rhs=x.T@(y*w)
    W={m:('single',{m:1.}) for m in model_names}
    for pool,s in POOLS.items():
        ms=s.split()
        ids=[model_names.index(m) for m in ms]
        perf=np.maximum(ic[ms].mean().to_numpy(),0)
        if not perf.sum(): perf=np.ones(len(ms))
        ridge=np.linalg.solve(gram[np.ix_(ids,ids)]+PENALTY*np.eye(len(ms)),rhs[ids])
        # The shared intercept cannot change same-day order. Stack coefficients can be negative.
        for method,vals in [('equal',np.ones(len(ms))/len(ms)),('performance',perf/perf.sum()),('stacking',ridge)]:
            W[method+'__'+pool]=(method,dict(zip(ms,map(float,vals))))
    return W

def validation_period(keys,start,end):
    # Purge the internal validation boundary as well, before computing any metrics.
    ex=keys.exit_5_date
    return ((keys.date>=start)&(keys.date<end)&ex.notna()&(ex<end)).to_numpy()

def table(keys,preds,W):
    weights=np.array([[v.get(m,0.) for _,v in W.values()] for m in SPECS])
    scores=preds@weights
    ranks_ic=ic_table(keys,scores)
    ranks_ic.columns=list(W)
    return scores,ranks_ic

def run():
    if (OUT/'frozen.json').exists() or (OUT/'test_receipt.json').exists():
        raise RuntimeError('Existing frozen run')
    manifest=json.loads((WORK/'manifest.json').read_text())
    for s,sha in manifest['data'].items():
        if s not in ('train','validation') or digest(DATA/(s+'.parquet'))!=sha:
            raise ValueError('Wrong development data')
    info=pd.read_csv(OUT/'fold_audit.csv')
    if not (info.last_train_exit<info.first_prediction).all() or len(info)!=len(SPECS)*4:
        raise ValueError('Fold audit failed')
    oof=pd.read_parquet(WORK/'oof.parquet')
    W=blend_weights(oof,matrix('oof'))
    del oof
    pd.DataFrame([dict(candidate=k,method=m,**v) for k,(m,v) in W.items()]).fillna(0).to_csv(OUT/'weights.csv',index=False)
    keys=pd.read_parquet(WORK/'validation.parquet')
    preds=matrix('validation')
    # Stage A. Choose ONE member per family based solely on 2018-20.
    early=validation_period(keys,'2018-01-01',CUTOFF)
    _,ic=table(keys[early],preds[early],W)
    short=pd.DataFrame([dict(candidate=k,method=m,mean_ic=ic[k].mean(),
        **{str(y):r for y,r in ic[k].groupby(ic.index.year).mean().items()}) for k,(m,v) in W.items()])
    short.sort_values('mean_ic',ascending=False).to_csv(OUT/'shortlist.csv',index=False)
    finalists={m:short.loc[short[short.method==m].mean_ic.idxmax(),'candidate'] for m in METHODS}
    del _
    # Stage B. Choose the method using only 2021-23. No fitting on this period.
    late=validation_period(keys,CUTOFF,'2024-01-01')
    finalist_weights={k:W[k] for k in finalists.values()}
    scored=keys[late]
    scores,ic2=table(scored,preds[late],finalist_weights)
    ic2.to_csv(OUT/'validation_daily.csv')
    means={m:float(ic2[k].mean()) for m,k in finalists.items()}
    method=choose(means)
    pick=finalists[method]
    items=[]
    for i,(m,k) in enumerate(finalists.items()):
        lo,hi=hac_interval(ic2[k]-ic2[finalists['single']])
        b=basket(scored,scores[:,i])
        items.append(dict(method=m,candidate=k,selected=k==pick,mean_ic=means[m],
             delta_vs_single=means[m]-means['single'],delta_ci_low=lo,delta_ci_high=hi,
             positive_days=(ic2[k]>0).mean(),**{str(y):r for y,r in ic2[k].groupby(ic2.index.year).mean().items()},
             **basket_stats(b)))
    board=pd.DataFrame(items)
    board.to_csv(OUT/'finalists.csv',index=False)
    print(board[['method','candidate','mean_ic','delta_vs_single','selected']].to_string(index=False))
    dest=OUT/'model'
    dest.mkdir(exist_ok=True)
    models={}
    for name,weight in W[pick][1].items():
        f=manifest['weights'][name]
        shutil.copyfile(WORK/f,dest/f)
        models[name]=dict(weight=weight,filename=f,features=features(name),sha256=digest(dest/f))
    lock=dict(winner=pick,method=method,models=models,data_hash=manifest['data'],
              metric='mean daily Spearman IC',selection_period='2021-2023',tie=TIE,
              code_hash={p:digest(ROOT/p) for p in ['panel.py','models.py','develop.py','select_models.py','metrics.py','evaluate.py']})
    (OUT/'frozen.json').write_text(json.dumps(lock,indent=2)+'\n')
    print('Frozen',pick,flush=True)
if __name__=='__main__':
    run()

