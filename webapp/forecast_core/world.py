"""Two information clocks. Overnight observations are unavailable to the closing model."""
from datetime import datetime,timedelta
from pathlib import Path
import json
import numpy as np
import pandas as pd
import market
from .experts import ROOT
# Conservative calendar delays for historical observations. Dates are IST.
DELAYS={'SP500':(1,5),'NASDAQCOM':(1,5),'NIKKEI225':(0,14),
        'DGS10':(2,8),'DCOILBRENTEU':(10,8),'DTWEXBGS':(10,8),'USDINR':(10,8)}
FIELDS=[*DELAYS,'GIFT','DXY','FII','DII','FUTURES_OI','OPTIONS_IV','INDIA10Y']
def changes(df):
    rows=[]
    for key,(lag,hour) in DELAYS.items():
        s=df[key].dropna().sort_index()
        v=s.diff()*100 if key=='DGS10' else s.pct_change(fill_method=None)*100
        for d,change in v.dropna().items():
            available=pd.Timestamp(d)+pd.Timedelta(days=lag,hours=hour)
            rows.append((available.strftime('%Y-%m-%dT%H:%M:00+05:30'),key,round(float(change),4)))
    return pd.DataFrame(rows,columns=['available','field','value']).sort_values('available')

def read():
    src=[ROOT/'world.csv',ROOT/'local'/'world.csv',ROOT/'local'/'international.csv']
    x=pd.concat([pd.read_csv(p) for p in src if p.exists()],ignore_index=True)
    if not x.field.isin(FIELDS).all() or not np.isfinite(x.value).all():raise ValueError('Invalid global observation')
    if not x.available.str.contains(r'(?:[+-]\d\d:\d\d|Z)$').all():raise ValueError('Global observations need timezone offsets')
    x['available']=pd.to_datetime(x.available,utc=True,format='mixed').dt.tz_convert(market.IST)
    return x.sort_values('available',kind='stable').drop_duplicates(['field','available'],keep='last')

def align(frame,clock,previous=None):
    out=np.full((len(clock),len(FIELDS)),np.nan)
    for col,key in enumerate(FIELDS):
        s=frame[frame.field==key]
        if not len(s):continue
        dates=pd.DatetimeIndex(s.available)
        idx=dates.searchsorted(clock,side='right')-1
        fresh=(idx>=0)&((clock-dates[idx])<pd.Timedelta(hours=96))
        if previous is not None:fresh&=dates[idx]>previous
        out[fresh,col]=s.value.to_numpy()[idx[fresh]]
    return out

def clocks(days,asof=None):
    after=pd.DatetimeIndex(days,tz=market.IST)+pd.Timedelta(hours=15,minutes=30)
    before=pd.DatetimeIndex([*days[1:],market.upcoming(days[-1],1)[0]],tz=market.IST)+pd.Timedelta(hours=9)
    if asof is not None:
        before=before.where(before<=asof,asof)
    return after,before

def design(u,asof=None):
    after,before=clocks(u.days,asof)
    data=read()
    close=align(data,after)
    overnight=align(data,before,after)
    f=u.ext.common
    local=np.column_stack([u.market,u.context['breadth'],u.context['market5'],f['india_vix'],f['vix5'],f['fx20'],u.nifty])
    return local,close,overnight,before

def regress(x,y,idx):
    ok=np.isfinite(x[idx]).sum(0)>=100
    if not ok.any():return None
    a=x[idx][:,ok]
    mu=np.nanmean(a,axis=0)
    sd=np.maximum(np.nanstd(a,axis=0),1e-6)
    z=np.nan_to_num((a-mu)/sd).clip(-4,4)
    coef=np.linalg.solve(z.T@z+400*np.eye(z.shape[1]),z.T@(y[idx]-y[idx].mean(0)))
    return dict(use=ok.tolist(),avg=mu.tolist(),scale=sd.tolist(),coef=coef.tolist(),mean=y[idx].mean(0).tolist())

def infer(x,m):
    z=np.nan_to_num((x[:,m['use']]-m['avg'])/m['scale']).clip(-4,4)
    return z@np.asarray(m['coef'])+m['mean']

def outcomes(u):
    c=u.a[:,:,3]
    res=[]
    for h in range(1,4):
        valid=np.lib.stride_tricks.sliding_window_view(np.isfinite(c),h+1,axis=0).all(-1)
        res.append(np.r_[np.nanmean(np.where(valid,c[h:]>c[:-h],np.nan),axis=1),np.full(h,np.nan)])
    gap=u.a[1:,:,0]/c[:-1]-1
    res.append(np.r_[np.nanmean(np.where(abs(gap)<.2,gap,np.nan),axis=1),np.nan])
    return np.column_stack(res)

def train(x,y,cut):
    local,close,overnight,_=x
    settled=(np.arange(len(y))+3<cut)&np.isfinite(y).all(1)
    fit=settled&(np.arange(len(y))<cut-185)
    val=settled&(np.arange(len(y))>=cut-182)
    xs=[local,np.c_[local,close],np.c_[local,close,overnight]]
    pred=[infer(a[val],regress(a,y,fit)) for a in xs]
    loss=np.array([np.mean((p-y[val])**2,axis=0) for p in pred])
    # Each clock has its own comparison. Fit again through the permitted date.
    return dict(rules=[regress(a,y,settled) for a in xs],closeGate=(loss[1]<loss[0]).tolist(),
                openGate=(loss[2]<loss[1]).tolist(),validationMSE=loss.tolist())

def predictions(u,models,asof=None):
    local,close,overnight,before=design(u,asof)
    out=np.zeros((len(local),4))
    pre=np.zeros_like(out)
    available=np.zeros(len(out),bool)
    for day,m in sorted(models.items()):
        if m['through']>=day:raise ValueError('Invalid international model cutoff')
        ix=np.array(u.days)>=day
        r0,r1,r2=m['rules']
        a=infer(local[ix],r0)
        b=infer(np.c_[local[ix],close[ix]],r1)
        c=infer(np.c_[local[ix],close[ix],overnight[ix]],r2)
        active=np.isfinite(overnight[ix][:,r2['use'][-len(FIELDS):]]).any(1)
        fresh=np.isfinite(close[ix][:,r1['use'][-len(FIELDS):]]).any(1)
        out[ix]=np.where(fresh[:,None]&m['closeGate'],b,a)
        out[ix,:3]-=a[:,:3]
        pre[ix]=np.where(active[:,None]&m['openGate'],c-b,0)
        available[ix]=active&any(m['openGate'])
    return dict(close=out,pre=pre,active=available,observed=close,overnight=overnight,clock=before)

def data(u):
    now=market.now()
    marker=now.strftime('%Y-%m-%dT%H')
    if getattr(u,'world_stamp',None)!=marker:
        models=json.loads((ROOT/'world_models.json').read_text())
        u.world=predictions(u,models,now)
        u.world_stamp=marker
    return u.world

def adjustment(world,t,beta):
    # The close model already uses domestic breadth. Only add the incremental world effect.
    return (.35*world['close'][t,:3]*beta[:,None].clip(.25,1.6)).clip(-.035,.035)

def fit(u,dates,latest=False):
    file=ROOT/'world_models.json'
    models=json.loads(file.read_text()) if latest else {}
    x=design(u)
    y=outcomes(u)
    for d in (dates[-1:] if latest else dates):
        cut=u.days.index(d)
        models[d]=dict(train(x,y,cut),through=u.days[cut-1])
    file.with_suffix('.tmp').write_text(json.dumps(models,allow_nan=False))
    file.with_suffix('.tmp').replace(file)
