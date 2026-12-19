"""Tuning and diagnostics restricted to earlier sessions in each fold."""
import numpy as np
import lightgbm as lgb
from scipy.special import expit
from context_features import FAMILIES

def binary(x,y,params):
    opts=dict(objective='binary',num_threads=3,verbosity=-1,seed=19,
              force_col_wise=True,max_bin=63,**params)
    n=opts.pop('rounds')
    return lgb.train(opts,lgb.Dataset(x,label=y),num_boost_round=n)

def tune(x,y,v,target,seed):
    import optuna
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    # Fixed random subset of the training window for the search. Refit on all training rows.
    take=np.random.default_rng(seed).choice(len(x),min(40000,len(x)),replace=False)
    u,w=x[take],y[take]
    study=optuna.create_study(sampler=optuna.samplers.TPESampler(seed=seed,n_startup_trials=4))
    study.enqueue_trial(dict(num_leaves=12,min_data_in_leaf=350,learning_rate=.075,rounds=40,lambda_l2=0.0))
    def objective(t):
        params=dict(num_leaves=t.suggest_int('num_leaves',5,18),
                    min_data_in_leaf=t.suggest_int('min_data_in_leaf',250,900,step=50),
                    learning_rate=t.suggest_float('learning_rate',.035,.10),
                    rounds=t.suggest_int('rounds',20,55,step=5),
                    lambda_l2=t.suggest_float('lambda_l2',0.,50.))
        model=binary(u,w,params)
        pred=model.predict(v,num_threads=3)
        return float(np.mean((pred-target)**2))
    study.optimize(objective,n_trials=7)
    results=[dict(params=t.params,brier=t.value) for t in study.trials]
    return binary(x,y,study.best_params),dict(trials=results,best=study.best_trial.number)

def diagnostics(model,params,keys,x,y,v,target):
    # Refit with a family removed. Compare only the binary tree, on unseen gate dates.
    def loss(m,z):return float(np.mean((m.predict(z,num_threads=3)-target)**2))
    baseline=loss(model,v)
    withhold={}
    for name,family in FAMILIES.items():
        cols=[i for i,k in enumerate(keys) if k not in family]
        if len(cols)==len(keys):continue
        b=binary(x[:,cols],y,params)
        withhold[name]=loss(b,v[:,cols])-baseline
    sv=model.predict(v[:1500],pred_contrib=True,num_threads=3)[:,:-1]
    return dict(tree_brier=baseline,without_minus_full=withhold,
                mean_abs_shap=dict(zip(keys,np.abs(sv).mean(axis=0))))
