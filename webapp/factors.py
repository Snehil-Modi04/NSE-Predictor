"""Causal daily features. A row t uses observations through the close of t."""
from pathlib import Path
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parent
GROUPS={
'Banks':'HDFCBANK ICICIBANK SBIN KOTAKBANK AXISBANK INDUSINDBK BANKBARODA CANBK PNB UNIONBANK BANKINDIA IDFCFIRSTB FEDERALBNK BANDHANBNK RBLBANK YESBANK AUBANK UJJIVANSFB INDIANB MAHABANK KARURVYSYA',
'IT services':'TCS INFY HCLTECH WIPRO TECHM LTIM LTM MPHASIS COFORGE PERSISTENT LTTS KPITTECH OFSS TATAELXSI CYIENT ZENSARTECH',
'Energy':'RELIANCE ONGC BPCL IOC HINDPETRO GAIL OIL PETRONET IGL MGL ATGL GUJGASLTD',
'Power':'NTPC POWERGRID TATAPOWER ADANIPOWER ADANIGREEN JSWENERGY NHPC SJVN TORNTPOWER CESC NTPCGREEN',
'Pharma':'SUNPHARMA CIPLA DRREDDY DIVISLAB LUPIN AUROPHARMA BIOCON ZYDUSLIFE GLENMARK TORNTPHARM ALKEM MANKIND LAURUSLABS ABBOTINDIA',
'Consumer staples':'ITC HINDUNILVR NESTLEIND BRITANNIA TATACONSUM DABUR MARICO GODREJCP COLPAL VBL PATANJALI EMAMILTD',
'Auto':'MARUTI M&M TATAMOTORS TMPV TMCV BAJAJ-AUTO EICHERMOT HEROMOTOCO TVSMOTOR ASHOKLEY ESCORTS FORCEMOT',
'Metals':'TATASTEEL JSWSTEEL HINDALCO VEDL JINDALSTEL SAIL NMDC NATIONALUM HINDZINC HINDCOPPER APLAPOLLO',
'Property':'DLF GODREJPROP OBEROIRLTY PRESTIGE PHOENIXLTD BRIGADE SOBHA LODHA',
'Finance':'BAJFINANCE BAJAJFINSV SHRIRAMFIN CHOLAFIN MUTHOOTFIN RECLTD PFC IREDA IRFC MANAPPURAM LICHSGFIN',
'Insurance':'LICI HDFCLIFE SBILIFE ICICIPRULI ICICIGI GICRE',
'Cement':'ULTRACEMCO AMBUJACEM ACC SHREECEM DALBHARAT RAMCOCEM JKLAKSHMI JKCEMENT',
'Telecom':'BHARTIARTL IDEA TATACOMM INDUSTOWER HFCL',
'Capital goods':'LT ABB SIEMENS BHEL BEL HAL CGPOWER CUMMINSIND BDL BEML',
'Retail':'TRENT TITAN DMART VEDANTFASH ABFRL SHOPERSTOP KALYANKJIL',
'Hospitals':'APOLLOHOSP MAXHEALTH FORTIS MEDANTA NH KIMS',
'Chemicals':'PIDILITIND SRF DEEPAKNTR AARTIIND UPL PIIND TATACHEM NAVINFLUOR',
'Paints':'ASIANPAINT BERGEPAINT KANSAINER INDIGOPNTS',
'Tyres':'MRF APOLLOTYRE CEATLTD JKTYRE BALKRISIND'}
def lag(x,n=1):
    a=np.empty_like(x);a[:n]=np.nan;a[n:]=x[:-n]
    return a

def rolling(x,n,how='mean',minimum=None):
    return getattr(pd.Series(x).rolling(n,min_periods=minimum or n),how)().to_numpy()

def rank(x):
    return pd.DataFrame(x).rank(axis=1,pct=True).to_numpy(dtype='f')-.5

def mean_valid(x):
    return np.nansum(x,axis=1)/np.maximum(1,np.isfinite(x).sum(1))

