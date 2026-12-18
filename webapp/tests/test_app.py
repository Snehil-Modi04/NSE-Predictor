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
        for h in (1,2,3):
            self.assertEqual(engine.interval(engine.path(bars,app.MODEL),i-20,h,app.MODEL),
                engine.interval(engine.path(changed,app.MODEL),i-20,h,app.MODEL))
    def test_replay(self):
        r=app.query('replay',dict(sym=self.sym,origin='2026-12-15'))
        self.assertEqual([s['actual'] for s in r['steps']],[1240.,1244.,1246.])
        self.assertEqual([s['inside'] for s in r['steps']],[False,True,True])
        self.assertEqual(app.query('saved',{}),[])
    def test_missing_bars(self):
        with self.assertRaises(ValueError):engine.forecast(np.zeros((50,4)),app.MODEL)
    def test_bad_file(self):
        with self.assertRaises(ValueError):market.parse(b'<html>not a daily file</html>')

if __name__=='__main__':unittest.main()

