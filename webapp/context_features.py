"""Point-in-time external features. Missing releases remain missing."""
from pathlib import Path
import io
import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parent
SECTORS={'Banks':'BANK','IT services':'IT','Energy':'ENERGY','Auto':'AUTO','Pharma':'PHARMA',
         'Metals':'METAL','Consumer staples':'FMCG','Finance':'FINANCIAL SERVICES','Property':'REALTY'}
STATE=['Range','Rising','Falling','Stress']
FAMILIES={
 'Valuation':['earnings_yield','pe_vs_market','n50_pe','n50_pb','n50_div_yield'],
 'Ownership':['promoter','fii','dii','promoter_change','fii_change','dii_change'],
 'Macro':['repo_pct','repo_change60','inr_per_usd','fx20'],
 'Indices':['india_vix','vix5','broad5','bank5','bank_excess','sector_index','sector_gap'],
 'Regime':['trend_strength','vol_percentile','breadth10','stress','state'],
 'Ranking':['ranker5','rank_change5','rank_trend5','rank_stress']}
EXTRA=set(sum(FAMILIES.values(),[]))

def index_row(data,day):
    df=pd.read_csv(io.BytesIO(data),encoding='utf-8-sig')
    if not (pd.to_datetime(df['Index Date'],format='%d-%m-%Y').dt.strftime('%Y-%m-%d')==day).all():
        raise ValueError('Wrong daily index date')
    df.index=df['Index Name'].str.strip().str.upper()
    def field(name,col='Closing Index Value'):
        return pd.to_numeric(df.loc[name,col],errors='coerce') if name in df.index else np.nan
    x=dict(date=day,n50_return=field('NIFTY 50','Change(%)')/100,nifty_50=field('NIFTY 50'),nifty_500=field('NIFTY 500'),
           nifty_bank=field('NIFTY BANK'),india_vix=field('INDIA VIX'),n50_pe=field('NIFTY 50','P/E'),
           n50_pb=field('NIFTY 50','P/B'),n50_div_yield=field('NIFTY 50','Div Yield'))
    if not x['nifty_50']>0:raise ValueError('Invalid NIFTY 50')
    x.update({s:field('NIFTY '+s,'Change(%)')/100 for s in SECTORS.values()})
    return x

def pe_rows(data,day):
    p=pd.read_csv(io.BytesIO(data),encoding='utf-8-sig',dtype=str)
    p.columns=p.columns.str.strip().str.upper()
    pe=pd.to_numeric(p['SYMBOL P/E'],errors='coerce')
    if pe.gt(0).sum()<100:raise ValueError('Incomplete P/E file')
    return pd.DataFrame(dict(date=day,symbol=p.SYMBOL.str.strip(),pe=pe.where((pe>0)&np.isfinite(pe)))).drop_duplicates('symbol',keep='last')

def lag(x,n):
    out=np.full(len(x),np.nan)
    out[n:]=x[:-n]
    return out

def regimes(m):
    # Volatility percentile compares with prior sessions only.
    vol=pd.Series(m['mktvol20'])
    base=vol.rolling(252,min_periods=100).rank(pct=True).to_numpy()
    z=m['market20']/(np.maximum(m['mktvol20'],.001)*np.sqrt(20))
    b=pd.Series(m['breadth']).rolling(10).mean().to_numpy()
    stress=(base>=.85)&((z<-.5)|(b<.42))
    state=np.select([stress,(z>.6)&(b>.5),(z<-.6)&(b<.5)],[3,1,2],default=0)
    return dict(trend_strength=z,vol_percentile=base,breadth10=b,stress=stress.astype(float),state=state)

def holdings(d):
    d=d.copy()
    for col in ['date','quarter_end','filing_day']:
        d[col]=pd.to_datetime(d[col],errors='raise').dt.strftime('%Y-%m-%d')
    if not ((d.filing_day<d.date)&(d.quarter_end<=d.filing_day)).all():
        raise ValueError('Ownership rows require quarter_end <= filing_day < date')
    d=d.sort_values(['symbol','date']).drop_duplicates(['symbol','date'],keep='last')
    last=d.groupby('symbol').shift()
    gap=(pd.to_datetime(d.quarter_end)-pd.to_datetime(last.quarter_end)).dt.days
    adjacent=(last.asset==d.asset)&gap.between(75,105)
    for k in ('promoter','fii','dii'):
        x=d[k+'_bp']
        d[k]=x.where(x.between(0,10000))/100
        prev=last[k+'_bp']
        d[k+'_change']=(d[k]-prev/100).where(adjacent&prev.between(0,10000))
    return d

def asof(days,stamps,values,age,origin=None):
    # Select whole disclosures together, so a newly missing value cannot inherit an old one.
    out=np.full((len(days),values.shape[1]),np.nan)
    if len(stamps):
        idx=np.searchsorted(stamps,days,side='right')-1
        delta=(days-(stamps if origin is None else origin)[idx]).astype(int)
        ok=(idx>=0)&(delta>=0)&(delta<=age)
        out[ok]=values[idx[ok]]
    return out

def groups(df,keys,origin=None):
    return {s:(x.date.to_numpy('datetime64[D]'),x[keys].to_numpy(float),
               x[origin].to_numpy('datetime64[D]') if origin else None)
            for s,x in df.groupby('symbol',sort=False)}

