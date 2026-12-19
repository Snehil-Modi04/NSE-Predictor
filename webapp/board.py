"""Read-only adapter for the existing ranker. No training or raw test panel access."""
from pathlib import Path
from functools import lru_cache
from datetime import date
import json,sys,threading
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(1,str(ROOT))
LOCK=threading.Lock()

def model_folder():
    return ROOT/('results' if (ROOT/'results/frozen.json').is_file() else 'reference')

def sources():
    options={}
    if (ROOT/'data/live.parquet').is_file():
        options['live']='Prepared snapshot'
    if (ROOT/'results/predictions.parquet').is_file():
        options['saved']='Saved evaluation scores'
    if (ROOT/'data/validation.parquet').is_file():
        options['validation']='Validation replay'
    return options

@lru_cache(maxsize=4)
def dates(path,stamp):
    import pyarrow.parquet as pq
    tab=pq.read_table(path,columns=['date'])
    return sorted((d.isoformat()[:10] for d in tab['date'].unique().to_pylist()),reverse=True)

def board(params,db=None,error=None):
    import pyarrow.parquet as pq
    available=sources()
    if db is not None:
        import daily_rank
        if db.execute('SELECT 1 FROM boards LIMIT 1').fetchone():
            available={'daily':'Daily NSE rankings',**available}
            if params.get('source','daily')=='daily':
                result=daily_rank.read(db,params.get('day'))
                result.update(options=available,warning=error)
                return result
        elif error and not params.get('source'):
            raise ValueError('Daily rankings unavailable. '+error)
    if not available:
        raise ValueError('Copy webapp into your original NSE_Ranker folder alongside data/ and predict_day.py.')
    src=params.get('source') or next(iter(available))
    if src not in available:raise ValueError('Ranking source unavailable.')
    path=ROOT/{'live':'data/live.parquet','saved':'results/predictions.parquet',
               'validation':'data/validation.parquet'}[src]
    days=dates(path,path.stat().st_mtime_ns)
    if not days:raise ValueError('The ranking file has no dates.')
    day=params.get('day',days[0])
    if day not in days:raise ValueError('Choose a date from the ranking file.')
    folder=model_folder()
    if src=='saved':
        import pandas as pd
        frame=pq.read_table(path,columns=['asset','score','rank'],
            filters=[('date','=',pd.Timestamp(day))]).to_pandas().sort_values('rank')
        frame['symbol']=frame.asset
        heading='Local evaluation output'
    else:
        from predict_day import predict_day
        with LOCK:
            frame=predict_day(path,date.fromisoformat(day),folder)
        name=json.loads((folder/'frozen.json').read_text())['winner']
        heading=('Your frozen model' if folder.name=='results' else 'Bundled reference model')+' · '+name
    rows=frame[['symbol','asset','rank','score']].to_dict('records')
    return dict(days=days,day=day,rows=rows,options=available,source=src,model=heading)

