from pathlib import Path
import sys,unittest
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app,engine,pipeline
from factors import Universe

class ReturnTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.u=app.seed_universe()
        cls.replay=engine.path(cls.u,'RELIANCE',app.DATES,app.MODEL)
        cls.c=app.history(None,'RELIANCE',app.DATES)[:,3]

    def test_earlier_forecasts(self):
        t=len(self.c)-4
        a=engine.forecast(self.replay,self.c,t)
        changed=self.c.copy()
        changed[t+1:]*=.5
        self.assertEqual(a,engine.forecast(self.replay,changed,t))
        self.assertLess(self.replay['versions'][t],self.replay['versions'][-1])

    def test_features_ignore_later_bars(self):
        j=self.u.idx['RELIANCE']
        f,ok=self.u.features(j)
        old=self.u.a[-3:,j].copy()
        try:
            self.u.a[-3:,j]=np.nan
            g,other=self.u.features(j)
            for k in f:np.testing.assert_allclose(f[k][:-3],g[k][:-3],equal_nan=True)
        finally:self.u.a[-3:,j]=old

    def test_history(self):
        steps=engine.forecast(self.replay,self.c,len(self.c)-1)
        for s in steps:
            self.assertAlmostEqual(s['estimate'],self.c[-1]*(1+s['move']/100),delta=.0051)
            self.assertTrue(0<s['up']<1 and s['margin']>0)
            self.assertEqual(s['samples'],250)
            self.assertAlmostEqual(s['market']+s['sector']+s['stock'],s['move'])
        first=np.flatnonzero(self.replay['valid'])[0]
        self.assertEqual(engine.forecast(self.replay,self.c,first)[0]['samples'],0)

    def test_signal(self):
        pred=pipeline.labels(np.array([1,-1,-1,1]),np.array([.65,.35,.65,.51]),dict(high=.6,low=.4))
        self.assertEqual(list(pred),['Bullish','Bearish','No clear signal','No clear signal'])

    def test_exact_rank_and_index(self):
        self.assertTrue(np.isfinite(self.replay['rank'][-1]))
        self.assertTrue(self.replay['official'][-1])
        self.assertTrue(np.isfinite(self.replay['nifty'][-1]))
        self.assertTrue(np.isfinite(self.replay['volume'][-1]))

    def test_fold_dates(self):
        for d in app.MODEL['folds']:
            for m in pipeline.load(d+'.json'):
                self.assertLess(m['through'],d)
                self.assertTrue(set(m['keys'])<=set(app.MODEL['features']))
