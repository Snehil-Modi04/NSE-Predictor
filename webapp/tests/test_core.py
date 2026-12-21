"""Causal priority, timing, accounting and serving parity for the combined model."""
from pathlib import Path
from datetime import datetime
from unittest.mock import patch
import sys,unittest,json,tempfile
import numpy as np
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app,engine,market
from forecast_core import business as B,disclosures as D,world,experts,stack
from tools.update_intelligence import notices,append

class ArchitectureTests(unittest.TestCase):
    def test_temporal_cutoffs(self):
        for day in app.MODEL['folds']:
            model=experts.models()[day]
            self.assertLess(model['trainedThrough'],model['through'])
            self.assertLess(model['through'],day)
            self.assertEqual(len(model['groups'][0]),3)
            self.assertGreater(len(model['groups'][1]),10)
            for rule in stack.fitted()[day].values():
                self.assertLess(rule['fitEnd'],rule['through'])
                self.assertLess(rule['through'],day)
                if rule['enabled']:
                    self.assertLess(rule['candidate']['brier'],rule['prior']['brier'])
                    for key in ['arrow','accuracy']:
                        self.assertGreaterEqual(rule['candidate'][key],rule['prior'][key])
    def test_maturity_by_stock(self):
        t=np.tile(np.arange(130),2)
        j=np.repeat([1,2],130)
        p=np.full((260,3),.45)
        y=np.ones_like(p)
        challenger=np.full((260,3,4),.455)
        challenger[:,:,1]=np.nan
        a,w=experts.combine(p,challenger,y,t,j)
        y[90:130]=0
        b,v=experts.combine(p,challenger,y,t,j)
        for k in range(3):np.testing.assert_allclose(a[:91+k,k],b[:91+k,k])
        np.testing.assert_allclose(a[130:],b[130:])
        self.assertTrue((w[:,:,0]>=.599999).all())
        self.assertFalse(w[:,:,2].any())
        np.testing.assert_allclose(w.sum(2),1)
        self.assertTrue(np.any(abs(a-b)>0))
    def test_overnight_clock(self):
        dates=['2026-12-18','2026-12-21']
        close,pre=world.clocks(dates)
        self.assertEqual(pre[0].hour,9)
        df=pd.DataFrame(dict(available=pd.to_datetime(['2026-12-18 13:00','2026-12-18 19:00','2026-12-21 09:01']).tz_localize(market.IST),
                             field='GIFT',value=[1.,2.,3.]))
        i=world.FIELDS.index('GIFT')
        self.assertEqual(world.align(df,close)[0,i],1.)
        self.assertEqual(world.align(df,pre,close)[0,i],2.)
        self.assertEqual(world.align(df,close)[1,i],3.)
        _,earlier=world.clocks(dates,B.stamp('2026-12-18T16:00:00+05:30'))
        self.assertTrue(np.isnan(world.align(df,earlier,close)[0,i]))
    def test_annual_vintage_and_staleness(self):
        self.assertFalse(B.asof('INFY',B.stamp('2026-04-23T15:30:00+05:30')))
        rows=B.asof('INFY',B.stamp('2026-05-01T15:30:00+05:30'))
        a=B.annual(rows,1200)
        self.assertEqual(a['ratios']['fcf'],33097)
        self.assertTrue(a['proxy'])
        self.assertEqual(a['ratios']['persistent'],5)
        self.assertNotIn('persistent',B.annual(rows[-2:],1200)['ratios'])
        self.assertIsNone(B.annual(rows,1200,financial=True)['valuation'])
        self.assertAlmostEqual(B.annual(rows,600,share_factor=2)['valuation']['value'],a['valuation']['value']/2)
        self.assertIsNone(B.annual(rows[-1:],1200)['valuation'])
    def test_valuation_roundtrip(self):
        value=B.dcf(500,.12,.13,.04,230,10)
        self.assertAlmostEqual(B.reverse(value,500,.13,.04,230,10),12)
        self.assertIsNone(B.dcf(100,.1,.03,.04,20,1))
    def test_surprise_is_ex_ante(self):
        self.assertFalse(D.snapshot('INFY',B.stamp('2026-10-23T15:30:00+05:30')))
        clock=B.stamp('2026-10-25T15:30:00+05:30')
        row=D.snapshot('INFY',clock)[0]
        self.assertAlmostEqual(row['surprise'],100*(7823-7965)/7965)
        at,r=B.records('releases.csv')['INFY'][0]
        with patch.object(D,'records',return_value={'INFY':[(at,dict(r,estimate_time=at.isoformat()))]}):
            self.assertNotIn('surprise',D.snapshot('INFY',clock)[0])
    def test_news(self):
        self.assertIn('Credit risk',D.tag('Issuer rating downgraded'))
        self.assertNotIn('Credit risk',D.tag('Company reports no default on payments'))
        raw=b'<rss><channel><item><title>TCS</title><description>Financial results</description></item></channel></rss>'
        rows=list(notices(raw,{'TCS':'Tata Consultancy Services'},market.now()))
        self.assertEqual(len(rows),1)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'feed.csv'
            for n in (1,0):self.assertEqual(append(path,rows,('symbol','source')),n)
    def test_missing_data_and_five_year_history(self):
        now=B.stamp('2026-12-18T15:30:00+05:30')
        for s in ['TCS','RELIANCE','INFY']:
            r=B.annual(B.asof(s,now),1200)
            self.assertEqual(r['years'],5)
            self.assertIn('persistent',r['ratios'])
            self.assertTrue(0<=r['ratios']['persistent']<=5)
        self.assertFalse(B.asof('AXISBANK',now))

    def test_feed_failure_preserves_cash_data(self):
        from tools import update_intelligence as fresh
        from shutil import copyfile
        def get(url):
            if 'RSS' in url:
                return b'<rss><channel><item><title>TCS</title><description>Disruption of operations</description></item></channel></rss>'
            raise OSError('Test offline')
        with tempfile.TemporaryDirectory() as d,patch.object(fresh,'ROOT',Path(d)):
            for name in ['world.csv','daily.zip']:copyfile(app.ROOT/name,Path(d)/name)
            result=fresh.update(get)
            self.assertEqual(result['news'],1)
            self.assertEqual(result['SP500'],'Test offline')
            self.assertEqual(fresh.update(get)['news'],0)

    def test_fresh_data_is_timestamped_at_receipt(self):
        from tools import update_intelligence as fresh
        from shutil import copyfile
        def get(url):
            if 'RSS' in url:raise OSError('Unavailable')
            data=url.split('id=')[1].split('&')[0]
            return ('observation_date,'+data+'\n2026-12-21,100\n2026-12-22,101\n').encode()
        clock=B.stamp('2026-12-23T08:20:00+05:30')
        with tempfile.TemporaryDirectory() as d,patch.object(fresh,'ROOT',Path(d)),patch.object(market,'now',return_value=clock):
            for name in ['world.csv','daily.zip']:copyfile(app.ROOT/name,Path(d)/name)
            result=fresh.update(get)
            self.assertEqual(result['SP500'],1)
            new=pd.read_csv(Path(d)/'local'/'international.csv')
            self.assertTrue((new.available==clock.isoformat()).all())
            self.assertEqual(fresh.update(get)['SP500'],0)

    def test_forecast_details(self):
        u=app.seed_universe()
        sym='RELIANCE'
        run=engine.path(u,sym,app.DATES,app.MODEL)
        bars=app.history(None,sym,app.DATES)
        r=app.snapshot(sym,bars,app.DATES,len(app.DATES)-1,run)
        json.dumps(r,allow_nan=False)
        m=r['intelligence']
        self.assertNotIn(sym,m['peers'])
        self.assertTrue(m['business']['annual'])
        self.assertEqual(len(m['diagnostics']),3)
        self.assertTrue(len(m['models'])==5)
        self.assertAlmostEqual(sum(s['weight'] for s in m['models']),1,places=3)
        v=run['core']
        self.assertTrue(v['large'])
        i=v['index']
        np.testing.assert_allclose(run['values'][i,:,:3].sum(2)-v['increment'],
                                   run['previous'][i,:,0],atol=1e-8)
        for i in v['index'][::20]:
            x=run['values'][i]
            np.testing.assert_equal(x[:,3]>.5,x[:,:3].sum(1)>0)