class Context:
    def __init__(self,u,nf):
        days=u.days
        self.dates=np.array(days,dtype='datetime64[D]')
        self.syms=list(u.idx)
        m=pd.read_csv(ROOT/'macro.csv')
        recent=pd.read_csv(ROOT/'indices.csv')
        pe=pd.read_parquet(ROOT/'valuations.parquet')
        own=pd.read_parquet(ROOT/'ownership.parquet')
        folder=ROOT/'local'
        if (folder/'ownership.csv').exists():
            own=pd.concat([own,pd.read_csv(folder/'ownership.csv')],ignore_index=True)
        # Latest live reports are cached individually to keep offline replays reproducible.
        extra=[]; more=[]
        for day in days:
            if day<=recent.date.iloc[-1]:continue
            for prefix,dest,parse in [('indices',extra,index_row),('pe',more,pe_rows)]:
                path=folder/'context'/f'{prefix}-{day}.csv'
                if path.exists():dest.append(parse(path.read_bytes(),day))
        if more:pe=pd.concat([pe,*more],ignore_index=True)
        m=pd.concat([m,recent,pd.DataFrame(extra)],ignore_index=True).set_index('date').reindex(days)
        path=folder/'macro.csv'
        if path.exists():
            newer=pd.read_csv(path).set_index('date')
            for k,obs in [('repo_pct','repo_obs'),('inr_per_usd','fx_obs')]:
                if k not in newer:continue
                use=newer.dropna(subset=[k,obs])
                if not (use[obs]<use.index).all():raise ValueError('Macro observation must predate the release session')
                use=use.loc[use.index.intersection(days)]
                m.loc[use.index,[k,obs]]=use[[k,obs]]
        self.own=groups(holdings(own),FAMILIES['Ownership'],'quarter_end')
        self.pe=groups(pe.sort_values('date'),['pe'])
        r=pd.read_parquet(ROOT/'rank_bridge.parquet')
        i=pd.Index(days).get_indexer(r.date.astype(str))
        j=r.symbol.map(u.idx)
        keep=(i>=0)&j.notna().to_numpy()
        u.a[i[keep],j[keep].astype(int).to_numpy(),6]=r.percentile.to_numpy()[keep]
        self.nifty500=m.nifty_500.to_numpy(float)
        changes=m.nifty_50.pct_change(fill_method=None)
        # Use the published change for a gap in the index level series.
        if 'n50_return' in m:changes=changes.fillna(m.n50_return)
        missing=~np.isfinite(nf)
        nf[missing]=changes.to_numpy()[missing]
        bank=m.nifty_bank.pct_change(fill_method=None)
        m['BANK']=m.BANK.fillna(bank)
        self.sectors={k:m[v].to_numpy(float) for k,v in SECTORS.items()}
        f={k:m[k].to_numpy(float) for k in ['india_vix','n50_pe','n50_pb','n50_div_yield','repo_pct','inr_per_usd']}
        f.update(vix5=m.india_vix.pct_change(5,fill_method=None).to_numpy(),
            broad5=m.nifty_500.pct_change(5,fill_method=None).to_numpy(),
            bank5=m.nifty_bank.pct_change(5,fill_method=None).to_numpy(),
            bank_excess=bank.to_numpy()-nf,repo_change60=m.repo_pct.diff(60).to_numpy(),
            fx20=m.inr_per_usd.pct_change(20,fill_method=None).to_numpy())
        self.common=f
        self.obs=m[['repo_obs','fx_obs']].fillna('').to_dict('list')
    def features(self,j,sector,rank):
        f=self.common.copy()
        s=self.syms[j]
        def get(table,keys,ttl):
            if s not in table:return np.full((len(keys),len(rank)),np.nan)
            dates,values,origin=table[s]
            return asof(self.dates,dates,values,ttl,origin).T
        keys=FAMILIES['Ownership']
        f.update(zip(keys,get(self.own,keys,155)))
        pe=get(self.pe,['pe'],45)[0]
        f['earnings_yield']=100/pe
        f['pe_vs_market']=np.log(pe/f['n50_pe'])
        f['sector_index']=self.sectors.get(sector,np.full(len(rank),np.nan))
        f['sector_gap']=f['sector_index']-self.nifty
        f['rank_change5']=rank-lag(rank,5)
        f['rank_trend5']=pd.Series(rank).rolling(5,min_periods=3).mean().to_numpy()
        f['rank_trend5'][~np.isfinite(rank)]=np.nan
        f['rank_stress']=rank*f['stress']
        return f

def cache_reports(day,folder=None):
    """Market reports are optional. An unavailable file cannot block equity ingestion."""
    from tools.fetch_context import paths,fetch
    folder=folder or ROOT/'local'/'context'
    folder.mkdir(parents=True,exist_ok=True)
    missing=[]
    for key,source,parse in zip(('indices','pe'),paths(day),(index_row,pe_rows)):
        dest=folder/f'{key}-{day}.csv'
        if dest.exists():continue
        try:
            raw=fetch(source)
            parse(raw,day)
            tmp=dest.with_suffix('.tmp')
            tmp.write_bytes(raw)
            tmp.replace(dest)
        except (OSError,ValueError,KeyError,TypeError):
            missing.append(key)
    return missing
