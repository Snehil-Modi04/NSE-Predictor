"""Build a research panel without target columns. See START_WEB.md for arguments."""
import sys, json,zipfile
from pathlib import Path
import pandas as pd
import numpy as np
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import market
src,raw,scores=map(Path,sys.argv[1:4])
cols=['date','symbol','asset','sid','open_paise','high_paise','low_paise','close_paise','volume','delivery_bp','nifty_50_ret1_bp']
df=pd.read_parquet(src,columns=cols,filters=[('sid','>=',3700),('series','=','EQ')])
df['date']=df.date.astype(str).str[:10]
with zipfile.ZipFile(root/'daily.zip') as z:
    dates,names=json.loads(z.read('info'))
q=pd.read_parquet(scores,columns=['asset','sid','score'])
q['score']=q.groupby('sid').score.rank(pct=True)-.5
df=df.merge(q,on=['sid','asset'],how='left',validate='one_to_one')
assert df.loc[df.date<'2024-01-01','score'].isna().all()
days=sorted(df.date.unique())
assert days[-1]=='2026-10-26'
nifty=df.groupby('date').nifty_50_ret1_bp.first().reindex(days).to_numpy()/10000
syms=list(names)+sorted(set(df.symbol)-set(names))
idx={s:i for i,s in enumerate(syms)}
days+=dates[dates.index(days[-1])+1:]
assert days[-len(dates):]==dates
a=np.full((len(days),len(syms),7),np.nan,'d')
i=df.date.map({d:i for i,d in enumerate(days)}).to_numpy()
j=df.symbol.map(idx).to_numpy()
a[i,j,:4]=df[cols[4:8]].to_numpy()/100
a[i,j,4]=df.volume
a[i,j,5]=df.delivery_bp/10000
a[i,j,6]=df.score
seen=set()
for f in raw.glob('*full*.csv'):
    day,bars=market.parse(f.read_bytes())
    if day not in days[len(nifty):]:continue
    seen.add(day)
    t=days.index(day)
    for k,row in bars.items():
        if k in idx:
            a[t,idx[k],:4]=np.array(row[:4])/100
            a[t,idx[k],4:6]=row[4:6]
assert seen==set(days[len(nifty):])
with zipfile.ZipFile(root/'daily.zip') as z:
    for j,k in enumerate(names):
        c=np.frombuffer(z.read(str(j)),dtype='<i4').reshape(-1,4)
        assert np.array_equal(c,np.nan_to_num(a[-len(dates):,j,:4]*100).round()),k
print(a.shape,days[0],days[-1],flush=True)
np.savez_compressed(root/'market_panel.npz',a=np.asfortranarray(a),days=days,syms=syms,nifty=np.pad(nifty,(0,len(days)-len(nifty)),constant_values=np.nan))
