"""Closebook. Localhost-only daily forecasts, price updates and immutable tracking."""
from pathlib import Path
import argparse,json,sqlite3,zipfile,threading,time,os,io,webbrowser,sys
from urllib.parse import urlsplit,parse_qs
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from datetime import date,timedelta,datetime
from contextlib import closing
from urllib.error import HTTPError
import numpy as np
import market
from engine import forecast,path,interval,Universe
from functools import lru_cache

ROOT=Path(__file__).resolve().parent
MODEL=json.loads((ROOT/'model.json').read_text())
with zipfile.ZipFile(ROOT/'daily.zip') as z:
    DATES,NAMES=json.loads(z.read('info'))
INDEX={s:str(i) for i,s in enumerate(NAMES)}
DB=Path(os.environ.get('CLOSEBOOK_DB',ROOT/'local'/'tracker.sqlite3')).absolute()
LOCK=threading.RLock()
UPDATING=threading.Lock()
STATE={'message':'Using bundled NSE closes.','checked':None,'working':False}
ONLINE=True
if (ROOT/'calendar.json').exists():
    config=json.loads((ROOT/'calendar.json').read_text())
    for field,store in [('closed',market.HOLIDAYS),('extra',market.SPECIAL)]:
        store.update(date.fromisoformat(v).isoformat() for v in config[field])

