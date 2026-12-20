import unittest
import numpy as np
import pandas as pd
from core.data_pipeline import asof_inputs,session_targets,split
from core.fundamentals import quality
from core.valuation import dcf,implied_growth
from core.ensemble import coherent_path,choose_weight
from core.monitoring import direction_metrics,conformal_radius
from core.events import earnings_surprise
from core.temporal import windows

class CoreTests(unittest.TestCase):
    def test_asof(self):
        a=pd.DataFrame({"symbol":["A"],"origin":["2025-01-02T10:00Z"]})
        b=pd.DataFrame({"symbol":["A","A"],"available_at":["2025-01-01T10:00Z","2025-01-02T11:00Z"],"value":[1,2]})
        self.assertEqual(asof_inputs(a,b,["symbol"]).value.iloc[0],1)
    def test_targets(self):
        t=session_targets(pd.Series([100.,110.,99.,108.9]))
        np.testing.assert_allclose(t.iloc[0],np.log([1.1,.9,1.1]))
    def test_purge(self):
        f=pd.DataFrame({"origin":["2025-01-01","2025-01-03","2025-01-05"],"settled_at":["2025-01-03","2025-01-04","2025-01-06"]})
        a,b,c=split(f,"2025-01-03","2025-01-05")
        self.assertEqual([a.sum(),b.sum(),c.sum()],[0,1,1])
    def test_dcf(self):
        p=dcf(100,.05,.12,.03)
        self.assertAlmostEqual(implied_growth(p,fcf=100,discount=.12,terminal_growth=.03),.05)
    def test_missing(self):
        self.assertIsNone(quality({"sector":"Banks"})["roic"])
        self.assertIsNone(earnings_surprise(10,None))
    def test_path(self):
        np.testing.assert_allclose(coherent_path(100,np.log([1.1,.9,1.1])),[110,99,108.9])
    def test_weight(self):
        self.assertEqual(choose_weight([1],[.5],[.9],[1]),0)
    def test_metrics(self):
        self.assertEqual(direction_metrics([1,-1],[.9,.1])["accuracy"],1)
        self.assertTrue(np.isinf(conformal_radius([1,2],.95)))
    def test_windows(self):
        np.testing.assert_array_equal(windows(np.arange(6).reshape(3,2),2),[[0,1,2,3],[2,3,4,5]])