class Universe:
    def __init__(self,extra=()):
        with np.load(ROOT/'market_panel.npz') as z:
            a=z['a'];self.days=z['days'].tolist();syms=z['syms'].tolist();nf=z['nifty']
        self.idx={s:j for j,s in enumerate(syms)}
        if extra:
            ext=np.full((len(extra),len(syms),7),np.nan,'d')
            for t,(day,rows) in enumerate(extra):
                self.days.append(day)
                for sym,*row in rows:
                    if sym in self.idx:
                        ext[t,self.idx[sym],:4]=np.array(row[:4])/100
                        ext[t,self.idx[sym],4:6]=row[4:6]
            a=np.concatenate((a,ext))
            nf=np.r_[nf,np.full(len(extra),np.nan)]
        from quality import clean
        self.raw_close=a[:,:,3].copy()
        self.mult,self.quality=clean(a,self.days,self.idx,extra)
        self.a=a
        c=a[:,:,3]
        r=c/lag(c)-1
        r[abs(r)>=.25]=np.nan
        self.ret=r
        self.ranks={f'rank{n}':rank(c/lag(c,n)-1) for n in [1,5,20,60,120,252]}
        self.ranks['turnover_rank']=rank(c*a[:,:,4])
        self.ranks['delivery_rank']=rank(a[:,:,5])
        m=mean_valid(r)
        self.market=m
        self.groups={}
        self.sector={}
        for name,words in GROUPS.items():
            members=[self.idx[s] for s in words.split() if s in self.idx]
            if len(members)<3:continue
            subset=r[:,members]
            self.sector[name]=np.where(np.isfinite(subset).sum(1)>=3,mean_valid(subset)-m,0.)
            self.groups.update(dict.fromkeys(members,name))
        from context_features import Context,regimes
        self.ext=Context(self,nf)
        self.official=np.isfinite(nf)
        # Keep the ETF outside the equity universe but available as an index proxy.
        j=self.idx['NIFTYBEES']
        etf=np.where(self.quality[:,j]&1,np.nan,self.raw_close[:,j]*self.mult[:,j])
        proxy=etf/lag(etf)-1
        proxy[abs(proxy)>=.25]=np.nan
        self.nifty=np.where(self.official,nf,proxy)
        self.context={'market1':m,'breadth':mean_valid(np.where(np.isfinite(r),r>0,np.nan)),
                      'dispersion':np.sqrt(mean_valid((r-m[:,None])**2))}
        for n in (5,20,60):
            self.context[f'market{n}']=rolling(m,n,'sum')
            self.context[f'mktvol{n}']=rolling(m,n,'std')
        self.context['trend_regime']=np.sign(self.context['market20'])
        self.context['risk_regime']=(self.context['mktvol5']>self.context['mktvol60']).astype(float)

        self.ext.nifty=self.nifty
        self.ext.common.update(regimes(self.context))

    def features(self,j):
        o,h,l,c,v,d,score=self.a[:,j].astype(float).T
        m=self.market
        sec=self.sector.get(self.groups.get(j),np.zeros_like(m))
        r=self.ret[:,j].astype(float)
        ok=(rolling(r,20,'count',1)==20)&(self.raw_close[:,j]>=10)&(h>l)&(l>0)&(o>0)
        beta=(rolling(r*m,60,minimum=30)-rolling(r,60,minimum=30)*rolling(m,60))/(rolling(m,60,'var')+1e-6)
        beta=np.nan_to_num(beta,nan=1.).clip(0,2.5)
        sb=rolling(r*sec,60,minimum=30)/(rolling(sec**2,60)+1e-5)
        sb=np.nan_to_num(sb,nan=0.).clip(0,2)
        f=dict(self.context)
        f.update({k:x[:,j] for k,x in self.ranks.items()})
        f.update(beta=beta,sector_beta=sb,sector1=sec,body=c/o-1,gap=o/lag(c)-1,
                 location=(c-l)/np.maximum(h-l,.01),range=(h-l)/o,delivery=d,
                 log_turnover=np.log1p(c*v),ranker5=score,stock1=r,
                 residual1=r-beta*m-sb*sec,nifty1=self.nifty,vs_nifty1=r-self.nifty)
        for n in (3,5,10,14,20,60,120,252):
            ret=c/lag(c,n)-1
            avg=rolling(c,n);sd=rolling(c,n,'std')
            hi=rolling(h,n,'max');lo=rolling(l,n,'min')
            gain=rolling(np.maximum(r,0),n)
            g=dict(move=ret,relative=ret-rolling(m,n,'sum'),sector=rolling(sec,n,'sum'),
                vs_nifty=ret-rolling(self.nifty,n,'sum'),rsi=gain/(rolling(abs(r),n)+1e-8),
                vol=rolling(r,n,'std'),ma=c/avg-1,bb_position=(c-avg)/(2*sd+.01),
                bb_width=4*sd/avg,drawdown=c/hi-1,stochastic=(c-lo)/(hi-lo+.01),
                rel_volume=v/(rolling(v,n)+1),delivery_gap=d-rolling(d,n),
                signed_volume=rolling(np.sign(r)*v,n)/(rolling(v,n)+1),
                residual=rolling(f['residual1'],n,'sum'))
            f.update({k+str(n):x for k,x in g.items()})
        def ema(x,n):
            return pd.Series(x).ewm(span=n,adjust=False,min_periods=n).mean().to_numpy()
        macd=ema(c,12)-ema(c,26)
        f.update(macd=macd/c,macd_hist=(macd-ema(macd,9))/c)
        f.update(self.ext.features(j,self.groups.get(j),score))
        if not hasattr(self,'session_scores'):
            from session_model import live
            self.session_scores=live(self)
        f.update(self.session_scores)
        return f,ok
