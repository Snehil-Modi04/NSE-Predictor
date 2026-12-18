"""Deterministic checks with synthetic data. No held-out files are opened."""
import unittest
from unittest.mock import patch
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
import pandas as pd
import panel
from panel import groups,engineer,CORE,COLS,ranks
from metrics import ic_table,basket
from select_models import choose,validation_period,blend_weights
from models import SPECS,features

def fake():
    n=90
    d=pd.DataFrame({c:np.arange(1,n+1,dtype=float) for c in panel.INPUT})
    d['asset']=['s'+str(i) for i in range(30)]*3
    d['sid']=np.repeat([0,5,10],30)
    d['date']=pd.to_datetime('2017-11-01')+pd.to_timedelta(d.sid.astype(int),unit='D')
    d['exit_5_date']=d.date+pd.Timedelta(days=6)
    d['eligible']=True
    d['y5_bp']=np.arange(n,dtype=float)
    return d

class PipelineTests(unittest.TestCase):
    def test_availability_independent(self):
        df=fake()
        with patch('panel.pq.read_table') as read:
            read.return_value.to_pandas.return_value=df
            p=panel.load('train')
            df.loc[3,'y5_bp']=np.nan
            df.loc[20:,'y5_bp']*=-1
            changed=panel.load('train')
            np.testing.assert_array_equal(p.x,changed.x)
            self.assertFalse(changed.valid[3])
            self.assertEqual(len(changed.x),90)
    def test_future_features(self):
        df=fake()
        g=groups(df.sid.to_numpy())
        x=engineer(df,g)
        df.loc[30:,CORE]=900
        np.testing.assert_array_equal(x[:30],engineer(df,g)[:30])
    def test_crossing_target(self):
        df=fake()
        df.loc[2,'exit_5_date']=pd.Timestamp('2018-01-01')
        with patch('panel.pq.read_table') as read:
            read.return_value.to_pandas.return_value=df
            with self.assertRaises(ValueError): panel.load('train')
    def test_purge(self):
        df=fake()
        with patch('panel.pq.read_table') as read:
            read.return_value.to_pandas.return_value=df
            p=panel.load('train')
            self.assertEqual(p.fit_rows('2017-11-08').sum(),30)
            self.assertEqual(p.fit_rows('2017-11-07').sum(),0)
        self.assertEqual(validation_period(df,'2017-11-01','2017-11-08').sum(),30)
    def test_forbidden_columns(self):
        bad={'y5_bp','exit_5_date','sid','asset','eligible','date','event','adj_factor'}
        for name in SPECS:
            self.assertFalse(set(features(name))&bad)
            self.assertTrue(set(features(name))<=set(COLS))
    def test_ensemble_choice(self):
        self.assertEqual(choose(dict(single=.02,equal=.05,performance=.0501,stacking=.0495)),'stacking')
        self.assertEqual(choose(dict(single=.08,equal=.05,performance=.0501,stacking=.0495)),'single')
        self.assertEqual(choose(dict(single=.02,equal=.04,performance=.06,stacking=.02)),'performance')
    def test_ranks_and_direction(self):
        df=fake()
        x=df.y5_bp.to_numpy()
        ic=ic_table(df,np.column_stack([x,-x]))
        np.testing.assert_allclose(ic.values,[[1,-1]]*3)
        np.testing.assert_allclose(ranks(np.array([1.,1.,np.nan,2.]),[0,4]),[-1/6,-1/6,0,1/3])
    def test_missing_exit_preserves_selection(self):
        df=fake()
        values=df.y5_bp.to_numpy().copy()
        df.loc[29,'y5_bp']=np.nan
        self.assertEqual(basket(df,values,k=2).missing_top.sum(),1)
    def test_price_cost(self):
        df=fake()
        df['y5_bp']=0.
        b=basket(df,np.arange(len(df)),k=2)
        self.assertAlmostEqual(b.net_20_bp.sum(),-40.)
    def test_training_metadata(self):
        import tempfile
        df=fake()
        p=np.ones((90,len(SPECS)))
        with tempfile.TemporaryDirectory() as tmp,patch('select_models.OUT',Path(tmp)):
            weights=blend_weights(df,p)
        for kind,w in weights.values():
            if kind!='stacking':
                self.assertAlmostEqual(sum(w.values()),1.)
            else: self.assertTrue(np.isfinite(list(w.values())).all())

if __name__=='__main__':
    unittest.main()

