"""Optional per-user macOS updater for Closebook. Use the project's virtual environment."""
from pathlib import Path
import argparse,os,plistlib,subprocess,sys
LABEL='local.nseranker.closebook'
HOME=Path.home()
ROOT=Path(__file__).resolve().parents[2]
PLIST=HOME/'Library'/'LaunchAgents'/(LABEL+'.plist')

def configuration():
    log=HOME/'Library'/'Logs'/'Closebook.log'
    # The Python process checks exchange time in IST, even if the Mac changes time zones.
    environment={'PATH':'/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin','PYTHONUNBUFFERED':'1'}
    if os.getenv('CLOSEBOOK_DB'):
        environment['CLOSEBOOK_DB']=str(Path(os.environ['CLOSEBOOK_DB']).absolute())
    return dict(Label=LABEL,ProgramArguments=[sys.executable,str(ROOT/'webapp/app.py'),'--update-only'],
        RunAtLoad=True,StartInterval=1800,WorkingDirectory=str(ROOT),
        StandardOutPath=str(log),StandardErrorPath=str(log),EnvironmentVariables=environment)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['install','remove','status','preview'])
    action=parser.parse_args().action
    cfg=configuration()
    if action=='preview':
        print(plistlib.dumps(cfg).decode())
        return
    if sys.platform!='darwin':raise SystemExit('Requires macOS.')
    domain='gui/'+str(os.getuid())
    service=domain+'/'+LABEL
    def ctl(*args,**kw):return subprocess.run(['/bin/launchctl',*args],**kw)
    if action=='status':
        raise SystemExit(ctl('print',service).returncode)
    if action=='install':
        if sys.prefix==sys.base_prefix:
            raise SystemExit('Activate the project virtual environment first.')
        subprocess.run(cfg['ProgramArguments']+['--offline'],cwd=ROOT,check=True)
    if PLIST.exists():
        previous=plistlib.loads(PLIST.read_bytes())
        if previous.get('Label')!=LABEL:raise SystemExit('Unexpected existing LaunchAgent. Left unchanged.')
        if ctl('print',service,capture_output=True).returncode==0:ctl('bootout',service,check=True)
        PLIST.unlink()
    if action=='remove':
        print('Scheduler removed. Your saved data is unchanged.')
        return
    PLIST.parent.mkdir(parents=True,exist_ok=True)
    Path(cfg['StandardOutPath']).parent.mkdir(parents=True,exist_ok=True)
    PLIST.write_bytes(plistlib.dumps(cfg))
    PLIST.chmod(0o600)
    ctl('bootstrap',domain,str(PLIST),check=True)
    print('Scheduled every 30 minutes. Log:',cfg['StandardOutPath'])
if __name__=='__main__':main()
