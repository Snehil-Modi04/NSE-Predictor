"""Optional, only needed when rebuilding the bundled Parquet files from the original master."""
from pathlib import Path
import sys
import duckdb

ROOT=Path(__file__).resolve().parent
BOUNDS={'train':(2005,2018),'validation':(2018,2024),'test':(2024,2027)}
def extract(master, name):
    import pyarrow.dataset as ds
    a,b=BOUNDS[name]
    out=ROOT/'data'/f'{name}.parquet'
    out.parent.mkdir(exist_ok=True)
    if out.exists():
        raise FileExistsError(out)
    db=duckdb.connect()
    db.execute("set threads=3; set memory_limit='2800MB'")
    # PyArrow can decode the byte-stream-split integer columns of the original file.
    db.register('raw_panel',ds.dataset(master,format='parquet'))
    db.execute(f"""copy (
    select date,sid,asset,symbol,series,eligible,fund_hint,
    mom1_bp,mom5_bp,mom20_bp,mom60_bp,mom252_bp,vol20_bp,ma20_gap_bp,rvol20_x100,
    rsi14_x100,med20_kinr,delivery_bp,adv_share_bp,eq_median_bp,nifty_50_ret1_bp,
    nifty_500_ret1_bp,nifty_bank_ret1_bp,india_vix,n50_pe,n50_pb,n50_div_yield,
    repo_pct,inr_per_usd,promoter_bp,fii_bp,dii_bp,
    open_paise,high_paise,low_paise,close_paise,
    case when exit_5_date < date '{b}-01-01' then exit_5_date end as exit_5_date,
    case when exit_5_date < date '{b}-01-01' then y5_bp end as y5_bp
    from raw_panel where date>=date '{a}-01-01' and date<date '{b}-01-01'
    order by date,asset) to '{out.as_posix().replace("'","''")}' (format parquet, compression zstd,compression_level 6)""")
    print(name,out.stat().st_size,flush=True)
    db.close()
if __name__=='__main__':
    for part in sys.argv[2:] or BOUNDS:
        extract(sys.argv[1],part)

