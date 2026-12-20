"""Compare stored v4 and v5 models on identical dates, plus calendar ablations."""
from pathlib import Path
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from pipeline import estimate,load_v4,load,labels,ROOT
from engine import BASKET
from peers import predict,radius
import numpy as np,pandas as pd

def evaluate(file):
    z=np.load(file)
    a=z['a']
    t=a[:,0].astype(int)
    j=a[:,1].astype(int)
    days=list(z['days'])
    dates=json.loads((ROOT/'model.json').read_text())['folds']
    levels=z["nifty500"] if "nifty500" in z else pd.concat([pd.read_csv(ROOT/n) for n in ['macro.csv','indices.csv']]).set_index('date').nifty_500.reindex(days).to_numpy()
    from study_sessions import history,Universe,compare,inputs
    from session_model import adjustments
    hist=history(Universe())
    assert hist.date.tolist()[-len(days):]==days
    variants=compare(hist,dates)
    deployed=adjustments(days,inputs(hist.iloc[-len(days):].reset_index(drop=True)),json.loads((ROOT/'session_models.json').read_text()))
    report={}
    for h in (1,2,3):
        frames=[]
        y=a[:,3*h-1]
        for day,end in zip(dates,dates[1:]):
            cut,stop=days.index(day),days.index(end)
            ix=np.where((t>=cut)&(t<stop)&np.isfinite(y))[0]
            f=dict(zip(z['names'],a[ix,11:].T))
            old=load_v4(day+'.json')[h-1]
            f.update({key:v[t[ix]] for key,v in deployed.items()})
            new=load(day+'.json')[h-1]
            r,p,_=estimate(f,old)
            b,q,w=estimate(f,new)
            _,beat=predict(f,new['peer'])
            bench=levels[t[ix]+h]/levels[t[ix]]-1
            calls=labels(b.sum(1),q,new)
            alts={}
            for name,values in variants.items():
                change=values[-len(days):,h-1][t[ix]]
                prob=(p+change).clip(.01,.99)
                movement=r.sum(1)+new['session']['move_weight']*new['prob_slope']*f['vol20'].clip(.006,.08)*(prob-p)
                if name=='both':
                    np.testing.assert_allclose(q,prob,atol=1e-6)
                    np.testing.assert_allclose(movement,b.sum(1),atol=1e-6)
                alts[name]=prob
                alts[name+'Move']=movement
            frames.append(pd.DataFrame(dict(t=t[ix],j=j[ix],test=t[ix]+h<stop,
                y=y[ix],base=r.sum(1),move=b.sum(1),p=p,q=q,w=w,
                pooled=new['peer']['95'],beat=beat,bench=bench,calls=calls,**alts)))
        df=pd.concat(frames).sort_values(['j','t']).reset_index(drop=True)
        err=abs(df.y-df.move).to_numpy()/df.w.to_numpy()
        pool=df.pooled.to_numpy()
        width=np.empty(len(df))
        for _,group in df.groupby('j'):
            times=group.t.to_numpy()
            left=np.searchsorted(times,times-h-503)
            right=np.searchsorted(times,times-h,side='right')
            offset=group.index[0]
            for i,l,r in zip(group.index,left,right):
                width[i]=radius(err[offset+max(l,r-250):offset+r],pool[i])
        df['width']=df.w*width
        def metrics(d):
            up=d.y>0
            hit=lambda p:100*((p>.5)==up).mean()
            mae=lambda p:100*abs(d.y-p).mean()
            miss=abs(d.y-d.move)-d.width
            beat=d.y>d.bench
            valid=d.bench.notna()
            # Resample whole blocks of dates, keeping contemporaneous stocks together.
            daily=pd.DataFrame(dict(t=d.t,n=1,
                hits=((d.q>.5)==up).astype(int)-((d.p>.5)==up).astype(int),
                savings=abs(d.y-d.base)-abs(d.y-d.move))).groupby('t').sum().to_numpy()
            rng=np.random.default_rng(2026)
            starts=rng.integers(0,len(daily),size=(1000,(len(daily)+19)//20))
            idx=((starts[:,:,None]+np.arange(20))%len(daily)).reshape(1000,-1)[:,:len(daily)]
            draws=daily[idx].sum(axis=1)
            ci=np.percentile(100*draws[:,1:]/draws[:,:1],[2.5,97.5],axis=0)
            ablation={name:dict(hit=hit(d[name]),mae=mae(d[name+'Move']),brier=((d[name]-up)**2).mean()) for name in variants}
            tails={}
            for threshold in (0.55,0.60,0.65):
                mask=(d.q>=threshold)|(d.q<=(1-threshold))
                tails[str(threshold)]=dict(n=int(mask.sum()),dates=d.t[mask].nunique(),
                    coverage=100*mask.mean(),hit=100*((d.q[mask]>.5)==up[mask]).mean() if mask.any() else None,
                    higher=int((d.q>=threshold).sum()),downBaseline=100*(~up[mask]).mean() if mask.any() else None)
            called=d.calls!='No clear signal'
            correct=((d.calls=='Bullish')&up)|((d.calls=='Bearish')&(d.y<0))
            return dict(ablation=ablation,tails=tails,called=int(called.sum()),
                callHit=100*correct[called].mean() if called.any() else None,hitGainCI=ci[:,0].tolist(),maeSavingCI=ci[:,1].tolist(),
                underperformOrTie=100*(~beat[valid]).mean(),
                moveHit=100*((d.move>0)==up).mean(),oldMoveHit=100*((d.base>0)==up).mean(),n=len(d),dates=d.t.nunique(),oldHit=hit(d.p),hit=hit(d.q),down=hit(0.),
                oldMAE=mae(d.base),mae=mae(d.move),flat=mae(0),oldBrier=((d.p-up)**2).mean(),
                brier=((d.q-up)**2).mean(),cover=100*(miss<=0).mean(),width=200*d.width.mean(),
                intervalScore=100*(2*d.width+40*miss.clip(lower=0)).mean(),
                beatN=int(d.bench.count()),beatBrier=((d.beat-beat)**2)[d.bench.notna()].mean(),
                beatHit=100*((d.beat>.5)==beat)[d.bench.notna()].mean(),
                upShare=100*(d.q>.5).mean(),actualUp=100*up.mean())
        d=df[df.test]
        basket=d[np.isin(d.j,np.where(np.isin(z['syms'],BASKET))[0])]
        result=dict(all=metrics(d),basket=metrics(basket))
        for year in ('2025','2026'):
            result[year]=metrics(d[np.array([days[i].startswith(year) for i in d.t])])
        print(h,result['all'],flush=True)
        report[h]=result
    (ROOT/'session_accuracy.json').write_text(json.dumps(report,indent=2,allow_nan=False,default=float))
if __name__=='__main__':evaluate(sys.argv[1])
