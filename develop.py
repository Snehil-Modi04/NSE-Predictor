"""Train base learners and obtain purged forward predictions. The test split is never opened."""
import os
for key in ['OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','VECLIB_MAXIMUM_THREADS']:
    os.environ[key]='1'
os.environ['OMP_NUM_THREADS']=os.environ.get('NSE_THREADS','4')
import sys
import time
import gc
import json
import shutil
import numpy as np
import pandas as pd
from panel import ROOT,DATA,OUT,load,groups,ranks,digest
from models import SPECS,save,fit,predict,restore

WORK=ROOT/'local_run'
FOLDS=[('2011-01-01','2014-01-01'),('2014-01-01','2016-01-01'),('2016-01-01','2018-01-01')]
def base_run():
    OUT.mkdir(exist_ok=True)
    WORK.mkdir(exist_ok=True)
    manifest={'data':{s:digest(DATA/(s+'.parquet')) for s in ('train','validation')},'weights':{}}
    train=load('train',report=True)
    val=load('validation',report=True)
    if train.exit[train.valid].max()>=val.date.min(): raise ValueError('overlapping train and validation')
    sl=train.block(FOLDS[0][0],FOLDS[-1][1])
    train.keys.iloc[sl].to_parquet(WORK/'oof.parquet',index=False)
    val.keys.to_parquet(WORK/'validation.parquet',index=False)
    slices=[(a,b,train,train.block(a,b)) for a,b in FOLDS]+[('2018-01-01','2024-01-01',val,slice(None))]
    audits=[]
    # No outcome availability filter at prediction time. Eligibility alone defines the scoring universe.
    for name in SPECS:
        t=time.monotonic()
        broad=name=='lgb_broad'
        p=load('train',broad=True) if broad else train
        oof=[]
        for a,b,q,s in slices:
            mask=p.fit_rows(a)
            last=p.exit[mask].max()
            if last>=q.date[s][0]: raise ValueError('fold overlap')
            row=dict(model=name,forecast_from=a,forecast_before=b,train_rows=int(mask.sum()),
                     last_train_exit=str(last),first_prediction=str(q.date[s][0]),
                     predicted_rows=len(q.date[s]))
            audits.append(row)
            model=fit(name,p,mask)
            raw=predict(name,model,q.x[s])
            if not np.isfinite(raw).all(): raise ValueError(name)
            pred=ranks(raw,groups(q.sid[s]))
            if q is val:
                path=save(name,model,WORK)
                # Check that the exported model generates the same outputs.
                m=restore(name,path)
                np.testing.assert_allclose(predict(name,m,q.x[:500]),raw[:500],atol=1e-7)
                manifest['weights'][name]=path.name
                np.save(WORK/(name+'_validation.npy'),pred)
                del m
            else:
                oof.append(pred)
            del model
        np.save(WORK/(name+'_oof.npy'),np.concatenate(oof))
        print(name,round(time.monotonic()-t,1),'seconds',flush=True)
        del p
        gc.collect()
    pd.DataFrame(audits).to_csv(OUT/'fold_audit.csv',index=False)
    (WORK/'manifest.json').write_text(json.dumps(manifest,indent=2))
if __name__=='__main__':
    if (OUT/'frozen.json').exists() or (OUT/'test_receipt.json').exists():
        sys.exit('This run is frozen. Use a clean working copy for a fresh development run.')
    base_run()
    if '--base-only' not in sys.argv:
        from select_models import run
        run()

