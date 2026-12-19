"""Build same-close features, score the frozen ensemble and journal five-session returns."""
from pathlib import Path
from functools import lru_cache
from datetime import date
import io,json,re
import numpy as np
import pandas as pd
import market

ROOT=Path(__file__).resolve().parent
FIRST=253
FUND=re.compile(r'ETF|BEES|IETF|LIQUID|^NIFTY|^GOLDBE|^SILVERBEES')
SCHEMA="""
CREATE TABLE IF NOT EXISTS rank_inputs(day TEXT,sym TEXT,turnover REAL,prev REAL,PRIMARY KEY(day,sym));
CREATE TABLE IF NOT EXISTS boards(day TEXT PRIMARY KEY,created TEXT,kind TEXT,model TEXT,fingerprint TEXT,frame BLOB);
CREATE TABLE IF NOT EXISTS outcomes(day TEXT PRIMARY KEY,entry TEXT,exit TEXT,summary TEXT,returns TEXT);
CREATE TRIGGER IF NOT EXISTS freeze_board BEFORE UPDATE ON boards BEGIN SELECT RAISE(FAIL,'Immutable ranking'); END;
CREATE TRIGGER IF NOT EXISTS freeze_outcome BEFORE UPDATE ON outcomes BEGIN SELECT RAISE(FAIL,'Immutable outcome'); END;
"""

@lru_cache(maxsize=1)
def seed():
    with np.load(ROOT/'rank_seed.npz') as z:
        return z['days'].tolist(),z['syms'].tolist(),z['a'],z['c'],z['flag'],set(z['banned'].tolist())