def init():
    DB.parent.mkdir(parents=True,exist_ok=True)
    with closing(sqlite3.connect(DB)) as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS sessions(day TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS prices(sym TEXT,day TEXT,o INT,h INT,l INT,c INT,PRIMARY KEY(sym,day));
        CREATE TABLE IF NOT EXISTS flows(sym TEXT,day TEXT,volume REAL,delivery REAL,PRIMARY KEY(sym,day));
        CREATE TABLE IF NOT EXISTS saved(sym TEXT,origin TEXT,logged TEXT,body TEXT,PRIMARY KEY(sym,origin));
        CREATE TRIGGER IF NOT EXISTS immutable BEFORE UPDATE ON saved BEGIN SELECT RAISE(FAIL,'Forecasts are immutable'); END;
        """)
def calendar(db):
    return DATES+[d[0] for d in db.execute('SELECT day FROM sessions ORDER BY day')]
def history(db,sym,days):
    if sym not in INDEX:raise ValueError('Choose an NSE symbol from search.')
    with zipfile.ZipFile(ROOT/'daily.zip') as z:
        base=np.frombuffer(z.read(INDEX[sym]),dtype='<i4').reshape(-1,4)
    out=np.zeros((len(days),4),dtype=float)
    out[:len(DATES)]=base
    if len(days)>len(DATES):
        ext={d:v for d,*v in db.execute('select day,o,h,l,c from prices where sym=?',(sym,))}
        for i in range(len(DATES),len(days)):out[i]=ext.get(days[i],[0]*4)
    return out/100
def closed_through():
    t=market.now()
    return t.date() if (t.hour,t.minute)>=(15,45) else t.date()-timedelta(days=1)
def due(last):
    d=date.fromisoformat(last)+timedelta(days=1)
    end=closed_through()
    while d<=end:
        if market.scheduled(d): yield d.isoformat()
        d+=timedelta(days=1)
def add(day,bars):
    with LOCK,closing(sqlite3.connect(DB)) as db,db:
        last=calendar(db)[-1]
        if day<=last or day>closed_through().isoformat():raise ValueError('Use a new completed session only.')
        required=next(due(last),None)
        if required and day>required:raise ValueError('Missing '+required+'. Import it first or check calendar.json.')
        db.execute('insert into sessions values (?)',(day,))
        db.executemany('insert into prices values (?,?,?,?,?,?)',[(k,day,*v[:4]) for k,v in bars.items() if k in INDEX or k=='NIFTYBEES'])
        db.executemany('insert into flows values (?,?,?,?)',[(k,day,*v[4:6]) for k,v in bars.items() if k in INDEX and len(v)>=6])
def sync():
    if not ONLINE or not UPDATING.acquire(False):return
    STATE.update(working=True,message='Checking NSE daily files…')
    try:
        with closing(sqlite3.connect(DB)) as db:last=calendar(db)[-1]
        total=0
        for day in list(due(last))[:12]:
            try:
                add(day,market.fetch(day));total+=1
            except Exception as e:
                STATE['message']=f'No verified file for {day}. Check exchange holiday or import the NSE CSV. Showing cached closes. ({type(e).__name__})'
                break
        else:
            STATE['message']=f'{total} new session(s) imported.' if total else 'No newer scheduled close is due.'
    finally:
        STATE.update(working=False,checked=market.now().strftime('%H:%M IST'))
        UPDATING.release()
def watcher():
    while True:
        try:sync()
        except Exception as exc:print('Update error',exc)
        time.sleep(1800)

@lru_cache(maxsize=1)
def seed_universe():
    return Universe()

@lru_cache(maxsize=1)
def universe(database,days):
    ext=[]
    with closing(sqlite3.connect(database)) as db:
        for day in days[len(DATES):]:
            rows=db.execute("select p.sym,o,h,l,c,volume,delivery from prices p left join flows using(sym,day) where p.day=?",(day,)).fetchall()
            ext.append((day,rows))
    if ext:seed_universe.cache_clear()
    u=Universe(ext) if ext else seed_universe()
    # Use only the bundled frozen ranker, and only on an exact live date.
    live=ROOT.parent/'data/live.parquet'
    if live.is_file() and days[-1]>'2026-10-26':
        try:
            import board
            from predict_day import predict_day
            from panel import ROOT as rank_root
            with board.LOCK:
                ranked=predict_day(live,date.fromisoformat(days[-1]),rank_root/'reference')
            for sym,score in zip(ranked.symbol,ranked.score.rank(pct=True)-.5):
                if sym in u.idx:u.a[-1,u.idx[sym],6]=score
        except (ValueError,KeyError,ImportError,OSError) as exc:
            print('No matching ranker snapshot:',exc)
    return u

@lru_cache(maxsize=32)
def series(database,days,sym):
    return path(universe(database,days),sym,list(days),MODEL)

def snapshot(sym,bars,days,i,run=None):
    if run is None:run=series(DB,tuple(days),sym)
    steps=forecast(run,bars[:,3],i)
    return {'sym':sym,'name':NAMES[sym],'origin':days[i],'base':float(bars[i,3]),
            'version':MODEL['version'],'steps':steps,'planned':market.upcoming(days[i]),
            'fold':run['versions'][i],'sector':run['sector'],
            'rankAvailable':bool(np.isfinite(run['rank'][i])),
            'indexAvailable':bool(run['official'][i]),'proxy':bool(np.isfinite(run['nifty'][i]) and not run['official'][i]),
            'flowAvailable':bool(np.isfinite(run['volume'][i]+run['delivery'][i])),
            'trend':'positive' if run['regime'][i]>0 else 'negative',
            'risk':'higher' if run['risk'][i] else 'lower'}

def compare(rec,days,bars):
    i=days.index(rec['origin'])
    for s in rec['steps']:
        j=i+s['step']
        s.update(day=days[j] if j<len(days) else rec['planned'][s['step']-1],actual=None,error=None,
                 inside=None,status='Pending' if j>=len(days) else 'No close')
        if j<len(days) and bars[j,3]>0:
            value=float(bars[j,3])
            error=round(abs(value-s['estimate']),2)
            inside=error<=s['margin']
            s.update(actual=value,error=error,inside=inside,status='In range' if inside else 'Outside')
    return rec
def stats(bars,run):
    c=bars[:,3]
    ok=run['valid']
    p=c[:,None]*(1+run['values'][:,:,:3].sum(2))
    probs=run['values'][:,:,3]
    report=[]
    for h in [1,2,3]:
        idx=np.flatnonzero(ok[:-h]&(c[h:]>0))[-60:]
        if len(idx)<10:continue
        err=abs(c[idx+h]-p[idx,h-1].round(2))
        widths=np.array([round(interval(run,c,int(i),h)[0],2) for i in idx])
        up=c[idx+h]>c[idx]
        report.append(dict(hit=round(float(((probs[idx,h-1]>.5)==up).mean())*100,1),
            width=round(float((200*widths/c[idx]).mean()),2),n=len(idx),h=h,mae=round(float(err.mean()),2),
            flat=round(float(abs(c[idx+h]-c[idx]).mean()),2),cover=round(float((err<=widths).mean())*100,1)))
    return report
def eligible_save(days):
    # Before the next opening. After that point the stale forecast can only be replayed.
    t=market.now()
    next_day=market.upcoming(days[-1],1)[0]
    return (t.date().isoformat(),t.hour,t.minute)<(next_day,9,15) and days[-1]<=closed_through().isoformat()
def query(route,params):
    with LOCK,closing(sqlite3.connect(DB)) as db,db:
        days=calendar(db)
        if route=='info':
            return dict(names=NAMES if params.get('names') else {},last=days[-1],online=ONLINE,
                due=next(due(days[-1]),None),state=STATE.copy(),count=db.execute('select count(*) from saved').fetchone()[0])
        if route=='saved':
            saved=[]
            cache={}
            for sym,stamp,raw in db.execute('select sym,logged,body from saved order by logged desc'):
                if sym not in cache:cache[sym]=history(db,sym,days)
                saved.append(dict(**compare(json.loads(raw),days,cache[sym]),logged=stamp))
            return saved
        sym=params.get('sym','').strip().upper()
        bars=history(db,sym,days)
        run=series(DB,tuple(days),sym)
        if route=='save':
            if params.get('origin')!=days[-1] or not eligible_save(days):
                raise ValueError('Refresh before tracking. A forecast must be saved before the next session opens.')
            rec=snapshot(sym,bars,days,len(days)-1,run)
            db.execute('insert or ignore into saved values (?,?,?,?)',(sym,days[-1],market.now().isoformat(),json.dumps(rec)))
            return {'saved':True}
        if route=='outlook':
            rec=snapshot(sym,bars,days,len(days)-1,run)
            rec.update(prev=float(bars[-2,3]),series=[[d,float(c) if c else None] for d,c in zip(days[-61:],bars[-61:,3])],
                tracked=bool(db.execute('select 1 from saved where sym=? and origin=?',(sym,days[-1])).fetchone()),
                canSave=eligible_save(days),stats=stats(bars,run))
            valid=run['valid']
            rec['origins']=[days[j] for j in range(len(days)-4,19,-1) if valid[j]][:250]
            rec['replay']=compare(snapshot(sym,bars,days,days.index(rec['origins'][0]),run),days,bars) if rec['origins'] else None
            return rec
        if route=='replay':
            day=params.get('origin')
            if day not in days[:-3]:raise ValueError('Select a completed historical forecast.')
            return compare(snapshot(sym,bars,days,days.index(day),run),days,bars)
        raise ValueError('Unknown action.')

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def reply(self,data,mime='application/json',status=200):
        if not isinstance(data,bytes):data=json.dumps(data,allow_nan=False).encode()
        self.send_response(status)
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'")
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    def serve(self,post):
        url=urlsplit(self.path)
        allowed={f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}'}
        if self.headers.get('Host') not in allowed or (post and (self.headers.get('X-Local')!='1' or self.headers.get('Origin','') not in {'','http://'+self.headers['Host']})):
            return self.reply({'error':'Local requests only'},status=403)
        static={'/':('index.html','text/html'),'/app.js':('app.js','application/javascript'),'/style.css':('style.css','text/css')}
        if not post and url.path in static:
            f,m=static[url.path];return self.reply((ROOT/'assets'/f).read_bytes(),m)
        action=url.path.removeprefix('/api/')
        if action not in (['save','sync','upload'] if post else ['info','outlook','replay','saved','board']):
            return self.reply({'error':'Unknown route'},status=404)
        try:
            params={k:v[0] for k,v in parse_qs(url.query).items()}
            if action=='board':
                try:
                    from board import board
                    result=board(params)
                except (ModuleNotFoundError,ImportError,OSError) as exc:
                    raise ValueError('Open the app from the ranker environment. Check its requirements and project folder. '+str(exc)) from exc
                return self.reply(result)
            if action=='sync':sync();return self.reply(STATE.copy())
            if action=='upload':
                n=int(self.headers.get('Content-Length','0'))
                if not 0<n<=2500000: raise ValueError('Select one full CSV smaller than 2.5 MB.')
                day,bars=market.parse(self.rfile.read(n));add(day,bars)
                STATE['message']='Imported '+day
                return self.reply({'day':day})
            return self.reply(query(action,params))
        except (ValueError,TypeError,KeyError,AttributeError,OverflowError) as exc:
            self.reply({'error':str(exc)},status=400)
    def do_GET(self):self.serve(False)
    def do_POST(self):self.serve(True)
def main():
    global ONLINE
    p=argparse.ArgumentParser()
    p.add_argument('--offline',action='store_true')
    p.add_argument('--port',type=int,default=8765)
    p.add_argument('--no-browser',action='store_true')
    args=p.parse_args()
    ONLINE=not args.offline
    init()
    with ThreadingHTTPServer(('127.0.0.1',args.port),Handler) as server:
        url=f'http://127.0.0.1:{server.server_port}/'
        print('Closebook →',url,'  |  Ctrl+C to stop',flush=True)
        if ONLINE:threading.Thread(target=watcher,daemon=True).start()
        if not args.no_browser:threading.Timer(.5,webbrowser.open,args=[url]).start()
        try:server.serve_forever()
        except KeyboardInterrupt:pass
if __name__=='__main__':main()

