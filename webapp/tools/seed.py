"""Regenerate the private seed from the ranker and NSE daily files."""
from pathlib import Path
import sys,zipfile,json,csv
from datetime import date,timedelta
import numpy as np,pandas as pd
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from market import parse,scheduled
p,r=map(Path,sys.argv[1:3])
names={row['SYMBOL'].strip():row['NAME OF COMPANY'].strip() for row in csv.DictReader(next(r.glob('archives*EQUITY_L.csv')).open(),skipinitialspace=True)}
df=pd.read_parquet(p/'test.parquet',columns=['symbol','series','date','open_paise','high_paise','low_paise','close_paise'])
days=sorted(df.date.unique())
ds=[str(x)[:10] for x in days]
patch=dict(parse(f.read_bytes()) for f in r.glob('archives*full*.csv'))
s=date(2026,10,27)
expected=[(s+timedelta(days=i)).isoformat() for i in range(53) if scheduled(s+timedelta(days=i))]
assert sorted(patch)==expected
ds+=expected
keys=sorted(names.keys()&patch[ds[-1]].keys())
idx={k:i for i,k in enumerate(keys)}
a=np.zeros((len(keys),len(ds),4),dtype='<i4')
df=df[(df.series=='EQ')&df.symbol.isin(keys)]
assert not df.duplicated(['symbol','date']).any()
a[df.symbol.map(idx).to_numpy(),df.date.map({v:i for i,v in enumerate(days)}).to_numpy()]=df.iloc[:,3:].to_numpy()
for j,d in enumerate(ds[len(days):],len(days)):
    for k,b in patch[d].items():
        if k in idx:a[idx[k],j]=b[:4]
print(len(keys),len(ds),ds[-1],a[idx['RELIANCE'],-1])
with zipfile.ZipFile(ROOT/'daily.zip','w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    z.writestr('info',json.dumps([ds,{k:names[k] for k in keys}]))
    for k,i in idx.items():
        z.writestr(str(i),a[i].tobytes())

