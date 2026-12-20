import json,sys,unittest
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import trajectory as tr,app,engine
from tools.fit_path import targets
from tools.check_path import paired_interval

class TrajectoryTests(unittest.TestCase):
    def test_each_target_uses_previous_session(self):
        a=np.zeros((2,11))
        a[:,[2,5,8]]=[[.1,.045,.045],[0.,-.1,np.nan]]
        np.testing.assert_allclose(targets(a),[[.10,-.05,0],[0,-.1,np.nan]],atol=1e-10,equal_nan=True)

    def test_path_and_direction_agree(self):
        rng=np.random.default_rng(99)
        n=1000
        v=rng.uniform(.006,.08,n)
        q,base,event=tr.project(app.MODEL['folds'][-1],rng.uniform(.15,.85,(n,3)),
            rng.normal(0,.03,(n,3)),v,np.array([2,3,4]),rng.uniform(.2,.8,(n,3)),rng.choice([0,.02],n))
        np.testing.assert_equal(q>.5,base+event>0)
        self.assertTrue(np.all((q>=.01)&(q<=.99)))

    def test_constant_path_is_flat(self):
        m=np.full((1,3),.5)
        q,level=tr.reconcile(m,np.zeros_like(m),np.array([.01]),np.array([2,3,4]),m)
        np.testing.assert_allclose(q,m)
        np.testing.assert_allclose(level,0.)

    def test_cutoffs(self):
        for day in app.MODEL['folds']:
            self.assertEqual([e['lead'] for e in tr.models()[day]],[1,2,3])
            for e in tr.models()[day]:
                self.assertLess(e['through'],day)
                self.assertGreater(e['rows'],10000)

    def test_step_scoring_uses_consecutive_closes(self):
        # Cumulative day two remains positive while the second step is down.
        n=20
        bars=np.tile(np.arange(100.,100+n)[:,None],(1,4))
        values=np.zeros((n,3,5))
        values[:,:,0]=[.03,.02,.02]
        values[:,:,3:]=[.6,.01]
        run=dict(mult=np.ones(n),bad_count=np.zeros(n),valid=np.ones(n,bool),
                 values=values,limits=np.tile([2.,-1.,1.],(n,3,1)))
        a,b,c=app.stats(bars,run)
        self.assertEqual((a['arrowExact'],b['arrowExact'],c['arrowExact']),(100,0,0))
        self.assertEqual(b['hit'],100)
        self.assertIsNone(b['otherRecall'])

    def test_paired_dates_keep_stocks_together(self):
        days=np.repeat(np.arange(40),2)
        delta=np.tile([-1.,1.],40)
        self.assertEqual(paired_interval(days,delta),[0.,0.])
        self.assertIsNone(paired_interval(days[:10],delta[:10]))

    def test_live_path(self):
        u=app.seed_universe()
        run=engine.path(u,'TCS',app.DATES,app.MODEL)
        idx=run['valid']
        vals=run['values'][idx]
        np.testing.assert_equal(vals[:,:,3]>.5,vals[:,:,:3].sum(2)>0)
        np.testing.assert_allclose(vals[:,:,:3].sum(2),run['previous'][idx,:,0]+run['path_move'][idx])
        np.testing.assert_allclose(vals[:,:,3],run['previous'][idx,:,1]+run['path_shift'][idx])
