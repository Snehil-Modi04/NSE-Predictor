from pathlib import Path
import sys,unittest
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools.rise_trial import metrics,select,interval

class RiseTrialTests(unittest.TestCase):
    def test_ties_do_not_exceed_budget(self):
        y=np.array([False]*6+[True]*4)
        scores=np.array([.1,.2,.3,.4,.6,.6,.7,.8,.6,.9])
        base=np.arange(10)>2
        _,cut=select(y,base,{'challenger':scores},.75)
        report=metrics(y,scores>cut)
        self.assertEqual(report['other'],100)
        self.assertEqual(report['rise'],75)

    def test_same_date_dependence(self):
        t=np.repeat(np.arange(50),2)
        y=np.tile([False,True],50)
        old=np.zeros(len(y),bool)
        self.assertEqual(interval(t,y,old,y),[[100,100],[0,0]])

    def test_flat_is_not_up(self):
        y=np.array([0.,1.,-1.])>0
        report=metrics(y,np.array([True,True,False]))
        self.assertEqual(report['rise'],100)
        self.assertEqual(report['other'],50)
        self.assertEqual(report['precision'],50)

    def test_fixed_calls(self):
        from tools.rise_trial import reorder
        t=np.array([1,1,2,2])
        a=np.array([True,False,False,False])
        np.testing.assert_array_equal(reorder(t,a,np.array([.1,.9,.9,.8])),[False,True,False,False])
