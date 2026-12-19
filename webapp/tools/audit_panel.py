"""Generate aligned, point-in-time factor changes and data flags. Requires the original source."""
from pathlib import Path
import sys,json
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]
z=np.load(ROOT/'market_panel.npz')
days=z['days'].tolist()
syms=z['syms'].tolist()
a=z['a']
cols='date symbol asset adj_factor factor_change delivery_bad action_review fund_hint close_paise mom1_bp'.split()
d=pd.read_parquet(sys.argv[1],columns=cols,filters=[('sid','>=',3700),('series','=','EQ')]).sort_values(['symbol','date'])
i=d.date.astype(str).map({s:k for k,s in enumerate(days)}).to_numpy(int)
j=d.symbol.map({s:k for k,s in enumerate(syms)}).to_numpy(int)
assert np.allclose(a[i,j,3],d.close_paise/100)
prev=d.groupby('symbol',sort=False).shift()
same=(prev.asset==d.asset)
ratio=(prev.adj_factor/d.adj_factor).where(same,1.)
assert (np.isfinite(ratio)&(ratio>0)).all()
events=ratio.ne(1)
review=d.action_review|(prev.asset.notna()&~same)
# Never back-adjust yesterday's feature with tomorrow's action.
factors=np.ones(a.shape[:2])
factors[i,j]=ratio
flags=np.zeros(a.shape[:2],np.uint8)
flags[i,j]=review.astype(int)+2*d.delivery_bad.astype(int)+4*d.fund_hint.astype(int)
end=i.max()
last=d.groupby('symbol',sort=False).tail(1)
flags[end+1:,last.symbol.map(dict(zip(syms,range(len(syms))))).to_numpy()]=last.fund_hint.to_numpy()*4
seed=np.load(ROOT/'rank_seed.npz')
assert seed['days'].tolist()[253:]==days[end+1:]
seed_quotes=seed['a']
for k,s in enumerate(seed['syms']):
    if s not in syms:continue
    b=syms.index(s)
    prior=seed_quotes[253:,k,7]/100
    flags[end+1:,b]|=(abs(prior-a[end:-1,b,3])>.0101).astype('uint8')
r=10000*(d.close_paise/prev.close_paise*ratio-1)
match=events&same&d.mom1_bp.notna()&(np.diff(i,prepend=-10)==1)
summary=dict(start=days[0],through=days[end],rows=len(d),factor_transitions=int(events.sum()),symbols_adjusted=int(d.symbol[events].nunique()),paired_check=int(match.sum()),within_one_bp=int(((abs(r-d.mom1_bp)<=1)&match).sum()),review_rows=int(review.sum()),bad_delivery=int(d.delivery_bad.sum()),fund_rows=int(d.fund_hint.sum()),later_discontinuities=int((flags[end+1:]&1).sum()))
moves=abs(a[end+1:,:,3]/a[end:-1,:,3]-1)
summary['later_price_jumps']=[dict(date=days[end+1+k],symbol=syms[b]) for k,b in zip(*np.where(moves>=.25))]
print(summary)
(ROOT/'quality.json').write_text(json.dumps(summary,indent=2))
np.savez_compressed(ROOT/'quality.npz',factor=factors,flags=flags,days=days,syms=syms)
