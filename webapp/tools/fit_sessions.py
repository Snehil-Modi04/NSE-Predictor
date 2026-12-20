"""Fit daily effects and independently reconstruct purged calibration and gate inputs."""
from study_sessions import ROOT,inputs,history,Universe,model,np,json,sys
from session_model import apply
from pipeline import estimate,load_v4
from guard import thresholds

def build(file,latest=False):
    z=np.load(file)
    a=z['a']
    days=z['days'].tolist()
    t=a[:,0].astype(int)
    if latest:
        import app
        hist=history(app.universe(app.DB,tuple(d for d in days if d>=app.DATES[0])))
    else:
        hist=history(Universe())
    offset=len(hist)-len(days)
    assert hist.date.to_list()[offset:]==days
    x=np.column_stack(inputs(hist))
    path=ROOT/'session_models.json'
    result=json.loads(path.read_text()) if latest else {}
    dates=json.loads((ROOT/'model.json').read_text())['folds']
    for day in (dates[-1:] if latest else dates):
        cut=days.index(day)
        entries=[]
        for h,m in enumerate(load_v4(day+'.json'),1):
            y=a[:,3*h-1]
            target=hist['up'+str(h)].to_numpy()
            pre=model(x,target,offset+cut-160,h)
            rule=model(x,target,offset+cut,h)
            rule.update(through=days[cut-1],h=h,calendar=True,move_weight=.65)
            ix=np.where((t>=cut-160)&(t+h<cut)&np.isfinite(y))[0]
            f=dict(zip(z['names'],a[ix,11:].T))
            r,p,w=estimate(f,m)
            delta=apply(x[offset+cut-160:offset+cut],pre)[t[ix]-cut+160]
            new=(p+delta).clip(.01,.99)
            move=r.sum(1)+rule['move_weight']*f['vol20'].clip(.006,.08)*m['prob_slope']*(new-p)
            cal=t[ix]+h<cut-100
            gate=t[ix]>=cut-100
            errors=np.sort(abs(y[ix][cal]-move[cal])/w[cal])
            for level in (80,95):
                rule[str(level)]=float(errors[int(np.ceil(level*(1+len(errors))/100))-1])
            prior=(m['peer']['rise_base']+m['peer']['beat_base'])/2
            rule['high'],rule['low']=thresholds(new[gate],y[ix][gate],move[gate],t[ix][gate],prior)
            entries.append(rule)
            print(day,h,rule['high'],flush=True)
        result[day]=entries
    path.with_suffix('.tmp').write_text(json.dumps(result,allow_nan=False))
    path.with_suffix('.tmp').replace(path)

if __name__=='__main__':
    build(sys.argv[1],'--latest' in sys.argv)
