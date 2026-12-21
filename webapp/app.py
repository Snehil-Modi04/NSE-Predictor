"""Closebook. Localhost-only daily forecasts, price updates and immutable tracking."""
from pathlib import Path
import argparse,json,sqlite3,zipfile,threading,time,os,io,webbrowser,sys
from urllib.parse import urlsplit,parse_qs
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from datetime import date,timedelta,datetime
from contextlib import closing
from urllib.error import HTTPError
import numpy as np
import market,daily_rank
from forecast_core import monitor,business,disclosures
from pipeline import labels
from engine import explain,forecast,path,interval,Universe,observed
from functools import lru_cache

ROOT=Path(__file__).resolve().parent
MODEL=json.loads((ROOT/'model.json').read_text())
with zipfile.ZipFile(ROOT/'daily.zip') as z:
    DATES,NAMES=json.loads(z.read('info'))
INDEX={s:str(i) for i,s in enumerate(NAMES)}
DB=Path(os.environ.get('CLOSEBOOK_DB',ROOT/'local'/'tracker.sqlite3')).absolute()
LOCK=threading.RLock()
UPDATING=threading.Lock()
FEED_LOCK=threading.Lock()
STATE={'message':'Using bundled NSE closes.','checked':None,'working':False}
ONLINE=True
if (ROOT/'calendar.json').exists():
    config=json.loads((ROOT/'calendar.json').read_text())
    for field,store in [('closed',market.HOLIDAYS),('extra',market.SPECIAL)]:
        store.update(date.fromisoformat(v).isoformat() for v in config[field])

