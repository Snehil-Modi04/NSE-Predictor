"""Share-unit changes, data quarantine and signal diagnostics."""
import sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import quality,engine,app,pipeline,daily_rank


class QualityTests(unittest.TestCase):
    def test_split_volume_and_missing_flow(self):
        a=np.ones((4,1,7))
        a[:,0,:4]=np.array([98,100,51,50])[:,None]
        a[:,0,4]=[100,100,200,200]
        raw=a.copy()
        flags=np.array([[0],[2],[0],[1]],np.uint8)
        m=quality.apply(a,np.array([[1],[1],[2],[1]]),flags)
        np.testing.assert_equal(m[:,0],[1,1,2,2])
        np.testing.assert_equal(a[:3,0,3],[98,100,102])
        np.testing.assert_equal(a[:3,0,3]*a[:3,0,4],raw[:3,0,3]*raw[:3,0,4])
        self.assertTrue(np.isnan(a[1,0,5]))
        self.assertTrue(np.isnan(a[3]).all())
        y=quality.target(a[:,0,3],1)
        self.assertAlmostEqual(y[1],.02)
        self.assertTrue(np.isnan(y[2:]).all())

    def test_maturity_uses_origin_units(self):
        run=dict(mult=np.array([1.,2.,2.,2.]),bad_count=np.array([0,0,1,1]))
        c=np.array([100.,52.,0.,55.])
        self.assertEqual(engine.observed(run,c,0,1),104)
        self.assertTrue(np.isnan(engine.observed(run,c,0,3)))
        self.assertTrue(np.isnan(quality.target(c,3)[0]))
        rec=dict(origin='a',planned=['b','c','d'],steps=[dict(step=k,estimate=104,margin=2) for k in [1,3]])
        s,t=app.compare(rec,list('abcd'),np.tile(c[:,None],(1,4)),run)['steps']
        self.assertEqual((s['actual'],s['raw'],s['error'],s['adjusted']),(104,52,0,True))
        self.assertEqual((t['status'],t['actual']),('Excluded',None))

    def test_discontinuity_override(self):
        with tempfile.TemporaryDirectory() as d,patch.object(quality,'ROOT',Path(d)):
            days=['2026-10-26','2026-10-27']
            np.savez(Path(d)/'quality.npz',factor=np.ones((2,1)),flags=np.zeros((2,1),np.uint8),days=days,syms=['X'])
            a=np.ones((2,1,7))
            a[:,0,3]=[100,50]
            with self.assertRaises(ValueError):quality.clean(a.copy(),days,{'Y':0},[])
            _,flags=quality.clean(a.copy(),days,{'X':0},[])
            self.assertEqual(flags[1,0],1)
            file=Path(d)/'local'/'actions.csv'
            file.parent.mkdir()
            header='date,symbol,shares_after,shares_before\n'
            valid='2026-10-27,X,2,1\n'
            file.write_text(header+valid)
            m,flags=quality.clean(a,days,{'X':0},[])
            self.assertEqual((m[1,0],a[1,0,3],flags[1,0]),(2,100,0))
            for row in (valid*2,'2026-10-27,X,2,0','2026-10-26,X,2,1','2026-10-27,X,-2,-1'):
                file.write_text(header+row)
                with self.assertRaises(ValueError):quality.overrides(days)

    def test_rank_open_units(self):
        hist=daily_rank.History.__new__(daily_rank.History)
        hist.idx={'X':0}
        hist.a=np.ones((7,1,8))
        hist.a[:,0,0]=[100,100,101,50,50,51,52]
        hist.flags=np.zeros((7,1),bool)
        hist.units=np.array([1.,1.,1.,2.,2.,2.,2.])[:,None]
        self.assertAlmostEqual(hist.realized(0,['X'])[0],4)
        hist.flags[3]=True
        self.assertTrue(np.isnan(hist.realized(0,['X'])[0]))

    def test_explained_skew(self):
        u=app.seed_universe()
        run=engine.path(u,'RELIANCE',app.DATES,app.MODEL)
        bars=app.history(None,'RELIANCE',app.DATES)
        steps=engine.forecast(run,bars[:,3],len(bars)-1)
        f,_=u.features(u.idx['RELIANCE'])
        v=f['vol20'][-1].clip(.006,.08)
        for model,s in zip(pipeline.load(app.MODEL['folds'][-1]+'.json'),steps):
            self.assertAlmostEqual(s['skew'],100*(1-model['prob_weight'])*v*model['median_adjustment'])
            params=dict(model,median_adjustment=0.)
            parts,_,_=pipeline.estimate({k:x[-1:] for k,x in f.items()},params)
            self.assertAlmostEqual(s['move']-s['skew']-s['pathMove'],100*parts.sum(),places=6)

    def test_paired_gates(self):
        for d in app.MODEL['folds']:
            for m in pipeline.load(d+'.json'):
                self.assertEqual(m['high']>1,m['low']<0)
                self.assertGreaterEqual(m['high'],.52)
                self.assertLessEqual(m['low'],.48)
        disabled=pipeline.labels(np.array([1.,-1.]),np.array([.99,.01]),dict(high=2,low=-1))
        self.assertTrue((disabled=='No clear signal').all())

    def test_balance_includes_abstentions(self):
        run=dict(mult=np.ones(13),bad_count=np.zeros(13),valid=np.ones(13,bool),
                 values=np.zeros((13,3,5)),limits=np.tile([2.,-1.,1.],(13,3,1)))
        run['values'][:,:,3:]=[.6,.01]
        c=np.tile(np.arange(10.,23.)[:,None],(1,4))
        for s in app.stats(c,run):
            self.assertEqual((s['upProb'],s['upActual'],s['calls'],s['callHit']),(60,100,0,None))
            self.assertEqual(s['n'],len(c)-s['h'])
