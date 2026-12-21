"""Optional offline training. Run with --help to see modes."""
import argparse,sys,subprocess,tempfile
from pathlib import Path
tools=Path(__file__).resolve().parent
p=argparse.ArgumentParser(description='Fit rolling forecast models. Stop the web server first.')
p.add_argument('--latest',action='store_true',help='Fit an additional fold from newer locally imported closes')
args=p.parse_args()
sys.path.insert(0,str(tools.parent))
import app,sqlite3
from forecast_core.holdout import window,COUNT
from contextlib import closing
if app.DB.exists():
    with closing(sqlite3.connect(app.DB)) as db:
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='sessions'").fetchone():
            dates=window(app.calendar(db))
            if dates and len(dates)<COUNT+3:
                raise SystemExit('Prospective evaluation in progress. Keep this checkout frozen and train in a separate copy.')
with tempfile.TemporaryDirectory() as tmp:
    sample=Path(tmp)/'sample.npz'
    flags=['--latest'] if args.latest else []
    def run(name,*params):
        subprocess.run([sys.executable,str(tools/name),*params],check=True)
    run('sample.py',sample,*flags)
    run('train.py',sample,tmp,*flags)
    run('fit_peers.py',sample,*flags)
    run('fit_sessions.py',sample,*flags)
    run('fit_path.py',sample,*flags)
    run('fit_experts.py',sample,*flags)
    run('check_core.py',sample,'--fit',*flags)
    if not args.latest:
        run('check_path.py',sample)
        run('check_sessions.py',sample)
        run('check_events.py',sample)
        run('check_peers.py',sample)
        run('fold_report.py',tmp)
        run('skew_check.py',sample,tmp)
        run('evaluate_prices.py')
