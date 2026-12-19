"""Compile the downloaded daily NSE reports, preserving missing months."""
from pathlib import Path
import sys
import numpy as np
import pandas as pd
from fetch_context import ROOT,paths
sys.path.insert(0,str(ROOT))
from context_features import index_row,pe_rows
folder=Path(sys.argv[1])
days=np.load(ROOT/'market_panel.npz')['days'].tolist()
indices=[];vals=[]
ends=set({s[:7]:s for s in days}.values())
for day in days:
    a,b=[folder/Path(p).name for p in paths(day)]
    if day>'2026-10-26' and a.exists():indices.append(index_row(a.read_bytes(),day))
    if day in ends and b.exists():vals.append(pe_rows(b.read_bytes(),day))
print(len(indices),len(vals),vals[0].date.iloc[0],sum(v.pe.notna().sum() for v in vals))
pd.concat(vals,ignore_index=True).to_parquet(ROOT/'valuations.parquet',compression='zstd',index=False)
pd.DataFrame(indices).to_csv(ROOT/'indices.csv',index=False)