def init():
    DB.parent.mkdir(parents=True,exist_ok=True)
    with closing(sqlite3.connect(DB)) as db:
        db.executescript(daily_rank.SCHEMA)
        db.executescript("""
        CREATE TABLE IF NOT EXISTS sessions(day TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS prices(sym TEXT,day TEXT,o INT,h INT,l INT,c INT,PRIMARY KEY(sym,day));
        CREATE TABLE IF NOT EXISTS flows(sym TEXT,day TEXT,volume REAL,delivery REAL,PRIMARY KEY(sym,day));
        CREATE TABLE IF NOT EXISTS saved(sym TEXT,origin TEXT,logged TEXT,body TEXT,PRIMARY KEY(sym,origin));
        CREATE TABLE IF NOT EXISTS removed_stocks(sym TEXT PRIMARY KEY);
        CREATE VIEW IF NOT EXISTS active_saved AS
            SELECT * FROM saved WHERE sym NOT IN (SELECT sym FROM removed_stocks);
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
def refresh_ranks():
    with LOCK,closing(sqlite3.connect(DB,timeout=30)) as db,db:
        try:
            count=daily_rank.update(db,calendar(db))
            if count:series.cache_clear();universe.cache_clear()
            STATE['ranking_error']=None
            return count
        except Exception as exc:
            # Keep the last good board even if model dependencies or inputs are missing.
            db.rollback()
            STATE['ranking_error']=f'{type(exc).__name__}: {exc}'
            print('Ranking update failed:',STATE['ranking_error'],flush=True)
            return 0

def rank_board(params):
    from board import board
    with LOCK,closing(sqlite3.connect(DB,timeout=30)) as db:
        if not db.execute('SELECT 1 FROM boards LIMIT 1').fetchone():
            refresh_ranks()
        return board(params,db,STATE.get('ranking_error'))

def add(day,bars):
    with LOCK,closing(sqlite3.connect(DB,timeout=30)) as db,db:
        db.execute('BEGIN IMMEDIATE')
        last=calendar(db)[-1]
        if day<=last:
            # Upgrade a previous v3 import only if the original quotes agree.
            old=db.execute('SELECT sym,o,h,l,c FROM prices WHERE day=?',(day,)).fetchall()
            if not old or db.execute('SELECT 1 FROM rank_inputs WHERE day=? LIMIT 1',(day,)).fetchone():
                raise ValueError('Use a new completed session only.')
            if any(tuple(bars.get(k,())[:4])!=tuple(row) for k,*row in old):
                raise ValueError('Imported quotes differ from saved history.')
        else:
            if day>closed_through().isoformat():raise ValueError('Use a new completed session only.')
            required=next(due(last),None)
            if required and day>required:raise ValueError('Missing '+required+'. Import it first or check calendar.json.')
            db.execute('insert into sessions values (?)',(day,))
        db.executemany('insert or ignore into prices values (?,?,?,?,?,?)',[(k,day,*v[:4]) for k,v in bars.items()])
        db.executemany('insert or replace into flows values (?,?,?,?)',[(k,day,*v[4:6]) for k,v in bars.items() if len(v)>=6])
        db.executemany('insert into rank_inputs values (?,?,?,?)',[(day,k,*v[6:8]) for k,v in bars.items() if len(v)>=8])
        series.cache_clear()
        universe.cache_clear()

def ingest(day,bars):
    complete=sum(len(v)>=8 and 0<v[4]<float('inf') and 0<v[6]<float('inf') for v in bars.values())
    with closing(sqlite3.connect(DB)) as db:
        last=calendar(db)[-1]
        prev_count=db.execute('SELECT count(*) FROM prices WHERE day=?',(last,)).fetchone()[0]
    if len(bars)<.85*(prev_count or len(NAMES)):
        raise ValueError('Too few EQ symbols compared with the previous session. Verify the full file.')
    if complete<800 or complete<len(bars)*.9:
        raise ValueError('Incomplete volume or turnover. Use the full NSE security bhavcopy.')
    add(day,bars)

def sync_context(day):
    from context_features import cache_reports
    try:
        missing=cache_reports(day)
        STATE['context_error']=('Unavailable supplementary reports for '+day+' · '+', '.join(missing)) if missing else None
    except OSError:
        STATE['context_error']='Could not cache supplementary market reports.'
    with LOCK:
        universe.cache_clear()
        series.cache_clear()

def sync():
    if not ONLINE or not UPDATING.acquire(False):return
    STATE.update(working=True,message='Checking daily prices and rankings…',error=None)
    try:
        with closing(sqlite3.connect(DB)) as db:
            last=calendar(db)[-1]
            repair=[d for d, in db.execute('SELECT day FROM sessions WHERE day NOT IN (SELECT day FROM rank_inputs) ORDER BY day')]
        total=0
        for day in repair+list(due(last)):
            try:
                bars=market.fetch(day)
                # Another server or scheduled worker may have finished during download.
                with closing(sqlite3.connect(DB)) as db:
                    if db.execute('SELECT 1 FROM rank_inputs WHERE day=? LIMIT 1',(day,)).fetchone():continue
                ingest(day,bars)
                if day>DATES[-1]:sync_context(day)
                total+=1
            except Exception as exc:
                STATE['error']=f'Could not verify {day} ({type(exc).__name__}). Check the holiday calendar or import the full NSE CSV. Cached data retained.'
                break
        if not total and last>DATES[-1]:sync_context(last)
        built=refresh_ranks()
        STATE['message']=STATE['error'] or f'{total} daily files processed · {built} new rankings.'
    finally:
        STATE.update(working=False,checked=market.now().strftime('%H:%M IST'))
        UPDATING.release()

def refresh_intelligence():
    from tools.update_intelligence import update
    if not FEED_LOCK.acquire(False):return
    try:results=update()
    finally:FEED_LOCK.release()
    fails=[k for k,value in results.items() if isinstance(value,str)]
    with LOCK:
        STATE['feeds']='Unavailable feeds · '+', '.join(fails) if fails else ''
        STATE['revision']=STATE.get('revision',0)+1
        for fn in (seed_universe,universe,series,business.records):fn.cache_clear()

def capture():
    from forecast_core import holdout
    try:
        STATE['holdout']=holdout.process(sys.modules[__name__])
    except Exception as exc:
        STATE['holdout']=str(exc)
        print('Holdout capture failed',exc)

def collect_news():
    from news_engine import collect
    try:
        collect(NAMES)
    except (OSError,sqlite3.Error) as exc:
        print('News storage unavailable',type(exc).__name__)

def news_worker():
    while True:
        collect_news()
        time.sleep(300)

def watcher():
    while True:
        try:
            sync()
            refresh_intelligence()
            capture()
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
            rows=db.execute("select p.sym,o,h,l,c,volume,delivery,prev from prices p left join flows using(sym,day) left join rank_inputs using(sym,day) where p.day=?",(day,)).fetchall()
            ext.append((day,rows))
    if ext:seed_universe.cache_clear()
    u=Universe(ext) if ext else seed_universe()
    if ext and (ROOT.parent/'panel.py').exists():
        import board
        from panel import digest
        reference=ROOT.parent/'reference/frozen.json'
        if reference.is_file():
            with closing(sqlite3.connect(database)) as db:
                for d,blob in db.execute('SELECT day,frame FROM boards WHERE day>? AND fingerprint=?',
                                         (DATES[-1],digest(reference))):
                    if d not in days:continue
                    ranked=daily_rank.decode(blob)
                    t=u.days.index(d)
                    for sym,value in zip(ranked.symbol,ranked.score.rank(pct=True)-.5):
                        if sym in u.idx:u.a[t,u.idx[sym],6]=value
    # A manually prepared exact-date reference snapshot takes precedence.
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
    index=run['nifty'][max(i-4,0):i+1]
    official=run['official'][max(i-4,0):i+1]
    week=len(index)==5 and np.isfinite(index).all() and np.all(official==official[-1])
    u=seed_universe() if list(days)==DATES else universe(DB,tuple(days))
    detail=monitor.snapshot(u,run,sym,bars[:,3],i,days[i])
    a=np.searchsorted(run['core']['index'],i)
    detail.update(regime=str(run['core']['modes'][a]),adaptive=float(run['core']['adaptive'][a]),large=run['core']['large'])
    t=u.days.index(days[i])
    clock=business.stamp(days[i]+'T15:30:00+05:30')
    detail['business']=business.snapshot(u,sym,t,float(bars[i,3]),detail['market'].get('INDIA10Y'))
    detail['releases']=disclosures.snapshot(sym,clock)
    detail['overnightNews']=[x for x in disclosures.snapshot(sym,u.world['clock'][t]) if business.stamp(x['at'])>clock]
    return {'intelligence':detail,'sym':sym,'name':NAMES[sym],'origin':days[i],'base':float(bars[i,3]),
            'state':int(run['features']['state'][i]),'version':MODEL['version'],'steps':steps,'planned':market.upcoming(days[i]),
            'fold':run['versions'][i],'events':run['calendar'][i],
            'indexDay':float(index[-1]*100) if np.isfinite(index[-1]) else None,
            'indexWeek':float(100*(np.prod(1+index)-1)) if week else None,
            'actions':int(np.count_nonzero(np.diff(run['mult'][max(0,i-252):i+1]))),
            'flags':int(np.count_nonzero(run['flags'][max(0,i-251):i+1]&1)),'sector':run['sector'],
            'rankAvailable':bool(np.isfinite(run['rank'][i])),
            'indexAvailable':bool(run['official'][i]),'proxy':bool(np.isfinite(run['nifty'][i]) and not run['official'][i]),
            'flowAvailable':bool(np.isfinite(run['volume'][i]+run['delivery'][i])),
            'trend':'positive' if run['regime'][i]>0 else 'negative',
            'risk':'higher' if run['risk'][i] else 'lower'}

def compare(rec,days,bars,run=None):
    i=days.index(rec['origin'])
    for s in rec['steps']:
        j=i+s['step']
        s.update(day=days[j] if j<len(days) else rec['planned'][s['step']-1],actual=None,error=None,
                 inside=None,status='Pending' if j>=len(days) else 'No close')
        if j<len(days) and bars[j,3]>0:
            raw=float(bars[j,3])
            value=raw
            if run is not None:
                value=float(observed(run,bars[:,3],i,s['step']))
                if not np.isfinite(value):
                    s.update(status='Excluded',raw=raw)
                    continue
            s.update(raw=raw,adjusted=abs(value-raw)>.00001)
            value=round(value,4)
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
        ix=np.flatnonzero(ok[:-h])
        idx=ix[np.isfinite(observed(run,c,ix,h))][-60:]
        if len(idx)<10:continue
        actual=observed(run,c,idx,h)
        err=abs(actual-p[idx,h-1].round(2))
        widths=np.array([round(interval(run,c,int(i),h)[0],2) for i in idx])
        up=actual>c[idx]
        high,low=run['limits'][idx,h-1,:2].T
        prob=probs[idx,h-1]
        move=run['values'][idx,h-1,:3].sum(1)
        signal=labels(move,prob,dict(high=high,low=low))
        if 'previous' in run:
            old=run['previous'][idx,h-1]
            confirmed=labels(old[:,0],old[:,1],dict(high=high,low=low))
            signal=np.where(signal==confirmed,signal,'No clear signal')
        bull=signal=='Bullish'
        bear=signal=='Bearish'
        calls=int((bull|bear).sum())
        wins=int(((bull&up)|(bear&(actual<c[idx]))).sum())
        prior=run['core']['previous'][idx,h-1] if 'core' in run else prob
        previous=p[idx,h-2] if h>1 else c[idx]
        actual_prev=observed(run,c,idx,h-1) if h>1 else c[idx]
        arrow=np.sign(np.rint(p[idx,h-1]*100)-np.rint(previous*100))
        truth=np.sign(np.rint(actual*100)-np.rint(actual_prev*100))
        def rate(x):return round(100*float(x.mean()),1) if len(x) else None
        strong=(prob>=.60)|(prob<=.40)
        report.append(dict(arrowHit=rate((arrow>0)==(truth>0)),arrowExact=rate(arrow==truth),
            arrowBaseline=rate(truth<=0),rises=int(up.sum()),riseRecall=rate(prob[up]>.5),
            otherRecall=rate(prob[~up]<=.5),priorHit=round(100*float(((prior>.5)==up).mean()),1),
            flatDown=round(100*float((~up).mean()),1),strongN=int(strong.sum()),
            strongHit=round(100*float(((prob[strong]>.5)==up[strong]).mean()),1) if strong.sum()>=10 else None,
            bulls=int(bull.sum()),bears=int(bear.sum()),calls=calls,
            callHit=round(100*wins/calls,1) if calls else None,
            upProb=round(float(prob.mean())*100,1),upActual=round(float(up.mean())*100,1),
            upMoves=round(float((move>0).mean())*100,1),
            hit=round(float(((probs[idx,h-1]>.5)==up).mean())*100,1),
            width=round(float((200*widths/c[idx]).mean()),2),n=len(idx),h=h,mae=round(float(err.mean()),2),
            flat=round(float(abs(actual-c[idx]).mean()),2),cover=round(float((err<=widths).mean())*100,1)))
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
                rankLast=db.execute('SELECT max(day) FROM boards').fetchone()[0],
                due=next(due(days[-1]),None),state=STATE.copy(),count=db.execute('select count(*) from active_saved').fetchone()[0])
        if route=='removed':
            return [row[0] for row in db.execute('select sym from removed_stocks order by sym')]
        if route=='saved':
            saved=[]
            cache={}
            for sym,stamp,raw in db.execute('select sym,logged,body from active_saved order by logged desc'):
                if sym not in cache:cache[sym]=history(db,sym,days)
                saved.append(dict(**compare(json.loads(raw),days,cache[sym],series(DB,tuple(days),sym)),logged=stamp))
            return saved
        sym=params.get('sym','').strip().upper()
        if route in ('untrack','restore'):
            if not db.execute('select 1 from saved where sym=?',(sym,)).fetchone():
                raise ValueError('No saved forecast for this stock.')
            if route=='untrack':
                db.execute('insert or ignore into removed_stocks values (?)',(sym,))
            else:
                db.execute('delete from removed_stocks where sym=?',(sym,))
            return {'tracked':route=='restore'}
        bars=history(db,sym,days)
        run=series(DB,tuple(days),sym)
        if route=='save':
            if params.get('origin')!=days[-1] or not eligible_save(days):
                raise ValueError('Refresh before tracking. A forecast must be saved before the next session opens.')
            rec=snapshot(sym,bars,days,len(days)-1,run)
            db.execute('insert or ignore into saved values (?,?,?,?)',(sym,days[-1],market.now().isoformat(),json.dumps(rec)))
            db.execute('delete from removed_stocks where sym=?',(sym,))
            return {'saved':True}
        if route=='outlook':
            rec=snapshot(sym,bars,days,len(days)-1,run)
            adjusted=bars[:,3]*(run['mult']/run['mult'][-1])
            adjusted[(run['flags']&5)!=0]=0
            rec.update(context=explain(run,len(days)-1),prev=float(adjusted[-2]),series=[[d,float(c) if c else None] for d,c in zip(days[-61:],adjusted[-61:])],
                tracked=bool(db.execute('select 1 from active_saved where sym=? and origin=?',(sym,days[-1])).fetchone()),
                canSave=eligible_save(days),stats=stats(bars,run))
            valid=run['valid']
            rec['origins']=[days[j] for j in range(len(days)-4,19,-1) if valid[j]][:250]
            rec['replay']=compare(snapshot(sym,bars,days,days.index(rec['origins'][0]),run),days,bars,run) if rec['origins'] else None
            return rec
        if route=='ranklink':
            origin=params.get('origin')
            if origin not in days or not db.execute('SELECT 1 FROM boards WHERE day=?',(origin,)).fetchone():
                raise ValueError('Choose an available daily ranking.')
            return snapshot(sym,bars,days,days.index(origin),run)
        if route=='replay':
            day=params.get('origin')
            if day not in days[:-3]:raise ValueError('Select a completed historical forecast.')
            return compare(snapshot(sym,bars,days,days.index(day),run),days,bars,run)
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
        if action not in (['save','untrack','restore','sync','upload'] if post else ['info','outlook','replay','saved','removed','board','ranklink','news']):
            return self.reply({'error':'Unknown route'},status=404)
        try:
            params={k:v[0] for k,v in parse_qs(url.query).items()}
            if action=='news':
                from news_engine import snapshot as news_snapshot
                symbol=params.get('sym')
                if symbol not in NAMES:raise ValueError('Unknown symbol')
                try:return self.reply(news_snapshot(symbol,market.now()))
                except sqlite3.Error:return self.reply({'error':'News archive unavailable'},status=503)
            if action=='board':
                try:
                    result=rank_board(params)
                except (ModuleNotFoundError,ImportError,OSError) as exc:
                    raise ValueError('Open the app from the ranker environment. Check its requirements and project folder. '+str(exc)) from exc
                return self.reply(result)
            if action=='sync':
                sync()
                if ONLINE:refresh_intelligence()
                return self.reply(STATE.copy())
            if action=='upload':
                n=int(self.headers.get('Content-Length','0'))
                if not 0<n<=2500000: raise ValueError('Select one full CSV smaller than 2.5 MB.')
                day,bars=market.parse(self.rfile.read(n))
                with UPDATING:
                    ingest(day,bars)
                    if ONLINE:sync_context(day)
                    refresh_ranks()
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
    p.add_argument('--holdout-report',action='store_true')
    p.add_argument('--offline',action='store_true')
    p.add_argument('--port',type=int,default=8765)
    p.add_argument('--update-only',action='store_true',help='Import pending daily files, score, then exit')
    p.add_argument('--no-browser',action='store_true')
    args=p.parse_args()
    ONLINE=not args.offline
    init()
    if args.holdout_report:
        from forecast_core import holdout
        print(holdout.process(sys.modules[__name__],True))
        return
    refresh_ranks()
    if args.update_only:
        if ONLINE:
            sync()
            refresh_intelligence()
            capture()
            collect_news()
        print(STATE,flush=True)
        if STATE.get('error') or STATE.get('ranking_error'):raise SystemExit(1)
        return
    with ThreadingHTTPServer(('127.0.0.1',args.port),Handler) as server:
        url=f'http://127.0.0.1:{server.server_port}/'
        print('Closebook →',url,'  |  Ctrl+C to stop',flush=True)
        if ONLINE:
            threading.Thread(target=watcher,daemon=True).start()
            threading.Thread(target=news_worker,daemon=True).start()
        if not args.no_browser:threading.Timer(.5,webbrowser.open,args=[url]).start()
        try:server.serve_forever()
        except KeyboardInterrupt:pass
if __name__=='__main__':main()
