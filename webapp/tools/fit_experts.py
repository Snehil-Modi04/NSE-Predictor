"""Train specialists, reserve a later calibration block, and freeze each dated set."""
import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
from scipy.special import expit
from forecast_core import experts as E
from factors import Universe,ROOT

def neural(x,y):
    rng=np.random.default_rng(830)
    params=[rng.normal(0,.12,(x.shape[1],20)),np.zeros(20),rng.normal(0,.025,(20,3)),np.zeros(3)]
    params=[v.astype('f') for v in params]
    avg=[np.zeros_like(v) for v in params]
    sq=[np.zeros_like(v) for v in params]
    step=0
    for _ in range(6):
        idx=rng.permutation(len(x))
        for off in range(0,len(x),2048):
            step+=1
            ix=idx[off:off+2048]
            a,b,c,d=params
            h=np.tanh(x[ix]@a+b)
            err=(expit(h@c+d)-y[ix])/len(ix)
            back=(err@c.T)*(1-h*h)
            gradients=(x[ix].T@back+.0006*a,back.sum(0),h.T@err+.0006*c,err.sum(0))
            for v,m,s,g in zip(params,avg,sq,gradients):
                m[:]=.9*m+.1*g
                s[:]=.999*s+.001*g*g
                v-=.004*(m/(1-.9**step))/(np.sqrt(s/(1-.999**step))+1e-7)
    return [v.tolist() for v in params]

def ridge(x,y,penalty):
    reg=penalty*np.eye(x.shape[1])
    reg[-1,-1]=0
    return np.linalg.solve(x.T@x+reg,x.T@y).tolist()

def train(values,t,y,cut,days):
    ix=np.where((t>=cut-950)&(t+3<cut-125)&np.isfinite(y).all(1))[0]
    val=np.where((t>=cut-125)&(t+3<cut)&np.isfinite(y).all(1))[0]
    x,g,z,bucket,sector=[v[ix] for v in values]
    scale=[(np.nanmean(v,0).tolist(),np.nanstd(v,0).clip(1e-6).tolist()) for v in [x,g,z]]
    a,b,c=E.design(x,g,z,scale)
    fit=y[ix].astype('f')
    groups=[]
    for labels in (bucket,sector):
        models={}
        for name in np.unique(labels):
            mask=labels==name
            if str(name) in ('','-1') or mask.sum()<850:continue
            models[str(name)]=ridge(a[mask],fit[mask],max(1000,mask.sum()*.04))
        groups.append(models)
    m=dict(scale=scale,groups=groups,graph=ridge(b,fit,6000),temporal=neural(c,fit),
           temperature=np.ones((3,4)).tolist(),bias=np.zeros((3,4)).tolist(),
           through=days[t[val].max()+3],trainedThrough=days[t[ix].max()+3],
           rows=len(ix),validationRows=len(val))
    # Regularised linear probability calibration on strictly subsequent observations.
    raw=E.score(m,[v[val] for v in values])
    for k in range(3):
        for q in range(4):
            ok=np.isfinite(raw[:,k,q])
            if ok.sum()<100:continue
            pred=raw[ok,k,q]-.5
            truth=y[val[ok],k]-.5
            centered=pred-pred.mean()
            coef=float(np.clip((centered@truth+100)/(centered@centered+100),.35,1.35))
            m['temperature'][k][q]=coef
            m['bias'][k][q]=float(np.clip((truth.mean()-coef*pred.mean())*.3,-.015,.015))
    return m

def main(file,latest=False):
    sample=np.load(file)
    a=sample['a'];days=sample['days'].tolist()
    if latest:
        import app
        u=app.universe(app.DB,tuple(d for d in days if d>=app.DATES[0]))
    else:u=Universe()
    assert u.days==days and list(u.idx)==sample['syms'].tolist()
    t,j=a[:,:2].astype(int).T
    raw=a[:,[2,5,8]]
    y=np.where(np.isfinite(raw),raw>0,np.nan)
    values=E.features(u,t,j,dict(zip(sample['names'],a[:,11:].T)))
    dest=ROOT/'expert_models.json'
    models=json.loads(dest.read_text()) if latest else {}
    dates=json.loads((ROOT/'model.json').read_text())['folds']
    for day in (dates[-1:] if latest else dates):
        models[day]=train(values,t,y,days.index(day),days)
        print(day,models[day]['rows'],len(models[day]['groups'][1]),flush=True)
    dest.with_suffix('.tmp').write_text(json.dumps(models,allow_nan=False))
    dest.with_suffix('.tmp').replace(dest)
    from forecast_core import world
    world.fit(u,dates,latest)
if __name__=='__main__':main(sys.argv[1],'--latest' in sys.argv)
