"""Use a frozen model on a single supplied daily cross-section. No outcomes are read."""
import argparse
from datetime import date
import numpy as np
import pyarrow.parquet as pq
from evaluate import check_lock,score
from panel import ROOT,INPUT,engineer

def predict_day(source,day,folder):
    lock=check_lock(folder)
    cols=['date','asset','symbol','eligible']+INPUT
    data=pq.read_table(source,columns=cols,filters=[('date','=',day),('eligible','=',True)])
    df=data.to_pandas().sort_values('asset').reset_index(drop=True)
    if len(df)<20 or df.asset.duplicated().any():
        raise ValueError('Supply a complete cross-section with one row per eligible asset')
    required=[k for k in INPUT if k not in ['delivery_bp','mom252_bp']]
    if df[required].isna().any().any():
        raise ValueError('Incomplete required inputs for this day')
    bounds=np.array([0,len(df)])
    result=df[['date','asset','symbol']].copy()
    result['score']=score(folder,lock,engineer(df[INPUT],bounds),bounds)
    result=result.sort_values('score',ascending=False,kind='stable')
    result.insert(0,'rank',np.arange(1,len(df)+1))
    return result

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('source',help='Parquet file with all same-day inputs')
    ap.add_argument('date',type=date.fromisoformat)
    ap.add_argument('--model',choices=['reference','results'],default='reference')
    ap.add_argument('--out',default='daily_scores.csv')
    args=ap.parse_args()
    frame=predict_day(args.source,args.date,ROOT/args.model)
    frame.to_csv(args.out,index=False)
    print(frame.head(10).to_string(index=False))
    print('Relative scores only. Review eligibility, availability and execution constraints.')

