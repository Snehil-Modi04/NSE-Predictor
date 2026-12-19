"""NSE final equity files. Update only completed sessions. Calendar dates are provisional."""
from datetime import date,timedelta,datetime,timezone
import csv,io,math
from urllib.request import Request,urlopen
IST=timezone(timedelta(hours=5,minutes=30))
def now():return datetime.now(IST)
URL='https://archives.nseindia.com/products/content/sec_bhavdata_full_'
HOLIDAYS={'2026-11-10','2026-11-24','2026-12-25'}
SPECIAL={'2026-11-08'}
def scheduled(d):
    return d.isoformat() in SPECIAL or (d.weekday()<5 and d.isoformat() not in HOLIDAYS)
def upcoming(last,n=3):
    d=date.fromisoformat(last)
    out=[]
    while len(out)<n:
        d+=timedelta(days=1)
        if scheduled(d):out.append(d.isoformat())
    return out
def parse(content):
    reader=csv.DictReader(io.StringIO(content.decode('utf-8-sig',errors='replace')),skipinitialspace=True)
    if not set(['DATE1','CLOSE_PRICE','SYMBOL','SERIES','OPEN_PRICE','HIGH_PRICE','LOW_PRICE']).issubset(reader.fieldnames or []):
        raise ValueError('Expected the NSE full security bhavcopy CSV.')
    out={};days=set()
    for row in reader:
        if row['SERIES'].strip()!='EQ':continue
        sym=row['SYMBOL'].strip()
        days.add(row['DATE1'].strip().upper())
        prices=tuple(round(float(row[k+'_PRICE'])*100) for k in ['OPEN','HIGH','LOW','CLOSE'])
        o,h,l,c=prices
        if min(prices)<=0:continue
        if sym in out or h<max(o,c) or l>min(o,c):raise ValueError('Duplicate or invalid quote.')
        def optional(key,scale=1):
            try:return float(row[key])/scale
            except (KeyError,ValueError,TypeError):return float('nan')
        volume=optional('TTL_TRD_QNTY')
        delivery=optional('DELIV_PER',100)
        turnover=optional('TURNOVER_LACS',.00001)
        prev=optional('PREV_CLOSE',.01)
        if not math.isfinite(volume) or volume<=0:volume=float('nan')
        if not 0<=delivery<=1:delivery=float('nan')
        if not math.isfinite(turnover) or turnover<=0:turnover=float('nan')
        if not math.isfinite(prev) or prev<=0:prev=float('nan')
        out[sym]=prices+(volume,delivery,turnover,prev)
    if len(days)!=1 or len(out)<800:raise ValueError('Incomplete market file.')
    d,m,y=days.pop().split('-')
    return date(int(y),1+'JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC'.split().index(m),int(d)).isoformat(),out
def fetch(day):
    stamp=date.fromisoformat(day).strftime('%d%m%Y')
    with urlopen(Request(URL+stamp+'.csv',headers={'User-Agent':'Closebook/1.0'}),timeout=10) as r:
        raw=r.read(2500000)
    actual,bars=parse(raw)
    if actual!=day:raise ValueError('NSE file date does not match the requested date.')
    return bars
