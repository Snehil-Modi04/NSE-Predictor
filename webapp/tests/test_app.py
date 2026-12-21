import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import tempfile,unittest,sqlite3
from unittest.mock import patch
from pathlib import Path
from datetime import datetime
import numpy as np
import app,market,engine

class CloseTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p=patch.object(app,'DB',Path(tmp.name)/'tracked.sqlite3')
        p.start();self.addCleanup(p.stop)
        t=patch.object(market,'now',return_value=datetime(2026,12,18,19,tzinfo=market.IST))
        self.now=t.start();self.addCleanup(t.stop)
        app.init()
        self.sym='RELIANCE'
        self.origin=app.DATES[-1]
        self.save={'sym':self.sym,'origin':self.origin}
    def test_remove_and_restore_stock(self):
        with sqlite3.connect(app.DB) as db:
            rows=[('HAL','2026-12-17','first','{}'),('HAL',self.origin,'second','{}')]
            db.executemany('insert into saved values (?,?,?,?)',rows)
        for _ in range(2):
            app.query('untrack',{'sym':'hal'})
        app.init()
        self.assertEqual(app.query('removed',{}),['HAL'])
        self.assertEqual(app.query('saved',{}),[])
        self.assertEqual(app.query('info',{})['count'],0)
        app.query('restore',{'sym':'HAL'})
        self.assertEqual(app.query('info',{})['count'],2)
        with sqlite3.connect(app.DB) as db:
            self.assertEqual(db.execute('select * from saved order by origin').fetchall(),rows)
        with self.assertRaises(ValueError):
            app.query('untrack',{'sym':'INVALID'})

    def test_track_updates(self):
        app.query('save',self.save);app.query('save',self.save)
        records=app.query('saved',{})
        self.assertEqual(len(records),1)
        old=records[0]['steps']
        self.assertEqual([s['status'] for s in old],['Pending']*3)
        for j in range(3):
            self.now.return_value=datetime(2026,12,21+j,18,tzinfo=market.IST)
            app.add(old[j]['day'],{self.sym:(120000,138000,110000,125000+100*j)})
            new=app.query('saved',{})[0]['steps']
            self.assertEqual(sum(s['actual'] is not None for s in new),1+j)
            self.assertEqual(new[j]['error'],round(abs(old[j]['estimate']-1250-j),2))
            for i in range(3):
                self.assertEqual(old[i]['estimate'],new[i]['estimate'])
                self.assertEqual(old[i]['margin'],new[i]['margin'])
        with sqlite3.connect(app.DB) as db,self.assertRaises(sqlite3.IntegrityError):
            db.execute("update saved set body='{}'")
    def test_missed_trading_day(self):
        app.query('save',self.save)
        self.now.return_value=datetime(2026,12,22,19,tzinfo=market.IST)
        with self.assertRaises(ValueError):app.add('2026-12-22',{})
        app.add('2026-12-21',{})
        self.assertEqual(app.query('saved',{})[0]['steps'][0]['status'],'No close')
        with self.assertRaises(ValueError):app.query('save',self.save)
    def test_stale(self):
        self.now.return_value=datetime(2026,12,21,10,tzinfo=market.IST)
        with self.assertRaises(ValueError):app.query('save',self.save)
    def test_weekend_and_holiday(self):
        self.assertEqual(market.upcoming('2026-12-23'),['2026-12-24','2026-12-28','2026-12-29'])
    def test_forecast_does_not_depend_on_next_three_closes(self):
        bars=app.history(None,self.sym,app.DATES)
        i=len(bars)-4
        first=app.snapshot(self.sym,bars,app.DATES,i)
        changed=bars.copy()
        changed[i+1:]*=.5
        self.assertEqual(first,app.snapshot(self.sym,changed,app.DATES,i))
        u=app.universe(app.DB,tuple(app.DATES))
        before=engine.path(u,self.sym,app.DATES[:i+1],app.MODEL)
        self.assertEqual(first['steps'],engine.forecast(before,bars[:i+1,3],i))
    def test_replay(self):
        r=app.query('replay',dict(sym=self.sym,origin='2026-12-15'))
        self.assertEqual([s['actual'] for s in r['steps']],[1240.,1244.,1246.])
        self.assertEqual([s['inside'] for s in r['steps']],[s['error']<=s['margin'] for s in r['steps']])
        self.assertEqual(app.query('saved',{}),[])
    def test_missing_bars(self):
        with self.assertRaises(ValueError):engine.forecast({'valid':[False]},np.zeros(1),0)
    def test_extended_csv_and_storage(self):
        header='SYMBOL,SERIES,DATE1,OPEN_PRICE,HIGH_PRICE,LOW_PRICE,CLOSE_PRICE,TTL_TRD_QNTY,DELIV_PER'
        body=[f'{sym},EQ,21-Dec-2026,1250,1260,1200,1247,250000,46.5' for sym in list(app.NAMES)[:800]+['NIFTYBEES']]
        day,rows=market.parse(('\n'.join([header]+body)).encode())
        self.now.return_value=datetime(2026,12,21,18,tzinfo=market.IST)
        app.add(day,rows)
        with sqlite3.connect(app.DB) as db:
            self.assertEqual(db.execute('select volume,delivery from flows limit 1').fetchone(),(250000,.465))
            self.assertEqual(db.execute("select c from prices where sym='NIFTYBEES'").fetchone(),(124700,))

    def test_old_saved_forecast(self):
        import json
        record=dict(sym=self.sym,base=1246,origin=self.origin,planned=market.upcoming(self.origin),
                    steps=[dict(step=1,estimate=1246.26,margin=25.32)])
        with sqlite3.connect(app.DB) as db:
            db.execute('insert into saved values(?,?,?,?)',(self.sym,self.origin,self.origin,json.dumps(record)))
        self.assertEqual(app.query('saved',{})[0]['steps'][0]['estimate'],1246.26)

    def test_bad_file(self):
        with self.assertRaises(ValueError):market.parse(b'<html>not a daily file</html>')

if __name__=='__main__':unittest.main()
