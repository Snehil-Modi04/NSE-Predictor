"""Load a single block and rank features inside the observable same-day universe."""
from dataclasses import dataclass
from pathlib import Path
import hashlib
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from scipy.stats import rankdata

ROOT=Path(__file__).resolve().parent
DATA=ROOT/'data'
OUT=ROOT/'results'
BOUNDS={'train':('2005-01-01','2018-01-01'),'validation':('2018-01-01','2024-01-01'),'test':('2024-01-01','2027-01-01')}
CORE='mom5_bp mom20_bp mom60_bp ma20_gap_bp vol20_bp rsi14_x100 rvol20_x100 med20_kinr'.split()
LEAN='mom1_bp mom5_bp mom20_bp mom60_bp vol20_bp med20_kinr'.split()
EXTRA='mom1_bp mom252_bp delivery_bp intraday range_pct close_position gap mom_ex_week'.split()
FULL=CORE+EXTRA
CONTEXT=['adv_share_bp','eq_median_bp']
SETS={'core':CORE,'lean':LEAN,'full':FULL,'context':FULL+CONTEXT,'price':CORE+['mom1_bp','mom252_bp','mom_ex_week']}
COLS=FULL+CONTEXT
INPUT=CORE+EXTRA[:3]+CONTEXT+['open_paise','high_paise','low_paise','close_paise']
META=['date','sid','asset','eligible','exit_5_date','y5_bp']
OPTIONAL='nifty_50_ret1_bp nifty_500_ret1_bp nifty_bank_ret1_bp india_vix n50_pe n50_pb n50_div_yield repo_pct inr_per_usd promoter_bp fii_bp dii_bp'.split()

def digest(path):
    with open(path,'rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def groups(sid):
    return np.r_[0,np.flatnonzero(sid[1:]!=sid[:-1])+1,len(sid)]

def ranks(values,bounds):
    """Tie-aware centered empirical percentile. Missing predictors receive neutral values."""
    out=np.empty_like(values,dtype='float32')
    for i,j in zip(bounds[:-1],bounds[1:]):
        a=values[i:j]
        r=rankdata(a,axis=0,nan_policy='omit',method='average')
        n=np.maximum(1,np.isfinite(a).sum(axis=0))
        out[i:j]=np.nan_to_num((r-0.5)/n-0.5,nan=0.0)
    return out

def engineer(df,bounds):
    # df includes every stock passing the contemporaneous screen, including missing outcomes.
    o,h,l,c=[df[k+'_paise'].to_numpy(float) for k in ('open','high','low','close')]
    if (o<=0).any() or (l<=0).any(): raise ValueError('non-positive price')
    df=df.copy(deep=False)
    df['intraday']=c/o-1
    df['range_pct']=(h-l)/o
    df['close_position']=(c-l)/np.maximum(h-l,1)
    df['gap']=(1+df.mom1_bp/10000.)*o/c-1
    df['mom_ex_week']=(10000.+df.mom60_bp)/np.maximum(10000.+df.mom5_bp,1)-1
    v=ranks(df[FULL].to_numpy(dtype=float),bounds)
    # Market information is constant across stocks on a date. Do not rank it cross-sectionally.
    ctx=df[CONTEXT].to_numpy(dtype='float32')/np.array([10000,10000],dtype='float32')
    return np.column_stack((v,np.nan_to_num(ctx))).astype('float32',copy=False)

@dataclass
class Panel:
    keys: pd.DataFrame
    x: np.ndarray
    y: np.ndarray
    bounds: np.ndarray
    valid: np.ndarray
    date: np.ndarray
    exit: np.ndarray
    sid: np.ndarray
    w: np.ndarray
    def fit_rows(self,cut):
        return self.valid & (self.date<np.datetime64(cut)) & (self.exit<np.datetime64(cut))
    def block(self,lo,hi):
        a,b=np.searchsorted(self.date,np.array([lo,hi],dtype='datetime64[D]'))
        return slice(a,b)

def load(name,broad=False,report=False):
    lo,hi=BOUNDS[name]
    file=DATA/(name+'.parquet')
    cols=META+INPUT+(OPTIONAL if report else [])
    filters=[('eligible','=',True)] if not broad else [('series','=','EQ'),('fund_hint','=',False)]
    df=pq.read_table(file,columns=cols,filters=filters).to_pandas(date_as_object=False)
    if broad:
        # Include less liquid EQ names with a complete baseline. No target-dependent screen.
        df=df.dropna(subset=CORE).reset_index(drop=True)
    date=df.date.to_numpy(dtype='datetime64[D]')
    ex=df.exit_5_date.to_numpy(dtype='datetime64[D]')
    sid=df.sid.to_numpy(dtype='int32')
    valid=df.y5_bp.notna().to_numpy()
    if len(df)==0 or date.min()<np.datetime64(lo) or date.max()>=np.datetime64(hi):
        raise ValueError('wrong partition')
    if (np.diff(sid)<0).any() or (np.diff(date.astype(int))<0).any() or df.duplicated(['asset','date']).any():
        raise ValueError('unordered or duplicate inputs')
    if (np.isnat(ex[valid])|(ex[valid]>=np.datetime64(hi))|(ex[valid]<=date[valid])).any():
        raise ValueError('invalid outcome date')
    if report:
        cov=pd.DataFrame({'non_null':df[INPUT+OPTIONAL].count(),'observed_fraction':df[INPUT+OPTIONAL].notna().mean()})
        cov.to_csv(OUT/(name+'_coverage.csv'),index_label='column')
    bounds=groups(sid)
    x=engineer(df[INPUT],bounds)
    # Targets are ranked only AFTER the features have been constructed.
    y=ranks(df.y5_bp.to_numpy(float),bounds)
    cnt=np.add.reduceat(valid.astype('int32'),bounds[:-1])
    w=np.repeat(1./np.maximum(cnt,1),np.diff(bounds)).astype('float32')
    return Panel(df[META],x,y,bounds,valid,date,ex,sid,w)

