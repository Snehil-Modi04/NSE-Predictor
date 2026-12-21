import os,sys,tempfile,unittest,json
from unittest.mock import patch
from pathlib import Path
from contextlib import closing
from datetime import datetime,timedelta
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import news_engine as n
from news_study import study,observations

class NewsTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db=patch.object(n,'DB',Path(tmp.name)/'events.db')
        self.db.start()
        self.addCleanup(self.db.stop)
        self.names={'HAL':'Hindustan Aeronautics Limited','TCS':'Tata Consultancy Services Limited','BANKINDIA':'Bank of India'}
        self.now=datetime.fromisoformat('2026-01-02T12:00:00+05:30')
    def test_time(self):
        with closing(n.connect()) as db,db:
            t=int(self.now.timestamp())
            rows=[('Tejas Mk1A cleared','https://example.com/a',None,''),
                  ('Tejas Mk1A cleared','https://example.com/b',None,''),
                  ('Tata Consultancy Services order win','https://example.com/c','2026-01-03T12:00:00+05:30','')]
            self.assertEqual(n.insert(db,self.names,'PIB',rows,t),3)
            self.assertEqual(n.insert(db,self.names,'PIB',rows,t+20),0)
        self.assertFalse(n.snapshot('HAL',self.now-timedelta(seconds=1))['events'])
        self.assertEqual(len(n.snapshot('HAL',self.now)['events']),1)
        self.assertFalse(n.snapshot('TCS',self.now)['events'])
        self.assertEqual(len(n.snapshot('TCS',self.now+timedelta(days=1))['events']),1)
    def test_feeds(self):
        calls=[]
        def get(url):
            calls.append(url)
            if 'gnews.io' in url:raise ValueError(url)
            if url==n.RSS:return b'<rss><item><title>HAL - Order win</title></item></rss>'
            return b'<rss><item><title>Reserve Bank of India repo rate cut</title></item></rss>'
        with patch.dict(os.environ,GNEWS_API_KEY='private_test'):
            for _ in range(2):n.collect(self.names,get,lambda:self.now)
        self.assertEqual(len(calls),4)
        report=n.snapshot('HAL',self.now)
        self.assertEqual(len(report['events']),3)
        self.assertEqual({e['symbol'] for e in report['events']},{'HAL','*'})
        self.assertNotIn('private_test',json.dumps(report))
        self.assertIn('Unavailable',str(report))
    def test_reaction(self):
        with closing(n.connect()) as db,db:
            n.insert(db,self.names,'PIB',[('HAL shares jump after Tejas Mk1A clearance','https://a',None,'')],int(self.now.timestamp()))
        self.assertFalse(n.snapshot('HAL',self.now)['events'][0]['priority'])
    def test_outcomes(self):
        from types import SimpleNamespace
        u=SimpleNamespace(days=['2026-01-0'+str(i) for i in range(1,6)],idx={'HAL':0},a=np.ones((5,1,4)),nifty=np.zeros(5))
        u.a[:,0,3]=[80,100,110,120,130]
        with closing(n.connect()) as db,db:
            n.insert(db,self.names,'PIB',[('Tejas Mk1A clearance','https://a',None,'')],int(self.now.timestamp()))
            rows=list(observations(db,u))
            np.testing.assert_allclose(rows[0][-1],[.1,.2,.3])
    def test_purge(self):
        rows=[(i,'HAL','Approval',1,np.ones(3)*.01) for i in range(504)]
        self.assertEqual(study(rows*2)['tested_dates'],1)
