"""Fit chronological train, tuning, probability/width calibration and signal cutoffs."""
import sys,json,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from pipeline import *
from context_features import EXTRA, FAMILIES
from guard import choose,calibrate_move
from selection import tune as tune_tree,diagnostics
from sklearn.linear_model import Ridge,LogisticRegression
from catboost import CatBoostRegressor
from scipy.special import expit

def line(x,y,penalty,classification=False):
    mu=np.nanmean(x,0);sd=np.nanstd(x,0)
    m=dict(mu=np.nan_to_num(mu).tolist(),sd=np.where(sd>1e-8,sd,1).tolist())
    z=standard(x,m)
    est=LogisticRegression(C=1/penalty,max_iter=200) if classification else Ridge(alpha=penalty)
    est.fit(z,y)
    m.update(w=est.coef_.ravel().tolist(),b=float(np.ravel(est.intercept_)[0]))
    return m

def gb(x,y,obj='regression',count=40):
    return lgb.train(dict(objective=obj,alpha=.80,num_threads=3,verbosity=-1,
        learning_rate=.075,num_leaves=12,min_data_in_leaf=350,seed=19,force_col_wise=True,
        max_bin=63),lgb.Dataset(x,label=y),num_boost_round=count)

def cb(x,y):
    b=CatBoostRegressor(depth=5,iterations=45,learning_rate=.08,thread_count=3,
        verbose=False,allow_writing_files=False,random_seed=52)
    b.fit(x,y)
    with tempfile.TemporaryDirectory() as path:
        p=Path(path)/'model.json'
        b.save_model(str(p),format='json')
        doc=json.loads(p.read_text())
    s,bias=doc['scale_and_bias']
    out=dict(scale=s,bias=bias[0],trees=[([(v['float_feature_index'],v['border']) for v in t['splits']],t['leaf_values']) for t in doc['oblivious_trees']])
    assert np.allclose(cat(out,x[:500]),b.predict(x[:500]),atol=1e-6)
    return out


