from pathlib import Path
import sys,unittest
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app,engine

class ReturnTests(unittest.TestCase):
    def test_market_window(self):
        x=np.arange(200,dtype=float).reshape(10,20)+100
        np.testing.assert_allclose(engine.market_vol(x)[:12],engine.market_vol(x[:,:12]))

    def test_history(self):
        b=app.history(None,'RELIANCE',app.DATES)
        mv=engine.market_vol([app.history(None,k,app.DATES)[:,3] for k in engine.BASKET])
        steps=engine.forecast(b,app.MODEL,mv)
        for s in steps:
            self.assertAlmostEqual(s['estimate'],b[-1,3]*(1+s['move']/100),delta=.0051)
            self.assertTrue(0<s['up']<1 and s['margin']>0)
            self.assertEqual(s['samples'],250)
        for s in engine.forecast(b[-21:],app.MODEL,mv[-21:]):
            self.assertEqual(s['samples'],0)
            self.assertEqual(s['signal'],'No clear signal')

    def test_signal(self):
        self.assertEqual(engine.signal(1,.65),'Bullish')
        self.assertEqual(engine.signal(-1,.35),'Bearish')
        self.assertEqual(engine.signal(-1,.65),'No clear signal')
        self.assertEqual(engine.signal(1,.51),'No clear signal')
