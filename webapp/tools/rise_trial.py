"""Test a direction challenger without touching prices or the prospective ledger."""
import json,sys
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier

def metrics(y,call):
    def rate(mask):return round(100*float(mask.mean()),3) if mask.size else None
    return dict(n=len(y),actual_up=rate(y),called_up=rate(call),rise=rate(call[y]),
                other=rate(~call[~y]),precision=rate(y[call]),accuracy=rate(y==call))

def select(y,base,scores,floor):
    # Keep the same or smaller false-positive count on validation data.
    budget=min(int((~y & base).sum()),int((1-floor)*(~y).sum()))
    best=(-1,None,None)
    for name,v in scores.items():
        cut=np.sort(v[~y])[::-1][min(budget,(~y).sum()-1)]
        wins=int(((v>cut)&y).sum())
        if wins>best[0]:best=(wins,name,float(cut))
    return best[1:]

def interval(t,y,old,new):
    # Paired ten-session moving blocks preserve common shocks and overlapping targets.
    _,ids=np.unique(t,return_inverse=True)
    d=(new.astype(int)-old)
    a=np.stack([np.bincount(ids,weights=x) for x in (d*y,y,-d*(~y),~y)],axis=1)
    rng=np.random.default_rng(434)
    starts=rng.integers(0,len(a),(2000,(len(a)+9)//10,1))
    draws=(starts+np.arange(10)).reshape(2000,-1)[:,:len(a)]%len(a)
    b=a[draws].sum(1)
    return np.round(np.percentile(100*b[:,::2]/b[:,1::2],[2.5,97.5],axis=0).T,3).tolist()

def reorder(t,base,score):
    """Retain the number of upward calls on each date. No realised returns used."""
    out=np.zeros(len(t),bool)
    for day in np.unique(t):
        ids=np.flatnonzero(t==day)
        n=base[ids].sum()
        out[ids[np.argsort(-score[ids],kind='stable')[:n]]]=True
    return out

def trial(path):
    z=np.load(path)
    days=z['days']
    results=[]
    for h in range(3):
        a=z['rows']
        settled=np.isfinite(a[:,3+h])
        t=a[:,0].astype(int)
        y=np.rint(a[:,3+h]*100)>np.rint(a[:,2]*100)
        base=np.rint(a[:,2]*(1+a[:,6+h])*100)>np.rint(a[:,2]*100)
        train=settled&(days[t+3]<'2026-01-01')
        val=settled&(days[t]>='2026-01-01')&(days[t+3]<'2026-07-01')
        test=settled&(days[t]>='2026-07-01')
        x=np.column_stack([a[:,9:12],a[:,12:],a[:,1]<10])
        mu=np.nanmean(x[train],0)
        sd=np.nanstd(x[train],0)
        x=np.nan_to_num((x-mu)/np.maximum(sd,1e-6)).clip(-4,4)
        scores={'threshold':a[:,9+h]}
        for name,model in [('balanced',LogisticRegression(C=.05,class_weight='balanced')),
                           ('trees',HistGradientBoostingClassifier(max_iter=45,max_leaf_nodes=7,
                            min_samples_leaf=200,l2_regularization=10,early_stopping=False,random_state=434))]:
            model.fit(x[train],y[train])
            scores[name]=model.predict_proba(x)[:,1]
        floor=(.7031,.7401,.7550)[h]
        name,cut=select(y[val],base[val],{k:v[val] for k,v in scores.items()},floor)
        call=scores[name]>cut
        report=dict(stocks=len(np.unique(a[test,1])),first=str(days[t[test].min()]),last=str(days[t[test].max()]),session=h+1,method=name,threshold=cut,dates=len(set(t[test])),
            baseline=metrics(y[test],base[test]),candidate=metrics(y[test],call[test]),
            gain95=interval(t[test],y[test],base[test],call[test]))
        report['validation']=metrics(y[val],call[val])
        report['validation_base']=metrics(y[val],base[val])
        report['at55_validation']=float(np.quantile(scores[name][val&y],.45))
        report['target_test']=metrics(y[test],scores[name][test]>report['at55_validation'])
        report['minimum_other']=max(floor*100,report['baseline']['other'])
        report['qualified']=(report['candidate']['rise']>=55 and
            report['candidate']['other']>=report['minimum_other'] and
            min(pair[0] for pair in report['gain95'])>=0)
        # Evaluate the cutoff used by the app on each turnover group.
        report['turnover']={}
        for group,mask in [('low',a[:,18]<-.2),('mid',abs(a[:,18])<=.2),('high',a[:,18]>.2)]:
            ix=test&mask
            if ix.any():report['turnover'][group]=metrics(y[ix],base[ix])
        for label,mask in [('missed',test&~base&y),('correct_other',test&~base&~y)]:
            report[label]=dict(n=int(mask.sum()),**{str(k):round(float(np.nanmean(a[mask,12+i])),5)
                                      for i,k in enumerate(z['fields'])})
        # Explanatory only. The realised broad move is never available to the classifier.
        ret=a[:,3+h]/a[:,2]-1
        counts=np.bincount(t,weights=settled)
        adv=np.bincount(t,weights=y)[t]/counts[t].clip(min=1)
        report['missed_on_broad_rallies']=int(np.sum(test&~base&y&(adv>=.65)))
        report['broad_rally_sessions']=int(len(set(t[test&(adv>=.65)])))
        report['signed_error_pp']=round(100*float((a[test,6+h]-ret[test]).mean()),4)
        # Exploratory alternative after inspecting the first trial. Fit a residual
        # direction score using older data only and preserve each day's call count.
        alt={}
        for label in ('balanced','trees'):
            for w in (.25,.5,.75,1.):
                score=w*scores[label]+(1-w)*scores['threshold']
                flag=reorder(t,base,score)
                alt[label+str(w)]=flag
        best=max(alt,key=lambda k:np.sum(alt[k][val]&y[val]))
        flag=alt[best]
        report['reorder']=dict(model=best,validation=metrics(y[val],flag[val]),
            test=metrics(y[test],flag[test]),gain95=interval(t[test],y[test],base[test],flag[test]))
        rolling=np.zeros_like(base)
        for day in np.unique(t[test]):
            past=settled&(t>=day-65)&(t+3<day)&y
            rolling[t==day]=scores[name][t==day]>np.quantile(scores[name][past],.45)
        report['rolling55']=metrics(y[test],rolling[test])
        results.append(report)
    return results

if __name__=='__main__':print(json.dumps(trial(sys.argv[1]),indent=2,allow_nan=False))