class History:
    def __init__(self,db,calendar):
        days,syms,a,c,flags,banned=seed()
        if calendar[calendar.index(days[FIRST]):][:len(days)-FIRST]!=days[FIRST:]:
            raise ValueError('Ranking archive does not match the close calendar.')
        extra=calendar[calendar.index(days[-1])+1:]
        # Retain enough past inputs to repair any interrupted update.
        self.days=days+extra
        extra_symbols={row[0] for row in db.execute('select distinct sym from prices')}
        self.syms=syms+sorted(extra_symbols-set(syms))
        self.idx={s:i for i,s in enumerate(self.syms)}
        self.equity=np.array([s not in banned and (i<len(syms) or not FUND.search(s)) for i,s in enumerate(self.syms)])
        if extra:
            n=len(self.syms)-len(syms)
            pad=((0,len(extra)),(0,n))
            a=np.pad(a,(*pad,(0,0)),constant_values=np.nan)
            c=np.pad(c,pad,constant_values=np.nan)
            flags=np.pad(flags,pad)
            for k,d in enumerate(extra,len(days)):
                rows=db.execute("""SELECT sym,o,h,l,c,volume,delivery,turnover,prev FROM prices
                    LEFT JOIN flows USING(day,sym) LEFT JOIN rank_inputs USING(day,sym) WHERE day=?""",(d,))
                for sym,*row in rows:a[k,self.idx[sym]]=row
                c[k]=a[k,:,3]
        from quality import overrides
        self.adjustments=overrides(self.days)
        self.units=None
        if self.adjustments:
            ratios=np.ones_like(c)
            for (day,sym),factor in self.adjustments.items():
                if sym in self.idx:ratios[self.days.index(day),self.idx[sym]]=factor
            self.units=np.cumprod(ratios,axis=0)
            c=c*self.units
        self.a=a
        self.c=c
        self.flags=flags.copy()
        # Do not splice in a split, ticker discontinuity or suspect large price jump.
        prev=a[1:,:,7]
        if self.units is not None:
            prev=prev*self.units[:-1]
            prev[ratios[1:]!=1]=np.nan
        with np.errstate(invalid='ignore',divide='ignore'):
            jumps=abs(c[1:]/c[:-1]-1)
            self.flags[1:] |= (jumps>.35)|(abs(prev-c[:-1])>1.01)
            self.flags[FIRST:] |= jumps[FIRST-1:]>=.25

    def features(self,t):
        if t<252:raise ValueError('Insufficient ranking history.')
        x=self.c[t-252:t+1]
        o,h,l,c,v,d,tr,prev=self.a[t].T
        eligible=(self.equity & np.isfinite(o)&(o>0)&(h>l)&(c>=1000)&
            (x[-61:]>0).all(0)&~self.flags[t-59:t+1].any(0))
        turnover=self.a[t-19:t+1,:,6]
        med=np.median(turnover,axis=0)
        volume=(self.a[t-20:t,:,4]*self.a[t-20:t,:,3]/self.c[t-20:t]).mean(0)
        if self.units is not None:volume*=self.units[t]
        eligible&=(med>=1e7)&(volume>0)&(v>0)
        ix=np.flatnonzero(eligible)
        if len(ix)<20:raise ValueError('Insufficient complete price, volume or turnover history for '+self.days[t])
        r=x[-1]/x[-2]-1
        valid=self.equity&np.isfinite(r)&np.isfinite(c)&~self.flags[t]
        y=x[:,ix]
        delta=np.diff(y[-15:],axis=0)
        strength=np.maximum(delta,0).sum(0)/np.maximum(abs(delta).sum(0),1e-12)
        names=np.asarray(self.syms)[ix]
        df=pd.DataFrame(dict(symbol=names,asset=names,eligible=True,date=date.fromisoformat(self.days[t]),
            open_paise=o[ix],high_paise=h[ix],low_paise=l[ix],close_paise=c[ix],
            delivery_bp=np.rint(d[ix]*10000),med20_kinr=np.rint(med[ix]/1000),
            rvol20_x100=np.rint(v[ix]/volume[ix]*100),rsi14_x100=np.rint(strength*10000),
            vol20_bp=np.rint(np.std(y[-20:]/y[-21:-1]-1,axis=0,ddof=1)*10000),
            ma20_gap_bp=np.rint((y[-1]/y[-20:].mean(0)-1)*10000),
            adv_share_bp=round((np.rint(r[valid]*10000)>0).mean()*10000),eq_median_bp=round(np.median(r[valid])*10000)))
        for n in (1,5,20,60,252):
            df[f'mom{n}_bp']=np.rint((y[-1]/y[-1-n]-1)*10000)
        return df.sort_values('symbol').reset_index(drop=True)

    def realized(self,t,syms):
        # Signal after t, buy t+1 open, sell t+6 open.
        i=[self.idx[s] for s in syms]
        opens=self.a[t+1:t+7,i,0]
        if len(opens)!=6:return None
        if self.units is not None:opens=opens*self.units[t+1:t+7,i]
        ok=(opens>0).all(0)&~self.flags[t+1:t+7,i].any(0)
        return np.where(ok,(opens[-1]/opens[0]-1)*100,np.nan)

def encode(frame):
    return frame.to_parquet(index=False,compression='zstd')

def decode(blob):
    return pd.read_parquet(io.BytesIO(blob))

def score_frames(frames):
    # board sets the project import path, including for CLI starts from webapp/.
    import board
    from evaluate import check_lock,score
    from panel import engineer,INPUT,digest
    folder=board.model_folder()
    with board.LOCK:
        lock=check_lock(folder)
        fingerprint=digest(folder/'frozen.json')
        combined=pd.concat(frames,ignore_index=True)
        bounds=np.cumsum([0]+[len(f) for f in frames])
        x=engineer(combined[INPUT],bounds)
        if not np.isfinite(x).all():raise ValueError('Invalid rank features')
        values=score(folder,lock,x,bounds)
    for df,i,j in zip(frames,bounds,bounds[1:]):
        df['score']=values[i:j]
        df.sort_values('score',ascending=False,kind='stable',inplace=True)
        df['rank']=np.arange(1,len(df)+1)
    return lock['winner'],fingerprint

