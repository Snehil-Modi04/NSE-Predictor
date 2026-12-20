"""Separate accounting evidence and valuation scenarios from short-horizon returns."""
import csv,math
from datetime import date,datetime
from functools import lru_cache
import numpy as np
import market
from .experts import ROOT

def stamp(s):
    value=datetime.fromisoformat(s)
    if value.tzinfo is None:raise ValueError('Expected timestamp with timezone')
    return value.astimezone(market.IST)

def number(s):
    if s in (None,''):return None
    x=float(s)
    if not math.isfinite(x):raise ValueError('Nonfinite accounting input')
    return x

@lru_cache(maxsize=4)
def records(name):
    files=[ROOT/name,ROOT/'local'/name]
    if name=='releases.csv':files.append(ROOT/'local'/'announcements.csv')
    data={}
    for path in files:
        if not path.exists():continue
        with path.open(encoding='utf-8-sig') as source:
            for r in csv.DictReader(source):
                if not r['source'].startswith('https://'):raise ValueError('Missing source URL')
                at=stamp(r['available'])
                if r.get('period') and date.fromisoformat(r['period'])>at.date():
                    raise ValueError('Statement available before its period ended')
                if name in ('annual.csv','earnings_history.csv'):
                    keys='sales ebit profit tax_rate da cfo capex equity debt cash interest current_assets current_liabilities short_debt minority shares'.split()
                    if name=='earnings_history.csv':
                        keys='sales ebit profit tax_rate cfo capex equity debt cash'.split()
                    for k in keys+['maintenance','contingent','concentration','market_share','price_growth']:
                        r[k]=number(r.get(k))
                    if any(r[k] is None for k in keys) or min(r['sales'],r.get('shares',1))<=0 or not 0<=r['tax_rate']<=1:
                        raise ValueError('Incomplete annual report')
                    if any(r.get(k,0)<0 for k in ['capex','debt','cash','da','interest','short_debt']):raise ValueError('Positive expense amounts expected')
                data.setdefault(r['symbol'],[]).append((at,r))
    return {k:sorted(v,key=lambda x:x[0]) for k,v in data.items()}

def asof(symbol,clock):
    # Only the latest known revision to each period can enter a snapshot.
    known={}
    for at,r in records('annual.csv').get(symbol,[]):
        if at<=clock:known[r['period']]=r
    if not known:return []
    for at,r in records('earnings_history.csv').get(symbol,[]):
        if at<=clock and r['period']<max(known):known.setdefault(r['period'],r)
    return [known[p] for p in sorted(known)]

def ratio(a,b,scale=1):
    return scale*a/b if a is not None and b is not None and b>0 else None

def growth(a,b):
    return 100*(a/b-1) if b>0 else None

def dcf(cash,growth,discount,terminal,net,shares):
    if not (cash>0 and shares>0 and -1<growth and 0<=terminal<discount):return None
    factors=[((1+growth)/(1+discount))**i for i in range(1,6)]
    ev=cash*(sum(factors)+factors[-1]*(1+terminal)/(discount-terminal))
    return (ev-net)/shares

def reverse(price,cash,discount,terminal,net,shares):
    lo,hi=-.5,.5
    fn=lambda g:dcf(cash,g,discount,terminal,net,shares)
    if cash<=0 or not fn(lo)<=price<=fn(hi):return None
    for _ in range(50):
        mid=(lo+hi)/2
        if fn(mid)<price:lo=mid
        else:hi=mid
    return 100*(lo+hi)/2

