"""End-to-end replay with the final seven bundled sessions supplied as new daily files."""
import sqlite3,sys,tempfile,unittest,json
from pathlib import Path
from unittest.mock import patch
from datetime import datetime,date
from contextlib import closing
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app,board,daily_rank as dr,market

class RankingTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        for obj,key,value in [(app,'DB',Path(temp.name)/'log.db'),(app,'ONLINE',True),
                              (app,'STATE',dict(working=False,checked=None,message=''))]:
            p=patch.object(obj,key,value)
            p.start()
            self.addCleanup(p.stop)
        reports=patch.object(app,"sync_context")
        reports.start();self.addCleanup(reports.stop)
        app.init()

    def test_sequential_matches_batch(self):
        self.assertEqual(app.refresh_ranks(),38)
        complete=app.rank_board({})
        self.assertEqual(complete['day'],'2026-12-18')
        self.assertEqual(complete['recent'],'2026-12-10')
        self.assertIsNone(complete['stats'])
        checked=app.rank_board({'day':complete['recent']})
        self.assertEqual(checked['stats']['entry'],'2026-12-11')
        self.assertEqual(checked['stats']['exit'],'2026-12-18')
        self.assertAlmostEqual(checked['stats']['top'],.83761794,places=6)
        self.assertEqual(app.refresh_ranks(),0)
        with closing(sqlite3.connect(app.DB)) as db:
            self.assertEqual(db.execute('select count(*) from outcomes').fetchone()[0],32)
            with self.assertRaises(sqlite3.IntegrityError):db.execute('UPDATE boards SET kind="other"')
        original=dr.seed()
        days,syms,a,c,flags,banned=original
        small=(days[:-7],syms,a[:-7],c[:-7],flags[:-7],banned)
        def fetch(d):
            rows=a[days.index(d)]
            return {syms[i]:tuple(map(int,v[:4]))+tuple(v[4:]) for i,v in enumerate(rows) if np.isfinite(v[3])}
        app.DB=app.DB.with_name('incremental.db')
        with patch.object(app,'DATES',app.DATES[:-7]),patch.object(dr,'seed',return_value=small),patch.object(market,'fetch',side_effect=fetch) as request,patch.object(market,'now') as clock:
            clock.return_value=datetime(2026,12,10,18,tzinfo=market.IST)
            app.init()
            app.sync()
            first=app.rank_board({})
            self.assertEqual(first['day'],complete['recent'])
            self.assertEqual(first['kind'],'Pre-open')
            self.assertIsNone(first['stats'])
            clock.return_value=datetime(2026,12,17,18,tzinfo=market.IST)
            app.sync()
            self.assertIsNone(app.rank_board({'day':first['day']})['stats'])
            clock.return_value=datetime(2026,12,18,18,tzinfo=market.IST)
            app.sync()
            self.assertIsNone(app.STATE.get('ranking_error'))
            self.assertEqual(app.rank_board({})['rows'],complete['rows'])
            replay=app.rank_board({'day':first['day']})
            self.assertEqual(replay['stats'],checked['stats'])
            self.assertEqual(replay['created'],first['created'])
            self.assertEqual(replay['rows'],checked['rows'])
            app.sync()
            self.assertEqual(request.call_count,7)
            self.assertEqual(app.rank_board({})['days'],complete['days'])

    def test_official_features(self):
        # Optional parity check requires the project's original reference partition.
        source=board.ROOT/'data/test.parquet'
        if not source.exists():self.skipTest('Original panel unavailable')
        import pandas as pd
        import panel
        from predict_day import predict_day
        with closing(sqlite3.connect(app.DB)) as db:
            hist=dr.History(db,app.DATES)
            x=hist.features(252)
        expected=pd.read_parquet(source,filters=[('sid','=',5409),('eligible','=',True)]).sort_values('symbol')
        self.assertEqual(x.symbol.tolist(),expected.symbol.tolist())
        np.testing.assert_allclose(x[panel.INPUT].to_numpy(float),expected[panel.INPUT].to_numpy(float),equal_nan=True,rtol=0,atol=0)
        dr.score_frames([x])
        target=predict_day(source,date(2026,10,26),board.model_folder())
        self.assertEqual(x.symbol.tolist(),target.symbol.tolist())
        np.testing.assert_allclose(x.score,target.score,atol=1e-12)

    def test_missing_archive_preserves_board(self):
        app.refresh_ranks()
        d=app.rank_board({})['day']
        with patch.object(market,'now',return_value=datetime(2026,12,21,18,tzinfo=market.IST)),patch.object(market,'fetch',side_effect=OSError):
            app.sync()
            self.assertIn('2026-12-21',app.STATE['error'])
            self.assertEqual(d,app.rank_board({})['day'])
            with self.assertRaises(ValueError):app.ingest('2026-12-21',{})
            self.assertEqual(app.query('info',{})['last'],d)

    def test_full_file_units(self):
        csv='SYMBOL,SERIES,DATE1,OPEN_PRICE,HIGH_PRICE,LOW_PRICE,CLOSE_PRICE,TTL_TRD_QNTY,DELIV_PER,TURNOVER_LACS,PREV_CLOSE\n'
        csv+='\n'.join(f'X{i},EQ,21-Dec-2026,105,110,100,108,150000,51.2,159.0,104.1' for i in range(800))
        _,bars=market.parse(csv.encode())
        np.testing.assert_allclose(bars['X0'],[10500,11000,10000,10800,150000,.512,15900000,10410])
