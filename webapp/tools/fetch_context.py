"""Download public NSE P/E snapshots and index reports for an offline research rebuild."""
import sys,datetime,time,concurrent.futures
from pathlib import Path
from urllib.request import urlopen
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
def paths(day):
    d=datetime.date.fromisoformat(day)
    return ('indices/ind_close_all_'+d.strftime('%d%m%Y')+'.csv','equities/peDetail/PE_'+d.strftime('%d%m%y')+'.csv')
def fetch(path):
    with urlopen('https://archives.nseindia.com/content/'+path,timeout=10) as r:
        data=r.read(700000)
    if not data.startswith((b'Index Name,',b'SYMBOL,')):raise ValueError('Unexpected report header')
    return data
if __name__=='__main__':
    days=np.load(ROOT/'market_panel.npz')['days'].tolist()
    folder=Path(sys.argv[1]);folder.mkdir(exist_ok=True)
    ends=list({d[:7]:d for d in days}.values())
    files=[paths(d)[1] for d in ends]+[paths(d)[0] for d in days if d>'2026-10-26']
    def get(path):
        f=folder/Path(path).name
        if not f.exists():
            try:f.write_bytes(fetch(path))
            except Exception as e:print(path,e,flush=True)
            time.sleep(.35)
    with concurrent.futures.ThreadPoolExecutor(4) as p:list(p.map(get,reversed(files)))
