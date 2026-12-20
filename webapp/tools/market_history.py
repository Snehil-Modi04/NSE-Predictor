"""Compute one row per session from the earlier NSE archive, stopping before the panel."""
import duckdb
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def earlier():
    conn=duckdb.connect(config={'threads':3})
    data=[str(ROOT.parent/'data'/(s+'.parquet')) for s in ('train','validation')]
    df=conn.execute("""
    with bars as (select date,sid,asset, mom1_bp/10000. as r,close_paise/open_paise-1 as body,
        (close_paise-low_paise)/greatest(1,high_paise-low_paise) as pos
        from read_parquet(?) where series='EQ' and not fund_hint and abs(mom1_bp)<2500
        and open_paise>0 and date<'2019-12-06')
    select date,avg(r) as ret,avg((r>0)::int) as breadth,stddev_pop(r) as disp,
        avg(body) as intraday,avg(pos) as location,avg((r>0.03)::int) as winners,
        avg((r< -0.03)::int) as losers,avg((body>0)::int) as green
     ,avg((r1>0)::int) as up1,avg(((1+r1)*(1+r2)>1)::int) as up2,avg(((1+r1)*(1+r2)*(1+r3)>1)::int) as up3 from (select *,if(lead(sid,1) over w=sid+1,lead(r,1) over w,null) r1,if(lead(sid,2) over w=sid+2,lead(r,2) over w,null) r2,if(lead(sid,3) over w=sid+3,lead(r,3) over w,null) r3 from bars window w as (partition by asset order by sid)) group by date having count(*)>100 order by date
    """,[data]).df()
    df.to_csv(ROOT/'tools'/'early_sessions.csv',index=False)
if __name__=='__main__':earlier()
