"""Market-wide event context known at a particular close. No labels enter the model."""
from datetime import date
from pathlib import Path
import csv,json
from functools import lru_cache
ROOT=Path(__file__).resolve().parent
KINDS={'diwali','budget','mpc','election','policy'}

def read_events(files):
    by_key={}
    for file in files:
        with open(file,encoding='utf-8-sig',newline='') as f:
            for r in csv.DictReader(f):
                day=date.fromisoformat(r['date'])
                known=date.fromisoformat(r['known_from'])
                if day.isoformat()!=r['date'] or known.isoformat()!=r['known_from']:
                    raise ValueError('Event dates must use YYYY-MM-DD')
                kind=r['type']
                if kind not in KINDS or not r['label'].strip() or not r['source'].startswith('https://'):
                    raise ValueError('Invalid event type, title or source in '+str(file))
                if kind=='policy' and known<=day:
                    raise ValueError('Unscheduled decisions need a later availability date')
                key=(day,kind)
                if key in by_key:
                    if by_key[key]!=r:raise ValueError('Conflicting event for '+str(key))
                    continue
                by_key[key]=r
    return list(sorted(by_key.values(),key=lambda r:r['date']))

@lru_cache(maxsize=1)
def calendar():
    local=ROOT/'local'/'events.csv'
    return read_events([ROOT/'events.csv']+([local] if local.exists() else []))

def context(day,rows=None,params=None):
    rows=calendar() if rows is None else rows
    if params is None:params=weights()
    at=date.fromisoformat(day)
    active=[]; upcoming=None
    for row in rows:
        if row['known_from']>day:continue
        offset=(date.fromisoformat(row['date'])-at).days
        if offset>5:
            if upcoming is None or row['date']<upcoming['date']:upcoming=row
        elif offset>=-3:
            active.append(dict(row,offset=offset))
    festival=any(r['type']=='diwali' and r['offset']>0 for r in active)
    policy=any(r['type']!='diwali' for r in active)
    eligible=day>=params['deploy']
    return dict(active=active,upcoming=upcoming,
        shift=params['festival'] if festival and eligible else 0.,
        risk=params['policy'] if policy and eligible else 0.,
        end=max((r['date'] for r in rows if r['known_from']<=day),default=None))

@lru_cache(maxsize=1)
def weights():
    return json.loads((ROOT/'event_parameters.json').read_text())

@lru_cache(maxsize=4096)
def snapshot(day):
    return context(day)

def adjust(prob,shift,vol,slope):
    """Translate a small market-wide probability change into the existing price units."""
    revised=(prob+shift).clip(.01,.99)
    return revised,.65*vol*slope*(revised-prob)
