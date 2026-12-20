"""Optional offline training. Run with --help to see modes."""
import argparse,sys,subprocess,tempfile
from pathlib import Path
tools=Path(__file__).resolve().parent
p=argparse.ArgumentParser(description='Fit rolling V3 models. Stop the web server first.')
p.add_argument('--latest',action='store_true',help='Fit an additional fold from newer locally imported closes')
args=p.parse_args()
with tempfile.TemporaryDirectory() as tmp:
    sample=Path(tmp)/'sample.npz'
    flags=['--latest'] if args.latest else []
    def run(name,*params):
        subprocess.run([sys.executable,str(tools/name),*params],check=True)
    run('sample.py',sample,*flags)
    run('train.py',sample,tmp,*flags)
    run('fit_peers.py',sample,*flags)
    run('fit_sessions.py',sample,*flags)
    if not args.latest:
        run('check_sessions.py',sample)
        run('check_events.py',sample)
        run('check_peers.py',sample)
        run('fold_report.py',tmp)
        run('skew_check.py',sample,tmp)
        run('evaluate_prices.py')