def annual(rows,price,financial=False,share_factor=1.):
    r=rows[-1]
    def capital(q):return q['equity']+q['debt']-q['cash']
    def nopat(q):return q['ebit']*(1-q['tax_rate'])
    def fcf(q):return q['cfo']-q['capex']
    def owner(q):
        maintenance=q.get('maintenance')
        return q['cfo']-(q['capex'] if maintenance is None else maintenance)
    def margin(q):return 100*q['ebit']/q['sales']
    def roic(q):return ratio(nopat(q),capital(q),100)
    shares=r['shares']*share_factor
    mcap=shares*price
    debt=r['debt']-r['cash']
    net=debt+r['minority']
    ebitda=r['ebit']+r['da']
    q=dict(roe=ratio(r['profit'],r['equity'],100),margin=margin(r),
           debtEquity=ratio(r['debt'],r['equity']),cash=r['cash'],maturities=r['short_debt'],
           contingent=r.get('contingent'),marketShare=r.get('market_share'),
           concentration=r.get('concentration'),priceGrowth=r.get('price_growth'))
    out=dict(years=len(rows),period=r['period'],available=r['available'],source=r['source'],ratios=q,valuation=None)
    if financial:
        out['note']='The industrial cash-flow model is disabled for financial companies.'
        return out
    q.update(roic=roic(r),roce=ratio(r['ebit'],r['debt']+r['equity'],100),
             netDebt=ratio(debt,ebitda),cover=ratio(r['ebit'],r['interest']),
             current=ratio(r['current_assets'],r['current_liabilities']),
             conversion=ratio(r['cfo'],r['profit'],100),fcfConversion=ratio(fcf(r),r['profit'],100),
             capexIntensity=ratio(r['capex'],r['sales'],100),evEbitda=ratio(mcap+net,ebitda),
             fcf=fcf(r),fcfYield=ratio(fcf(r),mcap,100),owner=owner(r),ownerYield=ratio(owner(r),mcap,100))
    out['proxy']=r.get('maintenance') is None
    contiguous=[r]
    for old in reversed(rows[:-1]):
        if not 330<=(date.fromisoformat(contiguous[0]['period'])-date.fromisoformat(old['period'])).days<=400:break
        contiguous.insert(0,old)
    if len(contiguous)>1:
        prev=contiguous[-2]
        q.update(salesGrowth=growth(r['sales'],prev['sales']),profitGrowth=growth(r['profit'],prev['profit']),
                 fcfGrowth=growth(fcf(r),fcf(prev)),ownerGrowth=growth(owner(r),owner(prev)),
                 incremental=ratio(nopat(r)-nopat(prev),capital(r)-capital(prev),100))
    out['sources']=list(dict.fromkeys(x['source'] for x in reversed(contiguous)))
    if len(contiguous)>=5:
        hist=contiguous[-5:]
        returns=[roic(x) for x in hist]
        profits=[v['profit'] for v in hist]
        declines=[i for i in range(1,5) if profits[i]<profits[i-1]]
        if all(v is not None for v in returns):q['persistent']=sum(v>=12 for v in returns)
        for label,series in [('revenueCagr',[x['sales'] for x in hist]),('earningsCagr',profits),('fcfCagr',[fcf(x) for x in hist])]:
            if min(series[0],series[-1])>0:q[label]=100*((series[-1]/series[0])**.25-1)
        q.update(marginStd=float(np.std([margin(x) for x in hist])),
                 ownerStd=ratio(float(np.std([owner(x) for x in hist])),np.mean([owner(x) for x in hist]),100),
                 declineYears=len(declines))
        if declines:q['recovered']=bool(profits[-1]>=profits[declines[-1]-1])
    if len(contiguous)>=2 and all(fcf(x)>0 for x in contiguous[-2:]):
        cash=float(np.mean([fcf(x) for x in contiguous[-3:]]))
        value=dcf(cash,.06,.115,.04,net,shares)
        if value>0:
            out['valuation']=dict(value=value,margin=100*(1-price/value),
                implied=reverse(price,cash,.115,.04,net,shares),cash=cash,years=min(3,len(contiguous)),
                discount=11.5,growth=6,terminal=4)
    return out

def relative(u,j,t,rate):
    sym=list(u.idx)[j]
    day=u.ext.dates[t]
    def history(s):
        if s not in u.ext.pe:return np.array([])
        dates,vals,_=u.ext.pe[s]
        i=dates.searchsorted(day,side='right')
        if i==0 or (day-dates[i-1]).astype(int)>45:return np.array([])
        return vals[max(0,i-756):i,0]
    h=history(sym)
    if not len(h) or not np.isfinite(h[-1]) or h[-1]<=0:return {}
    pe=float(h[-1])
    out=dict(pe=pe,yieldPct=100/pe)
    if rate is not None:out['bondSpread']=100/pe-rate
    valid=h[np.isfinite(h)&(h>0)]
    if len(valid)>=12:out.update(percentile=float(100*np.mean(valid<=pe)),observations=len(valid))
    peers=[]
    if j in u.groups:
        for s,k in u.idx.items():
            if k!=j and u.groups.get(k)==u.groups[j]:
                v=history(s)
                if len(v) and v[-1]>0:peers.append(v[-1])
    if len(peers)>=3:out.update(sectorMedian=float(np.median(peers)),peerCount=len(peers))
    return out

def snapshot(u,sym,t,price,rate):
    clock=stamp(u.days[t]+'T15:30:00+05:30')
    j=u.idx[sym]
    info=dict(relative=relative(u,j,t,rate),annual=None)
    rows=asof(sym,clock)
    if rows:
        period=date.fromisoformat(rows[-1]['period'])
        if (clock.date()-period).days<=550:
            i=np.searchsorted(u.days,period.isoformat(),side='right')-1
            if i>=0:
                info['annual']=annual(rows,price,u.groups.get(j) in ('Banks','Finance','Insurance'),
                                      float(u.mult[t,j]/u.mult[i,j]))
    return info
