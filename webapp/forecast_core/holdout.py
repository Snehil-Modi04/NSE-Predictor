"""Prospective close-only evaluation. Never recreate missed forecasts."""
from contextlib import closing
import hashlib
import json
import sqlite3
import numpy as np
from .adaptive import arrows

START = '2026-12-21'
COUNT = 63

def signature(root):
    h = hashlib.sha256()
    for pattern in ('*.py','forecast_core/*.py','folds/*.json','peers/*.json','*.json'):
        for p in sorted(root.glob(pattern)):
            h.update(str(p.relative_to(root)).encode())
            h.update(p.read_bytes())
    return h.hexdigest()

def setup(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS prospective(day TEXT PRIMARY KEY, stamp TEXT, fingerprint TEXT, payload TEXT);
    CREATE TRIGGER IF NOT EXISTS prospective_fixed BEFORE UPDATE ON prospective
      BEGIN SELECT RAISE(FAIL,'Frozen forecast'); END;
    CREATE TRIGGER IF NOT EXISTS prospective_keep BEFORE DELETE ON prospective
      BEGIN SELECT RAISE(FAIL,'Frozen forecast'); END;
    """)

def window(days):
    return [d for d in days if d>=START][:COUNT+3]

def process(app,report=False):
    from engine import BASKET
    with closing(sqlite3.connect(app.DB)) as db:
        setup(db)
        days=tuple(app.calendar(db))
        test=window(days)
        if report and len(test)<COUNT+3:
            return f'Holdout sealed. {len(test)} of {COUNT+3} sessions available.'
        now=app.market.now()
        if not report:
            if not test or days[-1] not in test[:COUNT] or days[-1]!=now.date().isoformat() or now.hour*60+now.minute<930:
                return 'Waiting for a same-day completed close'
            if db.execute('select 1 from prospective where day=?',(days[-1],)).fetchone():
                return 'Close already recorded'
        key=signature(app.ROOT)
        if db.execute('select 1 from prospective where fingerprint<>?',(key,)).fetchone():
            raise ValueError('Forecast code or weights changed. Use the original holdout checkout.')
        u=app.universe(app.DB,days)
        if report:
            return score(db,test,u)
        rows={}
        for sym in BASKET:
            r=app.series(app.DB,days,sym)
            if not r['valid'][-1]:continue
            last=r['values'][-1,:,:3].sum(1)
            rows[sym]=[last.tolist(),r['previous'][-1,:,0].tolist()]
        end=app.market.now()
        if end.date()!=now.date():return 'Missed close'
        with db:
            db.execute('insert or ignore into prospective values (?,?,?,?)',
                       (days[-1],end.isoformat(),key,json.dumps(rows,allow_nan=False)))
        return f'Recorded {len(rows)} benchmark paths'

def score(db,test,u):
    if len(test)<COUNT+3:raise ValueError('Incomplete holdout')
    rows=[]
    captured=0
    for day,body in db.execute('select day,payload from prospective order by day'):
        if day not in test[:COUNT]:continue
        captured+=1
        i=u.days.index(day)
        for sym,paths in json.loads(body).items():
            c=u.a[i:i+4,u.idx[sym],3]
            if len(c)==4 and np.isfinite(c).all() and (c>0).all():
                rows.append([c[1:]/c[0]-1,*paths])
    result=dict(captured=captured,scheduled=COUNT,complete=captured==COUNT,paths=len(rows))
    if rows:
        actual,live,old=np.array(rows).transpose(1,0,2)
        for label,p in [('live',live),('original',old),('unchanged',np.zeros_like(old))]:
            result[label]=dict(direction=float((arrows(p)==arrows(actual)).mean()),
                               mae=float(abs(p-actual).mean()))
    return result
