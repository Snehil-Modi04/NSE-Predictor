import sqlite3,sys,unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from forecast_core import adaptive as A, disclosures as D, holdout as H

class AdaptiveTests(unittest.TestCase):
    def test_regimes(self):
        self.assertEqual([A.regime(t,v,.01) for t,v in [(.05,.01),(-.05,.01),(.001,.01),(0,.02)]],
                         ['Bull','Bear','Sideways','High volatility'])
    def test_tone(self):
        self.assertEqual(D.sentiment('Rating upgraded'),1)
        self.assertEqual(D.sentiment('Plant shutdown'),-1)
        self.assertEqual(D.sentiment('No shutdown'),0)
        self.assertEqual(D.sentiment('Order win and downgrade'),0)
    def test_cutoff(self):
        with patch.object(D,'records',return_value={'X':[(D.stamp('2026-01-01T15:31:00+05:30'),
              dict(headline='Plant shutdown',source='https://example.org'))]}):
            self.assertEqual(A.evidence('X','2026-01-01')[-1],0)
            self.assertLess(A.evidence('X','2026-01-02')[-1],0)
    def test_causal_weights(self):
        n=310
        dates=['2026-01-01']*n
        rng=np.random.default_rng(17)
        f={k:rng.normal(size=n) for k in 'market20 mktvol5 mktvol60 breadth beta relative5 stock1 bank_excess'.split()}
        c=np.exp(rng.normal(size=n).cumsum()*.01)
        args=(f,rng.normal(size=(n,3))*.01,np.full((n,3),.03),'X',True)
        a=A.revise(dates,np.arange(n),c,*args)
        c[231:]*=np.arange(1,80)
        b=A.revise(dates,np.arange(n),c,*args)
        for i in [0,2]:np.testing.assert_array_equal(a[i][:231],b[i][:231])
        self.assertEqual(A.choose(a[0],a[0],b[0]),0)
    def test_holdout(self):
        db=sqlite3.connect(':memory:')
        H.setup(db)
        days=list(map(str,range(66)))
        db.execute("""insert into prospective values ('0','t','hash','{"X":[[0.01,0.02,0.03],[0,0,0]]}')""")
        with self.assertRaises(sqlite3.IntegrityError):db.execute('delete from prospective')
        with self.assertRaises(ValueError):H.score(db,days[:-1],None)
        u=SimpleNamespace(days=days,idx={'X':0},a=np.ones((66,1,4)))
        u.a[:,0,3]+=np.arange(66)*.01
        r=H.score(db,days,u)
        self.assertFalse(r['complete'])
        self.assertEqual(r['live']['direction'],1)
        self.assertEqual(r['original']['direction'],0)
        db.close()
