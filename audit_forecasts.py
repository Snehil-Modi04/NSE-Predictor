"""Summarise or reproduce the forecast comparison without touching the frozen ranker."""
import argparse,json,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent
APP=ROOT/'webapp'

def weighted(rows,key):
    n=sum(v['n'] for v in rows)
    return sum(v['n']*v[key] for v in rows)/n

def check():
    folds=json.loads((APP/'model.json').read_text())['folds']
    for name in ['path_models','session_models','world_models','expert_models','stack']:
        data=json.loads((APP/(name+'.json')).read_text())
        if set(data)!=set(folds):raise ValueError('Inconsistent deployments in '+name)
        for day,model in data.items():
            rows=model.values() if name=='stack' else model if isinstance(model,list) else [model]
            for row in rows:
                if row['through']>=day:raise ValueError('Unsettled outcomes in '+name)
    return folds

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--replay',action='store_true',help='Recompute the bundled audit, overwriting webapp/core_audit.json')
    args=p.parse_args()
    dates=check()
    if args.replay:
        if dates[-1]!='2026-12-18':
            raise SystemExit('Replay requires the bundled model dates and market panel.')
        with tempfile.TemporaryDirectory() as tmp:
            for program in ['sample.py','check_core.py']:
                subprocess.run([sys.executable,str(APP/'tools'/program),str(Path(tmp)/'sample.npz')],check=True)
    report=json.loads((APP/'core_audit.json').read_text())
    print('Bundled historical comparison. The latest deployment has no subsequent results in this snapshot.')
    print(f'{"Group":12} {"Model":10} {"Outcomes":>9} {"Direction":>10} {"Arrows":>9} {"Exact":>9} {"Flat/down":>10} {"Brier":>9}')
    for key,group in report.items():
        pairs=[(model,x) for model,x in group.items() if isinstance(x,list)]
        if any(not row for _,rows in pairs for row in rows):continue
        counts=[[r['n'] for r in x] for _,x in pairs]
        if any(x!=counts[0] for x in counts):raise ValueError('Unmatched observations')
        for model,x in pairs:
            metrics=[weighted(x,k) for k in ['hit','binaryArrow','exactArrow','baseline','brier']]
            print(f'{key:12} {model:10} {sum(counts[0]):9,d} {metrics[0]:9.2f}% {metrics[1]:8.2f}% {metrics[2]:8.2f}% {metrics[3]:9.2f}% {metrics[4]:9.5f}')
    print('Flat/down is the binary arrow benchmark. Each stock and horizon counts once per origin.')
if __name__=='__main__':main()
