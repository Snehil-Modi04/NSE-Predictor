"""Optional input audit. Run with no arguments for train and validation only."""
import sys
import json
import pyarrow.parquet as pq
import numpy as np
from panel import DATA,ROOT,BOUNDS,digest
names=['train','validation']+(['test'] if '--include-test' in sys.argv else [])
ref=json.loads((ROOT/'data_manifest.json').read_text())
for name in names:
    f=DATA/(name+'.parquet')
    if digest(f)!=ref[name]['sha256']:
        raise ValueError(f'Unexpected checksum for {name}. Check your private data release.')
    df=pq.read_table(f,columns=['asset','date','sid','exit_5_date','y5_bp']).to_pandas(date_as_object=False)
    lo,hi=BOUNDS[name]
    assert len(df)==ref[name]['rows'] and df.y5_bp.count()==ref[name]['outcomes']
    assert df.date.ge(lo).all() and df.date.lt(hi).all()
    assert not df.duplicated(['asset','date']).any()
    assert df.sid.is_monotonic_increasing
    days=df.groupby('sid').date.first()
    assert days.is_monotonic_increasing and days.is_unique and (np.diff(days.index)==1).all()
    assert (df.sid.map(days)==df.date).all()
    exact=df.sid.map(days.shift(-6))
    assert ((df.exit_5_date==exact)|(df.exit_5_date.isna()&exact.isna())).all()
    assert not (df.y5_bp.notna()&df.exit_5_date.isna()).any()
    print(name,len(df),'rows,',df.y5_bp.count(),'observed targets. Checks passed.')
    del df

