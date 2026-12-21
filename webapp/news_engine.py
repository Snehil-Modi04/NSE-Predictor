"""Append-only event research. No writes to forecast inputs or the tracking ledger."""
import hashlib
import html
import json
import os
import re
import sqlite3
from contextlib import closing
from datetime import datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlencode
from xml.etree import ElementTree

import market
from forecast_core.disclosures import sentiment, tag
from tools.update_intelligence import download, RSS

DB = Path(__file__).resolve().parent/'local'/'events.sqlite3'
FEEDS = {'NSE': RSS, 'PIB':'https://pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=1',
         'RBI':'https://rbi.org.in/pressreleases_rss.xml'}
QUERIES = ['"order win" OR "contract awarded" OR "receives order"',
           '"Tejas Mk1A" OR "defence procurement" OR "regulatory approval"',
           '"earnings surprise" OR "cuts guidance" OR "raises guidance"',
           '"plant shutdown" OR "credit downgrade" OR "export restriction"']
POLICY = re.compile(r'\b(repo rate|monetary policy|import duty|export restrictions?|tariff|bank rate|cash reserve ratio)\b',re.I)
MILESTONE = re.compile(r'\b(clearance|cleared|approv\w*|induction|licen[cs]e|procurement)\b',re.I)

def connect():
    DB.parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(DB,timeout=8)
    db.row_factory=sqlite3.Row
    db.executescript("""
    CREATE TABLE IF NOT EXISTS story(
      id TEXT PRIMARY KEY, symbol TEXT, feed TEXT, headline TEXT, url TEXT,
      published INTEGER, received INTEGER, available INTEGER, category TEXT,
      tone INTEGER, priority INTEGER, cluster TEXT);
    CREATE INDEX IF NOT EXISTS story_time ON story(symbol,available);
    CREATE TABLE IF NOT EXISTS poll(feed TEXT PRIMARY KEY, attempted INTEGER, status TEXT);
    """)
    return db

def clean(text):
    return ' '.join(re.sub('<[^>]*>',' ',html.unescape(text or '')).split())

def timestamp(value):
    if not value:return None
    try:d=datetime.fromisoformat(value.replace('Z','+00:00'))
    except ValueError:
        try:d=parsedate_to_datetime(value)
        except (ValueError,TypeError,OverflowError):return None
    return int(d.timestamp()) if d.tzinfo else None

def words(s):
    return ' '.join(re.findall('[a-z0-9]+',s.lower()))

def aliases(names):
    table={}
    for symbol,name in names.items():
        key=re.sub(r' (limited|ltd)$','',words(name))
        if len(key)>=6:table.setdefault(key,set()).add(symbol)
    for key,sym in [('tejas mk1a','HAL'),('hal india','HAL'),('infosys','INFY'),
                    ('tata consultancy services','TCS'),('hdfc bank','HDFCBANK')]:
        if sym in names:table.setdefault(key,set()).add(sym)
    return {k:next(iter(v)) for k,v in table.items() if len(v)==1}

def parse(raw,feed):
    if feed=='GNews':
        for a in json.loads(raw)['articles']:
            yield a['title'],a['url'],a.get('publishedAt'),''
        return
    if b'<!DOCTYPE' in raw.upper():raise ValueError('Invalid feed')
    root=ElementTree.fromstring(raw)
    if root.tag!='rss':raise ValueError('Expected RSS')
    for node in root.iter('item'):
        title=clean(node.findtext('title'))
        body=clean(node.findtext('description')) if feed=='NSE' else ''
        yield clean(title+' '+body),node.findtext('link') or FEEDS[feed],node.findtext('pubDate'),title.split(' - ')[0].strip()

