"""Point-in-time event and overlay checks."""
import sys,json,unittest,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app,events,engine,numpy as np

class EventTests(unittest.TestCase):
    def test_window(self):
        self.assertEqual(events.context('2026-11-02')['shift'],0)
        self.assertAlmostEqual(events.context('2026-11-03')['shift'],.02)
        self.assertEqual(events.context('2026-11-08')['shift'],0)
        self.assertEqual(events.context('2026-11-12')['active'],[])

    def test_announcement_after_close(self):
        earlier=events.context('2025-09-03')
        self.assertFalse(any(r['type']=='policy' for r in earlier['active']))
        self.assertNotEqual(earlier['upcoming']['type'],'policy')
        self.assertGreater(events.context('2025-09-04')['risk'],0)
        self.assertFalse(events.context('2025-09-07')['risk'])

    def test_no_unannounced_event(self):
        row=dict(date='2026-04-08',known_from='2026-04-07',type='mpc')
        self.assertEqual(events.context('2026-04-06',[row]),events.context('2026-04-06',[]))
        same=events.context('2026-04-07',[row,row])
        self.assertEqual(same['risk'],events.weights()['policy'])
        self.assertEqual(same['shift'],0.)

    def test_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/'events.csv'
            f.write_text('date,type,label,known_from,source\n2027-01-10,policy,Test,2027-01-09,https://example.org\n')
            with self.assertRaises(ValueError):events.read_events([f])

    def test_stock_replay(self):
        u=app.seed_universe()
        run=engine.path(u,'RELIANCE',app.DATES,app.MODEL)
        bars=app.history(None,'RELIANCE',app.DATES)
        for day in ['2026-11-05','2026-12-03','2026-12-18']:
            t=app.DATES.index(day)
            rec=app.snapshot('RELIANCE',bars,app.DATES,t,run)
            json.dumps(rec,allow_nan=False)
            for h,s in enumerate(rec['steps']):
                self.assertAlmostEqual(s['move'],100*run['base_move'][t,h]+s['eventMove'])
                self.assertEqual(s['eventMove']>0,day=='2026-11-05')
                self.assertEqual(s['scenarioMargin'] is not None,day=='2026-12-03')
                if s['scenarioMargin'] is not None:self.assertGreater(s['scenarioMargin'],s['margin'])
