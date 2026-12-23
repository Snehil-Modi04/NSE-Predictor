"""Optional public feed refresh. Append first-seen observations without revising history."""
from pathlib import Path
import sys,csv,io,json,re,html
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request,urlopen
from concurrent.futures import ThreadPoolExecutor
from xml.etree import ElementTree
import zipfile
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from forecast_core import world
from factors import ROOT
import market

RSS='https://nsearchives.nseindia.com/content/RSS/Online_announcements.xml'

def download(url):
    with urlopen(Request(url,headers={'User-Agent':'Closebook market research/1.0'}),timeout=30) as stream:
        b=stream.read(3_000_001)
        if len(b)>3_000_000:raise ValueError('Feed exceeded size limit')
        return b

def fetch_fred(get, url):
    """Retry temporary read failures without changing first-receipt timestamps."""
    delays=(1, 2, 4)
    for attempt in range(len(delays)+1):
        try:
            return get(url)
        except HTTPError as exc:
            if exc.code not in (408, 500, 502, 503, 504) or attempt==len(delays):
                raise
            exc.close()
        except URLError as exc:
            if not isinstance(exc.reason, (TimeoutError, ConnectionError)) or attempt==len(delays):
                raise
        except (TimeoutError, ConnectionError):
            if attempt==len(delays):
                raise
        time.sleep(delays[attempt])

def notices(raw,names,clock):
    if b'<!DOCTYPE' in raw.upper():raise ValueError('Unsupported RSS document')
    def clean(text):
        return re.sub(r'\s+',' ',re.sub(r'<[^>]*>',' ',html.unescape(text))).strip()
    short=lambda s:re.sub(r'[^A-Z0-9]','',s.upper().replace('LIMITED','').replace('LTD',''))
    lookup={short(v):s for s,v in names.items()}
    for node in ElementTree.fromstring(raw).iter('item'):
        title=clean(node.findtext('title') or '')
        body=clean(node.findtext('description') or '')
        target=title.split(' - ')[0].strip()
        sym=target if target in names else lookup.get(short(target))
        if not sym:continue
        link=node.findtext('link') or RSS
        if not link.startswith('https://'):link=RSS
        yield dict(symbol=sym,headline=(title+' '+body).strip()[:600],source=link,available=clock.isoformat())

def append(path,rows,keys):
    if not rows:return 0
    path.parent.mkdir(exist_ok=True)
    old=[]
    if path.exists():
        with path.open() as f:old=list(csv.DictReader(f))
    known={tuple(r[k] for k in keys) for r in old}
    new=[]
    for row in rows:
        tag=tuple(str(row[k]) for k in keys)
        if tag not in known:new.append(row);known.add(tag)
    if new:
        temp=path.with_suffix('.tmp')
        with temp.open('w',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=list(new[0]))
            writer.writeheader()
            writer.writerows(old+new)
        temp.replace(path)
    return len(new)

def update(get=download):
    root=ROOT/'local'
    report={}
    with zipfile.ZipFile(ROOT/'daily.zip') as f:
        names=json.loads(f.read('info'))[1]
    try:
        raw=get(RSS)
        rows=list(notices(raw,names,market.now()))
        if not rows:raise ValueError('No matched NSE disclosures')
        report['news']=append(root/'announcements.csv',rows,('symbol','headline','source'))
    except Exception as exc:report['news']=str(exc)[:100]
    begin=(market.now()-pd.Timedelta(days=35)).date().isoformat()
    latest=pd.read_csv(ROOT/'world.csv')
    def getseries(k):
        try:
            series_id='DEXINUS' if k=='USDINR' else k
            data=fetch_fred(get, 'https://fred.stlouisfed.org/graph/fredgraph.csv?id='+series_id+'&cosd='+begin)
            series=pd.read_csv(io.BytesIO(data),index_col=0,parse_dates=True,na_values=['.'])
            observed=market.now()
            s=series[series_id].dropna().sort_index()
            if len(s)<2:raise ValueError('Short international series')
            # Record only the most recent completed observation, at first receipt.
            if (observed.date()-s.index[-1].date()).days>15:raise ValueError('Stale observation')
            val=(s.iloc[-1]-s.iloc[-2])*100 if k=='DGS10' else (s.iloc[-1]/s.iloc[-2]-1)*100
            if not -1000<val<1000:raise ValueError('Invalid daily change')
            row=dict(available=observed.isoformat(),field=k,value=round(float(val),4),
                     observation=s.index[-1].date().isoformat())
            last=latest[latest.field==k].available.max()
            if row['observation']<=(pd.Timestamp(last)-pd.Timedelta(days=world.DELAYS[k][0])).date().isoformat():
                return 0
            return row
        except Exception as exc:return str(exc)[:100]
    with ThreadPoolExecutor(max_workers=3) as pool:
        for k,row in zip(world.DELAYS,pool.map(getseries,world.DELAYS)):
            if isinstance(row,dict):
                report[k]=append(root/'international.csv',[row],('field','observation'))
            else:report[k]=row
    return report

if __name__=='__main__':print(json.dumps(update(),indent=2))
