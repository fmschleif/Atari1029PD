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


def durable_json(path,value):
    """Publish the transmission gate before printing, including across restart."""
    temporary=path.with_name(path.name+'.tmp')
    with temporary.open('w') as stream:
        json.dump(value,stream);stream.write('\n');stream.flush();os.fsync(stream.fileno())
    temporary.replace(path)
    directory=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(directory)
    finally:os.close(directory)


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
            from .ipp_documents import validate_options,raster_job
            validate_options(os.environ)
            mime=os.environ.get('CONTENT_TYPE')
            if mime=='application/pdf':
                opts=dict(PageSize='A4',DocumentScale='Actual',RasterMode=config['raster'],ContentLayout=config.get('layout','Compact'))
                document=make_job(source,opts,folder,os.environ.get('IPP_PAGE_RANGES'))
            elif mime in ('image/pwg-raster','image/urf'):
                document=raster_job(source,config['raster'],folder,os.environ.get('IPP_PAGE_RANGES'),config.get('layout','Compact'))
            else:raise ValueError('Supported formats: PDF, PWG Raster, Apple Raster')
            (folder/'plan.json').write_text(json.dumps(document,indent=2)+'\n')
            transmitting=True
            # Write BEFORE touching SIO: survives cancellation or process termination.
            durable_json(state/'failure.json',dict(error='Transmission in progress or interrupted',transmission_started=True))
            from .ipp_cancel import CancellationMonitor
            monitor = CancellationMonitor(config['port'], os.environ['IPP_JOB_ID']) if 'IPP_JOB_ID' in os.environ else None
            if config['execute'] and monitor is None:
                raise RuntimeError('Missing IPP job identity; cannot monitor cancellation')
            result=run_job(document,config['serial'],folder/'transport',mock=not config['execute'],before_request=monitor)
            if result:raise RuntimeError('Transmission failed; no automatic replay')
            (folder/'result.json').write_text(json.dumps(dict(result='completed',hardware=config['execute']))+'\n')
            (state/'failure.json').unlink()
            print('INFO: Atari1029PD '+('hardware' if config['execute'] else 'SIMULATED')+' job completed',file=sys.stderr)
            return 0
        except BaseException as exc:
            error=dict(error=str(exc) or type(exc).__name__,transmission_started=transmitting)
            (folder/'result.json').write_text(json.dumps(error)+'\n')
            if transmitting:durable_json(state/'failure.json',error)
            print('ERROR: '+error['error'],file=sys.stderr)
            return 1


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute',action='store_true',help='Enable real USB/SIO printing; default is simulation')
    parser.add_argument('--server',help='Optional ippeveprinter executable (CUPS 2 or libcups 3 tools)')
    parser.add_argument('--serial',help='Select one Lotharek adapter')
    parser.add_argument('--port',type=int,default=8631)
    parser.add_argument('--state-dir',type=Path,help='Private spool, plans, previews and logs')
    parser.add_argument('--layout',choices=['Compact','Page'],default='Compact',help='Stop after last ink (default), or advance full A4 page')
    parser.add_argument('--raster',choices=['Threshold','Dither'],default='Threshold')
    parser.add_argument('--clear-failure',action='store_true',help='After inspecting paper, clear the gate; never replays a job')
    args=parser.parse_args(argv)
    if not 1024<=args.port<=65535:parser.error('port must be 1024..65535')
    server=shutil.which(args.server or 'ippeveprinter')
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
        # A pinned adapter need not be connected at boot. run_job verifies it
        # again before opening USB; do not make IPP availability depend on it.
        serial=(args.serial or select_adapter(discover()).serial) if args.execute else 'SIMULATED'
        (state/'config.json').write_text(json.dumps(dict(execute=args.execute,serial=serial,raster=args.raster,layout=args.layout,port=args.port))+'\n')
        spool=state/'spool';spool.mkdir(exist_ok=True)
        keys=state/'keys';keys.mkdir(exist_ok=True,mode=0o700)
        env=dict(os.environ,ATARI1029PD_IPP_STATE=str(state))
        command=[server,'-K',str(keys),'-n','localhost','-p',str(args.port),'-r','off','--no-web-forms',
                 '-a',str(ROOT/'config/ipp-printer.conf'),
                 '-d',str(spool),'-c',str(ROOT/'tools/ipp_job.py'),'Atari1029PD '+('USB' if args.execute else 'MOCK')]
        print(f"{'HARDWARE' if args.execute else 'SIMULATION'}: ipp://localhost:{args.port}/ipp/print\nLogs: {state}",flush=True)
        child=subprocess.Popen(command,env=env,start_new_session=True)
        def stop(signum,frame):
            if child.poll() is None:
                try:os.killpg(child.pid,signal.SIGTERM)
                except ProcessLookupError:pass
        old={sig:signal.signal(sig,stop) for sig in (signal.SIGINT,signal.SIGTERM)}
        try:return child.wait()
        finally:
            stop(None,None)
            try:child.wait(timeout=15)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid,signal.SIGKILL);child.wait()
            for sig,handler in old.items():signal.signal(sig,handler)


if __name__=='__main__':sys.exit(main())
