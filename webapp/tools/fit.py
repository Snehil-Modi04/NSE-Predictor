"""Run from project root with python webapp/tools/fit.py data"""
from pathlib import Path
import sys,json
import numpy as np
import pandas as pd
import lightgbm as lgb
from sklearn.linear_model import LogisticRegression
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from engine import design,market_vol,BASKET,NAMES

def load(split):
    cols=['asset','sid','symbol','eligible','series','open_paise','high_paise','low_paise','close_paise']
    df=pd.read_parquet(Path(sys.argv[1])/(split+'.parquet'),columns=cols)
    df=df[df.series.eq('EQ')].sort_values(['asset','sid'])
    start=df.sid.min()
    basket=df[df.symbol.isin(BASKET)].pivot_table(index='symbol',columns='sid',values='close_paise').reindex(columns=range(start,df.sid.max()+1)).fillna(0)
    mv=market_vol(basket.to_numpy()/100)
    groups=[]
    for _,d in df.groupby('asset',sort=False):
        if len(d)<25 or not d.eligible.any():continue
        offset=d.sid.iloc[0]
        ids=d.sid.to_numpy()-offset
        b=np.zeros((ids[-1]+1,4))
        b[ids]=d[cols[-4:]].to_numpy()/100
        mask=np.zeros(len(b),bool)
        mask[ids]=d.eligible.to_numpy()
        x,v,ok=design(b,mv[offset-start:offset-start+len(b)])
        c=b[20:,3]
        i=np.flatnonzero(ok&mask[20:])
        i=i[i+3<len(c)]
        future=c[i[:,None]+np.arange(1,4)]
        y=(future/c[i,None]-1)/v[i,None]
        y[future<=0]=np.nan
        groups.append(np.column_stack((x[i],i+offset-start,y)))
    rows=np.vstack(groups)
    print(split,rows.shape,flush=True)
    return rows[:,:-4],rows[:,-4],rows[:,-3:]

def fit(x,y,obj):
    return lgb.train(dict(objective=obj,alpha=.80,num_threads=4,verbosity=-1,
        learning_rate=.10,num_leaves=10,min_data_in_leaf=1000,seed=19,force_col_wise=True),
        lgb.Dataset(x,label=y),num_boost_round=36)

X,_,Y=load('train')
V,t,Z=load('validation')
out=dict(version='returns-v2',features=NAMES+['basket_vol'],models=[])
for j in range(3):
    i=np.isfinite(Y[:,j])
    x=X[i];y=Y[i,j]
    ridge=np.linalg.solve(x.T@x+3000*np.eye(x.shape[1]),x.T@y.clip(-4,4))
    point=fit(x,y.clip(-4,4),'regression')
    direction=fit(x,(y>0).astype(int),'binary')
    i=np.isfinite(Z[:,j])
    v=V[i];z=Z[i,j]
    early=t[i]<730
    late=t[i]>=733
    tree=point.predict(v,num_threads=4)
    linear=v@ridge
    residual=abs(z-(linear+tree)/2)
    features=np.column_stack((v,abs(linear-tree)))
    width=fit(features[early],residual[early],'quantile')
    ratio=residual[late]/width.predict(features[late],num_threads=4).clip(.1)
    score=direction.predict(v[late],raw_score=True,num_threads=4)
    cal=LogisticRegression().fit(score[:,None],z[late]>0)
    out['models'].append(dict(ridge=ridge.tolist(),point=point.model_to_string(),
        direction=direction.model_to_string(),width=width.model_to_string(),
        platt=[float(cal.coef_[0,0]),float(cal.intercept_[0])],
        fallback=float(np.sort(ratio)[int(np.ceil(.8*(len(ratio)+1)))-1])))
    print(j,out['models'][-1]['platt'],flush=True)
(ROOT/'model.json').write_text(json.dumps(out))
