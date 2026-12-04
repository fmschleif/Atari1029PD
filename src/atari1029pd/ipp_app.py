"""Experimental PPD-free PDF/IPP bridge; mock unless explicitly enabled."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import uuid
from .cups_driver import ROOT, make_job, run_job, MAX_BYTES, interrupted
from .devices import discover, select_adapter


def job_main(argv=None):
    argv=sys.argv[1:] if argv is None else argv
    signal.signal(signal.SIGTERM,interrupted)
    signal.signal(signal.SIGINT,interrupted)
    state=Path(os.environ['ATARI1029PD_IPP_STATE'])
    # Serialize conversion and transmission, including the persistent failure gate.
    with (state/'jobs.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        folder=state/'jobs'/uuid.uuid4().hex
        folder.mkdir(parents=True)
        transmitting=False
        try:
            if (state/'failure.json').exists():
                raise ValueError('Previous transmission failed; inspect paper and clear the failure before submitting a NEW job')
            config=json.loads((state/'config.json').read_text())
            if len(argv)!=1:raise ValueError('Expected exactly one document')
            source=Path(argv[0])
            if source.stat().st_size>MAX_BYTES:raise ValueError('PDF exceeds 64 MiB')
            if os.environ.get('CONTENT_TYPE')!='application/pdf':raise ValueError('Prototype accepts PDF only')
            if os.environ.get('IPP_COPIES','1')!='1':raise ValueError('Only one copy per job')
            if os.environ.get('IPP_SIDES','one-sided')!='one-sided':raise ValueError('Duplex is not supported')
            if os.environ.get('IPP_NUMBER_UP','1')!='1':raise ValueError('Only one page per sheet')
            # Never silently ignore page selection or rotation.
            if os.environ.get('IPP_PAGE_RANGES'):raise ValueError('Export the desired PDF pages before submitting; page-ranges is not supported yet')
            if os.environ.get('IPP_ORIENTATION_REQUESTED','portrait') not in ('portrait','3'):
                raise ValueError('Export a portrait PDF; automatic rotation is not supported yet')
            media=os.environ.get('IPP_MEDIA','iso_a4_210x297mm')
            if media not in ('iso_a4_210x297mm','A4'):raise ValueError('Prototype supports A4 only')
            if os.environ.get('IPP_MEDIA_COL'):raise ValueError('media-col is not supported yet; submit with media=iso_a4_210x297mm')
            opts=dict(PageSize='A4',DocumentScale='Actual',RasterMode=config['raster'],ContentLayout='Page')
            document=make_job(source,opts,folder)
            (folder/'plan.json').write_text(json.dumps(document,indent=2)+'\n')
            transmitting=True
            # Write BEFORE touching SIO: survives cancellation or process termination.
            (state/'failure.json').write_text(json.dumps(dict(error='Transmission in progress or interrupted',transmission_started=True))+'\n')
            result=run_job(document,config['serial'],folder/'transport',mock=not config['execute'])
            if result:raise RuntimeError('Transmission failed; no automatic replay')
            (folder/'result.json').write_text(json.dumps(dict(result='completed',hardware=config['execute']))+'\n')
            (state/'failure.json').unlink()
            print('INFO: Atari1029PD '+('hardware' if config['execute'] else 'SIMULATED')+' job completed',file=sys.stderr)
            return 0
        except BaseException as exc:
            error=dict(error=str(exc) or type(exc).__name__,transmission_started=transmitting)
            (folder/'result.json').write_text(json.dumps(error)+'\n')
            if transmitting:(state/'failure.json').write_text(json.dumps(error)+'\n')
            print('ERROR: '+error['error'],file=sys.stderr)
            return 1


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute',action='store_true',help='Enable real USB/SIO printing; default is simulation')
    parser.add_argument('--serial',help='Select one Lotharek adapter')
    parser.add_argument('--port',type=int,default=8631)
    parser.add_argument('--state-dir',type=Path,help='Private spool, plans, previews and logs')
    parser.add_argument('--raster',choices=['Threshold','Dither'],default='Threshold')
    parser.add_argument('--clear-failure',action='store_true',help='After inspecting paper, clear the gate; never replays a job')
    args=parser.parse_args(argv)
    if not 1024<=args.port<=65535:parser.error('port must be 1024..65535')
    server=shutil.which('ippeveprinter')
    if not server:parser.error('Install cups-ipp-utils first')
    state=(args.state_dir or ROOT/'logs'/('ipp-hardware' if args.execute else 'ipp-mock')).resolve()
    state.mkdir(parents=True,exist_ok=True,mode=0o700)
    state.chmod(0o700)
    with (state/'server.lock').open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:parser.error('This state directory is already in use')
        if args.clear_failure:
            (state/'failure.json').unlink(missing_ok=True)
            print('Failure gate cleared; no job sent.');return 0
        serial=select_adapter(discover(),serial=args.serial).serial if args.execute else 'SIMULATED'
        (state/'config.json').write_text(json.dumps(dict(execute=args.execute,serial=serial,raster=args.raster))+'\n')
        spool=state/'spool';spool.mkdir(exist_ok=True)
        env=dict(os.environ,ATARI1029PD_IPP_STATE=str(state))
        command=[server,'-n','localhost','-p',str(args.port),'-r','off','--no-web-forms',
                 '-f','application/pdf','-M','Atari','-m','1029 experimental PDF bridge','-s','1',
                 '-d',str(spool),'-c',str(ROOT/'tools/ipp_job.py'),'Atari1029PD '+('USB' if args.execute else 'MOCK')]
        print(f"{'HARDWARE' if args.execute else 'SIMULATION'}: ipp://localhost:{args.port}/ipp/print\nLogs: {state}",flush=True)
        child=subprocess.Popen(command,env=env,start_new_session=True)
        def stop(signum,frame):
            if child.poll() is None:os.killpg(child.pid,signal.SIGTERM)
        old={sig:signal.signal(sig,stop) for sig in (signal.SIGINT,signal.SIGTERM)}
        try:return child.wait()
        finally:
            stop(None,None)
            child.wait()
            for sig,handler in old.items():signal.signal(sig,handler)


if __name__=='__main__':sys.exit(main())
