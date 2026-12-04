#!/usr/bin/python3
"""Install the independent local IPP service; no existing CUPS queue is modified."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from atari1029pd.devices import discover,select_adapter
PREFIX=Path('/opt/Atari1029PD-IPP')
UNIT='atari1029pd-ipp.service'


def stage(destination,execute=False,serial=None,port=8631,raster="Threshold",layout="Compact"):
    destination=Path(destination)
    if destination.exists() and any(destination.iterdir()):raise ValueError('Staging directory must be empty')
    if execute and (not serial or not re.fullmatch(r'[A-Za-z0-9_-]+',serial)):raise ValueError('Hardware mode requires an adapter serial')
    if not 1024<=port<=65535:raise ValueError('Invalid port')
    if raster not in ('Threshold','Dither'):raise ValueError('Invalid raster mode')
    if layout not in ('Compact','Page'):raise ValueError('Invalid layout')
    runtime=destination/str(PREFIX).lstrip('/')
    shutil.copytree(ROOT/'src',runtime/'src',ignore=shutil.ignore_patterns('__pycache__'))
    for name in ('config/ipp-printer.conf','tools/ipp_job.py','tools/printer_app.py','build/lotharek-switch'):
        target=runtime/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,target)
    unit=destination/'etc/systemd/system'/UNIT;unit.parent.mkdir(parents=True)
    flags=f' --execute --serial {serial}' if execute else ''
    unit.write_text(f'''[Unit]
Description=Atari 1029 local IPP Printer Application
Wants=avahi-daemon.service
After=avahi-daemon.service

[Service]
Type=simple
User=lp
Group=lp
UMask=0077
StateDirectory=atari1029pd-ipp
StateDirectoryMode=0700
ExecStart=/usr/bin/python3 {PREFIX}/tools/printer_app.py --state-dir /var/lib/atari1029pd-ipp --port {port} --raster {raster} --layout {layout}{flags}
Restart=no
KillMode=control-group
TimeoutStopSec=15
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ProtectHome=yes
ReadWritePaths=/var/lib/atari1029pd-ipp /run/lock/atari1029pd

[Install]
WantedBy=multi-user.target
''')
    tmp=destination/'etc/tmpfiles.d/atari1029pd-ipp.conf';tmp.parent.mkdir(parents=True)
    tmp.write_text('d /run/lock/atari1029pd 2770 root lp -\n')
    if execute:
        rule=destination/'etc/udev/rules.d/70-atari1029pd-ipp.rules';rule.parent.mkdir(parents=True)
        rule.write_text('# Managed by Atari1029PD IPP; exact adapter only\n'+
            f'SUBSYSTEM=="usb", ATTR{{idVendor}}=="0403", ATTR{{idProduct}}=="6001", ATTR{{serial}}=="{serial}", GROUP="lp", MODE="0660", TAG+="uaccess"\n'+
            f'SUBSYSTEM=="tty", ATTRS{{idVendor}}=="0403", ATTRS{{idProduct}}=="6001", ATTRS{{serial}}=="{serial}", GROUP="lp", MODE="0660", TAG+="uaccess"\n')
    for node in destination.rglob('*'):
        node.chmod(0o755 if node.is_dir() or node.name in ('lotharek-switch','ipp_job.py','printer_app.py') else 0o644)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    actions=p.add_mutually_exclusive_group(required=True)
    actions.add_argument('--stage',type=Path,help='Generate files only, no service or USB operations')
    actions.add_argument('--install',action='store_true',help='Install and start independent service (sudo)')
    actions.add_argument('--uninstall',action='store_true',help='Remove inactive service/runtime, retaining logs (sudo)')
    p.add_argument('--execute',action='store_true',help='Enable real printing; installed service defaults to mock')
    p.add_argument('--serial');p.add_argument('--port',type=int,default=8631)
    p.add_argument('--layout',choices=['Compact','Page'],default='Compact')
    p.add_argument('--raster',choices=['Threshold','Dither'],default='Threshold')
    a=p.parse_args()
    if a.uninstall:
        if os.geteuid()!=0:raise ValueError('Use sudo for --uninstall')
        if subprocess.run(['systemctl','is-active','--quiet',UNIT]).returncode==0:
            raise ValueError('Finish/cancel jobs, inspect paper and stop the IPP service first')
        subprocess.run(['systemctl','disable',UNIT],check=True)
        for name in ('/etc/systemd/system/'+UNIT,'/etc/tmpfiles.d/atari1029pd-ipp.conf','/etc/udev/rules.d/70-atari1029pd-ipp.rules'):
            Path(name).unlink(missing_ok=True)
        if PREFIX.exists():shutil.rmtree(PREFIX)
        subprocess.run(['systemctl','daemon-reload'],check=True)
        subprocess.run(['udevadm','control','--reload-rules'],check=True)
        print('IPP service removed. State/logs, shared locks and all CUPS queues retained.')
        return
    serial=a.serial
    if a.execute and not serial:serial=select_adapter(discover()).serial
    if not (ROOT/'build/lotharek-switch').exists():raise ValueError('Run make first')
    if a.stage:stage(a.stage,a.execute,serial,a.port,a.raster,a.layout);print('Staged; no service changed or print submitted.');return
    if os.geteuid()!=0:raise ValueError('Use sudo for --install')
    for name in ('ippeveprinter','ipptool','systemctl','systemd-tmpfiles','udevadm','pdfinfo','pdftoppm'):
        if not shutil.which(name):raise ValueError('Missing command: '+name)
    subprocess.run(['/usr/bin/python3','-c','import PIL,serial; import ctypes; ctypes.CDLL(__import__("ctypes.util",fromlist=["find_library"]).find_library("cups3") or __import__("ctypes.util",fromlist=["find_library"]).find_library("cups"))'],check=True)
    # Do not stop or overwrite a running service; its document could be printing.
    active=subprocess.run(['systemctl','is-active','--quiet',UNIT])
    if active.returncode==0:raise ValueError('Stop the IPP service after finishing its jobs before updating')
    if shutil.which('lpstat'):
        queued=subprocess.run(['lpstat','-o','Atari1029-IPP'],capture_output=True,text=True)
        if queued.stdout.strip():raise ValueError('Atari1029-IPP has pending jobs; inspect/cancel them before installing')
    if Path('/var/lib/atari1029pd-ipp/failure.json').exists():raise ValueError('Unresolved transmission failure: inspect paper and clear it before updating')
    with tempfile.TemporaryDirectory(prefix='atari1029-ipp-install-') as td:
        payload=Path(td)/'root';stage(payload,a.execute,serial,a.port,a.raster,a.layout)
        for source in payload.rglob('*'):
            if not source.is_file():continue
            target=Path('/')/source.relative_to(payload);target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(source,target);target.chmod(source.stat().st_mode & 0o777);os.chown(target,0,0)
    subprocess.run(['systemd-tmpfiles','--create','/etc/tmpfiles.d/atari1029pd-ipp.conf'],check=True)
    if a.execute:subprocess.run(['udevadm','control','--reload-rules'],check=True)
    subprocess.run(['systemctl','daemon-reload'],check=True)
    subprocess.run(['systemctl','enable','--now',UNIT],check=True)
    print('Installed '+('HARDWARE' if a.execute else 'SIMULATED')+f' IPP service on localhost:{a.port}.')
    print('No job submitted; existing CUPS queues unchanged. Hardware mode: reconnect adapter for udev rights.')

if __name__=='__main__':
    try:main()
    except (ValueError,RuntimeError,OSError,subprocess.CalledProcessError) as exc:print('ERROR: '+str(exc),file=sys.stderr);sys.exit(1)
