import json,sys,tempfile,unittest,sqlite3
from pathlib import Path
from unittest.mock import patch
import numpy as np
import pandas as pd
from scipy.special import expit

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app,engine,context_features as cf,daily_rank,pipeline

class InputTests(unittest.TestCase):
    def test_asof_no_future_or_stale(self):
        dates=np.arange('2026-01-01','2026-01-10',dtype='datetime64[D]')
        vals=np.array([[7.,4.],[3.,np.nan]])
        out=cf.asof(dates,dates[[1,3]],vals,2)
        np.testing.assert_allclose(out[:,0],[np.nan,7,7,3,3,3,np.nan,np.nan,np.nan],equal_nan=True)
        self.assertTrue(np.isnan(out[3,1]))
        a=cf.asof(dates,dates[[1]],vals[:1],2)
        np.testing.assert_allclose(out[:3],a[:3],equal_nan=True)

    def test_ownership_availability_and_gaps(self):
        rows=pd.DataFrame(dict(symbol=['X']*3,asset=['a']*3,
           date=['2025-01-20','2025-04-23','2025-10-20'],quarter_end=['2024-12-31','2025-03-31','2025-09-30'],
           filing_day=['2025-01-19','2025-04-22','2025-10-19'],fii_bp=[400,700,900],dii_bp=[300,250,240],promoter_bp=[9000,8700,8400]))
        x=cf.holdings(rows)
        self.assertEqual(x.fii_change.iloc[1],3)
        self.assertEqual(x.dii_change.iloc[1],-.5)
        self.assertTrue(np.isnan(x.fii_change.iloc[-1]))
        rows.loc[0,'filing_day']=rows.date.iloc[0]
        with self.assertRaises(ValueError):cf.holdings(rows)

    def test_regime_causality(self):
        m=dict(mktvol20=np.linspace(.02,.08,300),market20=np.full(300,-.2),breadth=np.full(300,.3))
        a=cf.regimes(m)
        self.assertEqual(a['state'][200],3)
        for x in m.values():x[201:]=0.
        b=cf.regimes(m)
        for k in a:np.testing.assert_allclose(a[k][:201],b[k][:201],equal_nan=True)

    def test_optional_reports(self):
        row=b'Index Name,Index Date,Closing Index Value,Change(%),P/E,P/B,Div Yield\nNifty 50,21-12-2026,25000,1,20,3,1\n'
        with self.assertRaises(ValueError):cf.index_row(row,'2026-12-22')
        with tempfile.TemporaryDirectory() as d,patch('tools.fetch_context.fetch',side_effect=[row,OSError()]):
            self.assertEqual(cf.cache_reports('2026-12-21',Path(d)),['pe'])
            self.assertEqual((Path(d)/'indices-2026-12-21.csv').read_bytes(),row)

class ModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.u=app.seed_universe()
        cls.replay=engine.path(cls.u,'RELIANCE',app.DATES,app.MODEL)

    def test_dated_market_and_fundamentals(self):
        ctx=engine.explain(self.replay,len(app.DATES)-1)
        self.assertAlmostEqual(ctx['india_vix'],13.39)
        self.assertAlmostEqual(100/ctx['earnings_yield'],17.6)
        self.assertEqual(ctx['valuation'],'2026-12-18')
        self.assertEqual(ctx['filing'],'2026-10-22')
        self.assertAlmostEqual(ctx['fii_change'],-.53)
        self.assertAlmostEqual(ctx['promoter'],50.44)
        self.assertIsNone(ctx['inr_per_usd'])
        self.assertIsNone(ctx['repo_pct'])
        self.assertIsNotNone(ctx['sector_index'])
        self.assertAlmostEqual(self.replay['features']['inr_per_usd'][app.DATES.index('2026-10-26')],95.15)
        json.dumps(ctx,allow_nan=False)

    def test_rank_reference_no_carryforward(self):
        with sqlite3.connect(':memory:') as db:
            db.execute('create table prices(sym text)')
            hist=daily_rank.History(db,app.DATES)
            frame=hist.features(len(hist.days)-1)
            daily_rank.score_frames([frame])
            pct=frame.score.rank(pct=True)-.5
            self.assertAlmostEqual(self.replay['rank'][-1],float(pct[frame.symbol=='RELIANCE'].iloc[0]))
        f=self.u.ext.features(self.u.idx['RELIANCE'],'Energy',np.full(len(self.u.days),np.nan))
        self.assertTrue(np.isnan(f['rank_trend5']).all())

    def test_shap_reconstructs_probability(self):
        for i in [len(app.DATES)-1,app.DATES.index('2025-02-03'),app.DATES.index('2026-09-01')]:
            for j,a in enumerate(engine.explain(self.replay,i)['explanations']):
                logit=a['base']+a['other']+a['clipping']+sum(v['value'] for v in a['terms'])
                self.assertAlmostEqual(expit(logit),self.replay['values'][i,j,3],places=7)
                self.assertEqual(len(a['terms']),5)

    def test_optuna_and_diagnostics(self):
        for d in app.MODEL['folds']:
            for m in pipeline.load(d+'.json'):
                search=m['search']
                self.assertEqual(len(search['trials']),7)
                self.assertEqual(search['best'],np.argmin([t['brier'] for t in search['trials']]))
                self.assertTrue(all(v>0 for v in m['regime_width'].values()))
                self.assertTrue(all(m['keys'][i] not in cf.FAMILIES['Macro'] for i in m['direction_cols']))
        for m in pipeline.load(app.MODEL['folds'][-1]+'.json'):
            self.assertIn('Ranking',m['diagnostics']['without_minus_full'])
            self.assertEqual(set(m['full_feature_check']['without_minus_full']),set(cf.FAMILIES))

    def test_fallback_and_blend(self):
        f,_=self.u.features(self.u.idx['RELIANCE'])
        features={k:x[-1:] for k,x in f.items()}
        for m in pipeline.load_v4(app.MODEL['folds'][-1]+'.json'):
            parts,p,_=pipeline.estimate(features,m)
            raw,_,_=pipeline.estimate(features,dict(m,prob_weight=0.))
            alpha=m['prob_weight']
            self.assertTrue(0<=alpha<=.75)
            correction=alpha*features['vol20'].clip(.006,.08)*m['prob_slope']*(p-.5)
            np.testing.assert_allclose(parts.sum(1),raw.sum(1)*(1-alpha)+correction)
            if m['direction_source']=='prior':
                self.assertLess(m['guard_brier'][1],m['guard_brier'][0])
                self.assertLess(m['active_direction']['through'],app.MODEL['folds'][-1])

    def test_empty_index_is_not_forward_filled(self):
        c=self.u.ext.common['inr_per_usd']
        self.assertTrue(np.isnan(c[-38:]).all())
        self.assertTrue(np.isfinite(c[-39]))
        last=self.u.ext.common['india_vix'][-1]
        self.assertEqual(last,13.39)
