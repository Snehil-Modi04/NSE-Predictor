"""Point-in-time tests for the session model and the two-stage blend."""
import sys,unittest,json
from pathlib import Path
import numpy as np
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app,pipeline,session_model as sm
from tools.study_sessions import fit

class SessionTests(unittest.TestCase):
    def test_dates_and_outcomes(self):
        rng=np.random.default_rng(749)
        frame=pd.DataFrame({k:rng.normal(size=100) for k in ['ret','breadth','disp','intraday','location','winners','losers','green']})
        frame['date']=pd.bdate_range('2022-01-03',periods=len(frame))
        m,c=sm.inputs(frame)
        frame['up1']=1
        frame.loc[80:,'breadth']=-100
        m2,c2=sm.inputs(frame)
        np.testing.assert_equal(m[:80],m2[:80])
        np.testing.assert_equal(c,c2)
        self.assertEqual((m.shape[1],c.shape[1]),(54,8))

    def test_purged_boundary(self):
        rng=np.random.default_rng(897)
        x=rng.normal(size=(180,8));y=rng.random(180)
        for h in (2,3):
            altered=y.copy()
            altered[150-h:]=1
            self.assertEqual(fit(x,y,150,h),fit(x,altered,150,h))

    def test_price_and_probability(self):
        u=app.seed_universe()
        f,_=u.features(u.idx['RELIANCE'])
        for day in app.MODEL['folds']:
            i=u.days.index(day)
            x={k:v[i:i+1] for k,v in f.items()}
            for h,(old,new) in enumerate(zip(pipeline.load_v4(day+'.json'),pipeline.load(day+'.json')),1):
                a,p,w=pipeline.estimate(x,old)
                b,q,scale=pipeline.estimate(x,new)
                np.testing.assert_allclose(q,(p+x['session'+str(h)]).clip(.01,.99))
                np.testing.assert_allclose(b[:,0]-a[:,0],.65*new['prob_slope']*x['vol20'].clip(.006,.08)*(q-p),atol=1e-10)
                np.testing.assert_equal(b[:,1:],a[:,1:])
                np.testing.assert_equal(w,scale)
                self.assertLess(new['session']['through'],day)
                self.assertLess(new['session']['80'],new['session']['95'])

    def test_deployed_prefix(self):
        u=app.seed_universe()
        frame=sm.summarize(u)
        models=json.loads((sm.ROOT/'session_models.json').read_text())
        short=sm.adjustments(u.days[:-10],sm.inputs(frame.iloc[:-10]),models)
        full=sm.adjustments(u.days,sm.inputs(frame),models)
        for k in short:np.testing.assert_allclose(short[k],full[k][:-10],atol=1e-10)
