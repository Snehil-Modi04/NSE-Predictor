"""Fixed CPU models. No internal random validation split and no early stopping."""
import json
import os
from pathlib import Path
import numpy as np
import lightgbm as lgb
from catboost import CatBoostRegressor
from sklearn.linear_model import Ridge, ElasticNet
from panel import SETS,COLS,groups

THREADS=int(os.environ.get('NSE_THREADS','4'))
SEED=24558
SPECS={
    'ridge':('ridge','core'),
    'elastic':('elastic','full'),
    'lgb_lean':('lgb','lean'),
    'lgb_core':('lgb','core'),
    'lgb_price':('lgb','price'),
    'lgb_full':('lgb','full'),
    'lgb_context':('lgb','context'),
    'cat':('cat','full'),
    'lambda':('lambda','full'),
    'lgb_broad':('lgb','full'),
    'mlp':('mlp','full')
}
def features(name):
    return SETS[SPECS[name][1]]
def design(name,x):
    return np.ascontiguousarray(x[:,[COLS.index(f) for f in features(name)]])

def fit(name,p,mask):
    kind,_=SPECS[name]
    x=design(name,p.x[mask])
    y=p.y[mask]
    w=p.w[mask].astype(float)
    w/=w.mean()
    if kind in ('ridge','elastic'):
        model=Ridge(alpha=250,solver='cholesky') if kind=='ridge' else ElasticNet(
            alpha=.00035,l1_ratio=.2,tol=1e-5,max_iter=3000,selection='cyclic')
        model.fit(x.astype(float),y.astype(float),sample_weight=w)
        return {'coef':model.coef_.tolist(),'intercept':float(model.intercept_)}
    if kind=='mlp':
        # Exactly eight passes. Shuffle only fitting rows. No random held-out validation fraction.
        from sklearn.neural_network import MLPRegressor
        model=MLPRegressor(hidden_layer_sizes=(32,16),activation='relu',solver='adam',
            learning_rate_init=.003,alpha=.05,batch_size=2048,early_stopping=False,
            random_state=SEED,shuffle=True)
        for _ in range(8):
            model.partial_fit(x,y,sample_weight=w.astype('float32'))
        return {**{f'W{i}':v for i,v in enumerate(model.coefs_)},
                **{f'b{i}':v for i,v in enumerate(model.intercepts_)}}
    if kind=='cat':
        model=CatBoostRegressor(loss_function='RMSE',iterations=105,depth=5,learning_rate=.06,
            random_seed=SEED,l2_leaf_reg=25,thread_count=THREADS,allow_writing_files=False,
            verbose=False,has_time=True,bootstrap_type='No',random_strength=0,border_count=63)
        return model.fit(x,y,sample_weight=w)
    params=dict(num_leaves=15,max_depth=5,learning_rate=.055,min_data_in_leaf=650,
        lambda_l2=40,max_bin=63,feature_fraction=1.,num_threads=THREADS,seed=SEED,
        verbosity=-1,deterministic=True,force_col_wise=True)
    if kind=='lambda':
        sizes=np.diff(groups(p.sid[mask]))
        # Integer grades 0..4 are return quintiles within each trading session.
        grades=np.clip(np.floor((y+.5)*5),0,4).astype('int32')
        train=lgb.Dataset(x,label=grades,group=sizes)
        params.update(objective='lambdarank',metric='ndcg',lambdarank_truncation_level=20,
                      label_gain=[0,1,2,3,4],min_data_in_leaf=350,lambda_l2=6)
        return lgb.train(params,train,num_boost_round=45)
    params.update(objective='regression')
    return lgb.train(params,lgb.Dataset(x,label=y,weight=w),num_boost_round=90)

def predict(name,model,x):
    a=design(name,x)
    if SPECS[name][0]=='mlp':
        for i in range(3):
            a=a@model[f'W{i}']+model[f'b{i}']
            if i<2:
                a=np.maximum(a,0)
        return a.ravel()
    if isinstance(model,dict):
        return a@np.array(model['coef'])+model['intercept']
    if SPECS[name][0]=='cat':
        return model.predict(a,thread_count=THREADS)
    return model.predict(a,num_threads=THREADS)

def save(name,model,directory):
    directory=Path(directory)
    if SPECS[name][0]=='mlp':
        path=directory/(name+'.npz')
        np.savez(path,**model)
    elif isinstance(model,dict):
        path=directory/(name+'.json')
        path.write_text(json.dumps(model,indent=2))
    elif SPECS[name][0]=='cat':
        path=directory/(name+'.cbm')
        model.save_model(str(path))
    else:
        path=directory/(name+'.txt')
        model.save_model(str(path))
    return path

def restore(name,path):
    kind=SPECS[name][0]
    if kind=='mlp':
        with np.load(path,allow_pickle=False) as arrays:
            return dict(arrays)
    if kind in ('ridge','elastic'):
        return json.loads(path.read_text())
    if kind=='cat':
        return CatBoostRegressor().load_model(str(path))
    return lgb.Booster(model_file=str(path))