def insert(db,names,feed,items,received):
    lookup=aliases(names)
    added=0
    for headline,url,pub,issuer in items:
        title=clean(headline)[:600]
        if not title or not url.startswith('https://'):continue
        normalized=' '+words(title).replace('reserve bank of india','rbi').replace('state bank of india','sbi')+' '
        if ' sbi ' in normalized and 'SBIN' in names:normalized+='state bank of india '
        symbols={s for k,s in lookup.items() if ' '+k+' ' in normalized}
        if ' state bank of india ' in normalized:symbols.discard('BANKINDIA')
        if issuer in names:symbols={issuer}
        if not symbols and POLICY.search(title):symbols={'*'}
        if not symbols:continue
        published=timestamp(pub)
        at=max(received,published or received)
        category='Policy' if POLICY.search(title) else 'Approval' if MILESTONE.search(title) else tag(title)[0]
        priority=int(category in {'Policy','Approval','Credit risk','Operational disruption','Results',
                                  'Order or contract','Regulatory','Acquisition','Outlook'})
        if re.search(r'\b(shares?|stock) (surge|jump|rise|fall|gain|drop|rall|slump)',title,re.I):
            priority=0
        tone=sentiment(title)
        tokens=set(normalized.split())
        for sym in sorted(symbols):
            key=hashlib.sha256(json.dumps([sym,feed,url,title],ensure_ascii=False).encode()).hexdigest()
            cluster=key
            recent=db.execute('''SELECT headline,cluster FROM story WHERE symbol=? AND category=?
                AND tone=? AND priority=? AND available BETWEEN ? AND ? ORDER BY available DESC LIMIT 100''',
                (sym,category,tone,priority,at-86400,at))
            for row in recent:
                other=set(words(row['headline']).split())
                if tokens and len(tokens&other)/len(tokens|other)>=.78:
                    cluster=row['cluster']
                    break
            added+=db.execute('INSERT OR IGNORE INTO story VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                (key,sym,feed,title,url,published,received,at,category,tone,priority,cluster)).rowcount
    return added

def collect(names,get=download,clock=market.now):
    feeds=dict(FEEDS)
    key=os.getenv('GNEWS_API_KEY')
    now=int(clock().timestamp())
    if key:
        query=QUERIES[(now//1800)%len(QUERIES)]
        feeds['GNews']='https://gnews.io/api/v4/search?'+urlencode(dict(
            q=query,lang='en',country='in',max=10,sortby='publishedAt',apikey=key))
    with closing(connect()) as db:
        for feed,url in feeds.items():
            with db:
                if not db.execute("""INSERT INTO poll VALUES (?,?,'Checking')
                    ON CONFLICT(feed) DO UPDATE SET attempted=excluded.attempted,status='Checking'
                    WHERE attempted<=?""",(feed,now,now-(1800 if feed=='GNews' else 300))).rowcount:continue
            try:
                raw=get(url)
                received=int(clock().timestamp())
                items=list(parse(raw,feed))
                with db:count=insert(db,names,feed,items,received)
                status=f'{count} new' if items else 'Empty feed'
            except Exception as exc:
                status='Unavailable ('+type(exc).__name__+')'
            with db:db.execute('UPDATE poll SET status=? WHERE feed=? AND attempted=?',(status,feed,now))

def snapshot(sym,cutoff):
    at=int(cutoff.timestamp())
    if not DB.exists():return dict(events=[],sources=[])
    with closing(connect()) as db:
        rows=db.execute("""SELECT * FROM story WHERE symbol IN (?, '*') AND available BETWEEN ? AND ?
                       ORDER BY priority DESC, available DESC,id""",(sym,at-7*86400,at))
        events=[]
        seen=set()
        for r in rows:
            if r['cluster'] in seen:continue
            seen.add(r['cluster'])
            events.append(dict(symbol=r['symbol'],headline=r['headline'],url=r['url'],feed=r['feed'],
                category=r['category'],priority=r['priority'],tone=r['tone'],
                time=datetime.fromtimestamp(r['available'],market.IST).strftime('%d %b %H:%M IST')))
            if len(events)==12:break
        return dict(events=events,sources=[dict(r) for r in db.execute('SELECT * FROM poll ORDER BY feed')])