def fit(start,h):
    cut=days.index(start)
    t=a[:,0].astype(int)
    y,mkt,sector=a[:,2+3*(h-1):5+3*(h-1)].T
    valid=np.isfinite(y)
    def block(lo,hi,limit):
        ix=np.where(valid&(t>=lo)&(t+h<hi))[0]
        return rng.choice(ix,min(limit,len(ix)),replace=False)
    train=block(cut-950,cut-250,100000)
    tune=block(cut-250,cut-160,42000)
    cal=block(cut-160,cut-100,36000)
    gate=block(cut-100,cut,60000)
    test=np.where((t>=cut)&(t<end)&(t+h<end)&valid)[0]
    m=dict(market_keys=context,sector_keys=['sector1','sector5','sector20','sector60','market1','market20'])
    def matrix(idx,keys):
        return a[np.ix_(idx,[11+names.index(k) for k in keys])]
    def inputs(idx):
        return {key:a[idx,11+i] for i,key in enumerate(names)}
    unique=train[np.unique(t[train],return_index=True)[1]]
    m['market']=line(matrix(unique,context),mkt[unique],3500)
    secidx=train[a[train,11+names.index('sector_beta')]>0]
    secidx=secidx[np.unique(np.column_stack([t[secidx],sector[secidx]]),axis=0,return_index=True)[1]]
    m['sector']=line(matrix(secidx,m['sector_keys']),sector[secidx],5000)
    f=inputs(train)
    vol=f['vol20'].clip(.006,.08)
    residual=((y[train]-f['beta']*mkt[train]-f['sector_beta']*sector[train])/vol).clip(-4,4)
    x=a[train,11:]
    importance=gb(x,residual,count=22).feature_importance('gain')+gb(x,(y[train]>0).astype(int),'binary',22).feature_importance('gain')*4
    keep=set(np.argsort(importance)[-54:])|{names.index(k) for k in ['vol20','stock1','delivery','rel_volume20','macd','rsi14','market1','sector1','vs_nifty5','bb_position20','trend_regime','risk_regime','rank20']}
    keep.update(i for i,k in enumerate(names) if k in EXTRA)
    keep={i for i in keep if np.isfinite(x[:,i]).sum()>=1000 and np.nanstd(x[:,i])>1e-8}
    m['keys']=keys=[names[k] for k in sorted(keep)]
    x=matrix(train,keys)
    m['ridge']=line(x,residual,4500)
    m['tree']=gb(x,residual).model_to_string()
    m['cat']=cb(standard(x,m['ridge']),residual)
    # Avoid duplicated daily market observations dominating the probability model.
    local_features=set(FAMILIES['Ownership']+FAMILIES['Ranking']+['earnings_yield'])
    m['direction_cols']=[i for i,k in enumerate(keys) if k in local_features or (
        k not in EXTRA and k not in context and not k.startswith(('sector','nifty','vs_nifty','relative','residual')))]
    dx=x[:,m['direction_cols']]
    dy=(y[train]>0).astype(int)
    model,search=tune_tree(dx,dy,matrix(tune,keys)[:,m['direction_cols']],y[tune]>0,52+cut+h)
    m['binary']=model.model_to_string()
    m['search']=search
    if start==starts[-1]:
        params=search['trials'][search['best']]['params']
        m['diagnostics']=diagnostics(model,params,[keys[i] for i in m['direction_cols']],dx,dy,
                                      matrix(gate,keys)[:,m['direction_cols']],y[gate]>0)
        from selection import binary
        m['full_feature_check']=diagnostics(binary(x,dy,params),params,keys,x,dy,matrix(gate,keys),y[gate]>0)
    m['logit']=line(dx,y[train]>0,2500,True)
    v=matrix(tune,keys);vf=inputs(tune)
    raw=candidates(v,m)
    vol=vf['vol20'].clip(.006,.08)
    moves=(sum(components(vf,m))[:,None]+raw*vol[:,None])
    m['tuning_mae']=np.mean(abs(y[tune,None]-moves),0).tolist()
    best=m['choice']=int(np.argmin(m['tuning_mae']))
    z=moves[:,best]
    m['shrink']=float(np.clip(z@y[tune]/max(z@z,1e-9),0,1))
    # Difference between the mean and median standardized move on past observations.
    norm=(y[train]/f['vol20'].clip(.006,.08)).clip(-4,4)
    m['median_adjustment']=float(np.median(norm)-norm.mean())
    m['horizon']=h
    m['prior']=float((y[train]>0).mean())
    m['quantile']=gb(np.column_stack([v,raw.std(1)]),abs((y[tune]-m['shrink']*z)/vol-m['median_adjustment']),'quantile').model_to_string()
    # A separate calibration stage compares three intercepts on later dates.
    m['cal']=line(classifiers(v,m),y[tune]>0,7000,True)
    blend=.5*m['prior']+.5*float((y[tune]>0).mean())
    intercepts=[float(np.log(blend/(1-blend))),m['cal']['b'],float(np.log(m['prior']/(1-m['prior'])))]
    logits=linear(classifiers(matrix(cal,keys),m),m['cal'])-m['cal']['b']
    loss=[float(np.mean((expit(logits+b)-(y[cal]>0))**2)) for b in intercepts]
    m['calibration_brier']=loss
    # Shrink the selected intercept toward the longer-run base rate.
    m['cal']['b']=float(.5*intercepts[0]+.5*intercepts[np.argmin(loss)])
    parts,p,w=estimate(inputs(gate),m)
    choose(m,start,h,inputs(gate),parts.sum(1),p,y[gate],t[gate])
    calibrate_move(m,norm,inputs(cal),inputs(gate),y[cal],y[gate],t[cal],t[gate],parts,p)
    m['rows']=[len(train),len(tune),len(cal),len(gate)]
    m['through']=days[cut-1]
    print(start,h,best,m['shrink'],m['high'],m['low'],len(keys),'ranker5' in keys,flush=True)
    if len(test):
        parts,p,w=estimate(inputs(test),m)
        np.savez(dest/f'{start}-{h}.npz',t=t[test],j=a[test,1].astype(int),y=y[test],p=p,w=w,r=parts.sum(1),state=inputs(test)['state'])
    return m

z=np.load(sys.argv[1])
a=z['a'];names=z['names'].tolist();context=z['context'].tolist();days=z['days'].tolist()
dest=Path(sys.argv[2]);dest.mkdir(exist_ok=True)
starts=['2025-01-01','2025-07-01','2026-01-01','2026-07-01','2026-12-18']
starts=[next(d for d in days if d>=s) for s in starts]
latest='--latest' in sys.argv
if latest:
    starts=json.loads((ROOT/'model.json').read_text())['folds']+[days[-1]]
for i,start in enumerate(starts):
    if latest and start!=days[-1]:continue
    rng=np.random.default_rng(155+i)
    end=days.index(starts[i+1]) if i+1<len(starts) else len(days)
    fp=ROOT/'folds'/(start+'.json')
    if fp.exists() and '--resume' in sys.argv:continue
    result=[fit(start,h) for h in (1,2,3)]
    fp.with_suffix('.tmp').write_text(json.dumps(result,allow_nan=False))
    fp.with_suffix('.tmp').replace(fp)
(ROOT/'model.tmp').write_text(json.dumps(dict(version='returns-v3.3',folds=starts,features=names),indent=2))

(ROOT/'model.tmp').replace(ROOT/'model.json')
