import sys,unittest,json
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app,engine,pipeline,peers

class PeerChecks(unittest.TestCase):
    def test_dated_models(self):
        for date in app.MODEL['folds']:
            for h,m in enumerate(pipeline.load(date+'.json'),1):
                q=m['peer']
                self.assertEqual(q['h'],h)
                self.assertLess(q['fit_end'],q['through'])
                self.assertLess(q['through'],date)
                self.assertGreater(q['95'],q['80'])
                self.assertEqual(q['weight'],.5)

    def test_radius(self):
        self.assertEqual(peers.radius(np.arange(59),1.3),1.3)
        self.assertAlmostEqual(peers.radius(np.arange(100),2.),(100*95+80*2)/180)
        self.assertLess(peers.radius(np.arange(100),2.,.8),peers.radius(np.arange(100),2.))

    def test_probabilities_and_coverage(self):
        u=app.seed_universe()
        run=engine.path(u,'TCS',app.DATES,app.MODEL)
        c=app.history(None,'TCS',app.DATES)[:,3]
        for t in [app.DATES.index('2025-01-02'),len(c)-1]:
            steps=engine.forecast(run,c,t)
            json.dumps(steps,allow_nan=False)
            for s in steps:
                self.assertAlmostEqual(s['up'],.5*(s['baseUp']+s['peerUp'])+s['sessionShift'])
                self.assertTrue(0<s['beat500']<1)
                self.assertEqual(s['coverage'],95)
                self.assertGreaterEqual(s['margin'],s['margin80'])
                self.assertEqual(s['recentHit'] is None,s['samples']<30)