def settle(db,hist):
    # Only persist outcomes when the sixth exchange open has actually arrived.
    from scipy.stats import spearmanr
    todo=db.execute("""SELECT day FROM boards WHERE day NOT IN (SELECT day FROM outcomes)
                        ORDER BY day""").fetchall()
    for day, in todo:
        t=hist.days.index(day)
        if t+6>=len(hist.days):continue
        df=decode(db.execute('SELECT frame FROM boards WHERE day=?',(day,)).fetchone()[0])
        ret=hist.realized(t,df.symbol)
        good=np.isfinite(ret)
        valid=ret[good]
        ic=None
        if len(valid)>2 and np.ptp(valid)>0 and np.ptp(df.score.to_numpy()[good])>0:
            ic=float(spearmanr(df.score.to_numpy()[good],valid).statistic)
        summary=dict(ic=ic,top=float(ret[:20].mean()) if good[:20].all() else None,
                     universe=float(valid.mean()) if len(valid) else None,
                     observed=int(good.sum()),total=len(ret))
        db.execute('INSERT OR IGNORE INTO outcomes VALUES(?,?,?,?,?)',
            (day,hist.days[t+1],hist.days[t+6],json.dumps(summary,allow_nan=False),
             json.dumps([float(v) if np.isfinite(v) else None for v in ret],allow_nan=False)))

def update(db,days):
    """Idempotent. Caller owns transaction and serializes with market imports."""
    db.execute('BEGIN IMMEDIATE')
    have={r[0] for r in db.execute('SELECT day FROM boards')}
    if days[-1] in have and have==set(days[days.index(seed()[0][FIRST]):]):
        return 0
    hist=History(db,days)
    todo=[t for t in range(FIRST,len(hist.days)) if hist.days[t] not in have]
    missing=[]
    for start in range(0,len(todo),40):
        frames=[]
        for t in todo[start:start+40]:
            try:frames.append(hist.features(t))
            except ValueError as err:missing.append(str(err))
        if not frames:continue
        name,sha=score_frames(frames)
        for frame in frames:
            d=frame.date.iloc[0].isoformat()
            now=market.now()
            # Replayed archives and late catch-up runs must never appear forward-issued.
            kind='Replay'
            if d>seed()[0][-1] and d==days[-1] and (now.date().isoformat(),now.hour,now.minute)<(market.upcoming(d,1)[0],9,15):
                kind='Pre-open'
            db.execute('INSERT INTO boards VALUES(?,?,?,?,?,?)',
                       (d,now.isoformat(),kind,name,sha,encode(frame)))
    settle(db,hist)
    if missing:
        db.commit()
        raise ValueError(missing[-1]+'. Retained other dated rankings.')
    return len(todo)

def read(db,day=None):
    dates=[r[0] for r in db.execute('SELECT day FROM boards ORDER BY day DESC')]
    if not dates:raise ValueError('No daily rankings available yet.')
    day=day or dates[0]
    if day not in dates:raise ValueError('Choose a valid ranking date.')
    created,kind,name,sha,blob=db.execute('SELECT created,kind,model,fingerprint,frame FROM boards WHERE day=?',(day,)).fetchone()
    df=decode(blob)
    previous=db.execute('SELECT frame FROM boards WHERE day<? ORDER BY day DESC LIMIT 1',(day,)).fetchone()
    old=decode(previous[0]).set_index('symbol')['rank'].to_dict() if previous else {}
    settled=db.execute('SELECT entry,exit,summary,returns FROM outcomes WHERE day=?',(day,)).fetchone()
    stats=None
    returns=[None]*len(df)
    if settled:
        entry,exit_day,summary,raw=settled
        stats=dict(json.loads(summary),entry=entry,exit=exit_day)
        returns=json.loads(raw)
    rows=df[['symbol','asset','rank','score']].to_dict('records')
    for r,v in zip(rows,returns):
        r['change']=old[r['symbol']]-r['rank'] if r['symbol'] in old else None
        r['realized']=v
    recent=db.execute('SELECT max(day) FROM outcomes').fetchone()[0]
    return dict(days=dates,day=day,source='daily',model=name,kind=kind,created=created,
                fingerprint=sha,rows=rows,stats=stats,recent=recent)
