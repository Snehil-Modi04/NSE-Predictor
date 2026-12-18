"""Explicit final evaluation of one frozen predictor only. No fitting or model comparison."""
import os
for key in ['OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','VECLIB_MAXIMUM_THREADS']:
    os.environ[key]='1'
os.environ['OMP_NUM_THREADS']=os.environ.get('NSE_THREADS','4')
import argparse
import json
from datetime import datetime, timezone
import numpy as np
import pandas as pd
from panel import ROOT, DATA, OUT, digest,load,ranks,engineer,groups
from models import restore,predict,features
from metrics import ic_table,basket,basket_stats,hac_interval

def check_lock(folder):
    frozen=folder/'frozen.json'
    lock=json.loads(frozen.read_text())
    for name,sha in lock['code_hash'].items():
        if digest(ROOT/name)!=sha:
            raise ValueError('Code changed after freeze: '+name)
    for name,m in lock['models'].items():
        path=folder/'model'/m['filename']
        if digest(path)!=m['sha256'] or features(name)!=m['features']:
            raise ValueError('Changed model or features: '+name)
    return lock

def score(folder,lock,x,bounds):
    scores=np.zeros(len(x),dtype=float)
    for name,m in lock['models'].items():
        model=restore(name,folder/'model'/m['filename'])
        scores+=m['weight']*ranks(predict(name,model,x),bounds)
    if not np.isfinite(scores).all():
        raise ValueError('Invalid forecasts')
    return scores

def run():
    receipt=OUT/'test_receipt.json'
    if receipt.exists():
        raise RuntimeError('This run has already been evaluated. Read results/test_metrics.json.')
    lock=check_lock(OUT)
    for name in ['train','validation']:
        if digest(DATA/(name+'.parquet'))!=lock['data_hash'][name]:
            raise ValueError('Development file changed after selection')
    with receipt.open('x') as f:
        json.dump(dict(frozen_sha=digest(OUT/'frozen.json'),utc=datetime.now(timezone.utc).isoformat(),
                       model=lock['winner']),f,indent=2)
    p=load('test')
    scores=score(OUT,lock,p.x,p.bounds)
    ic=ic_table(p.keys,scores[:,None])[0]
    lo,hi=hac_interval(ic)
    b=basket(p.keys,scores)
    ic.rename('rank_ic').to_csv(OUT/'test_daily.csv')
    b.to_csv(OUT/'test_baskets.csv',index=False)
    # Report every available signal locally, including those whose outcomes were missing.
    q=p.keys[['date','asset','sid']].copy()
    q['score']=scores
    q['rank']=q.groupby('date').score.rank(ascending=False,method='first').astype('int32')
    q.to_parquet(OUT/'predictions.parquet',index=False)
    result=dict(model=lock['winner'],test_hash=digest(DATA/'test.parquet'),n_scored=len(p.x),
        labels=int(p.valid.sum()),missing_inside=int((~p.valid&~np.isnat(p.exit)).sum()),
        right_censored=int(np.isnat(p.exit).sum()),ic_days=len(ic),
        first=str(ic.index.min().date()),last=str(ic.index.max().date()),mean_ic=float(ic.mean()),
        mean_ic_interval=[lo,hi],positive_day_fraction=float((ic>0).mean()),
        year_ic={str(y):v for y,v in ic.groupby(ic.index.year).mean().items()},**basket_stats(b))
    js=json.dumps(result,indent=2,default=float,allow_nan=False)
    (OUT/'test_metrics.json').write_text(js+'\n')
    print(js)
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--final',action='store_true',required=True,help='Open the holdout once, after selection')
    ap.parse_args()
    run()

