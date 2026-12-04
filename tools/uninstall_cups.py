#!/usr/bin/python3
"""Remove the Atari1029PD CUPS integration; preserve print logs."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

PREFIX=Path('/opt/Atari1029PD')
FILES=['/usr/lib/cups/backend/atari1029','/usr/lib/cups/filter/atari1029pd-filter',
       '/usr/share/ppd/atari/Atari1029.ppd','/etc/tmpfiles.d/atari1029pd.conf']
RULE=Path('/etc/udev/rules.d/70-atari1029pd.rules')


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--uninstall',action='store_true',help='Apply the removal (sudo); otherwise show the plan')
    args=p.parse_args(argv)
    print('Remove queue Atari1029, its backend/filter/PPD, /opt/Atari1029PD,')
    print('USB rule and tmpfiles rule. Restore a saved previous USB rule, if any.')
    print('Keep /var/log/atari1029pd and the shared lock directory.')
    if not args.uninstall:return 0
    if os.geteuid()!=0:raise ValueError('Use sudo for --uninstall')
    state_file=PREFIX/'install-state.json'
    if not state_file.exists():raise ValueError('Installation state missing; use the manual instructions in docs/INSTALL.md')
    state=json.loads(state_file.read_text())
    if RULE.exists() and not RULE.read_text().startswith('# Managed by Atari1029PD'):
        raise ValueError('USB rule changed outside the installer; inspect it before removing files')
    jobs=subprocess.run(['lpstat','-o','Atari1029'],capture_output=True,text=True)
    if jobs.stdout.strip():raise ValueError('Inspect/cancel pending Atari1029 jobs first')
    queues=subprocess.run(['lpstat','-p','Atari1029'],capture_output=True,text=True)
    if queues.returncode==0:subprocess.run(['lpadmin','-x','Atari1029'],check=True)
    # Remove this driver's user-level defaults only, not the user's other printers.
    subprocess.run(['runuser','-u',state['desktop_user'],'--','lpoptions','-x','Atari1029'],check=False)
    if RULE.exists():
        if not RULE.read_text().startswith('# Managed by Atari1029PD'):
            raise ValueError('USB rule changed outside the installer; inspect it before removing files')
        previous=state.get('previous_udev_rule')
        if previous is None:RULE.unlink()
        else:RULE.write_text(previous)
    for name in FILES:Path(name).unlink(missing_ok=True)
    shutil.rmtree(PREFIX)
    subprocess.run(['udevadm','control','--reload-rules'],check=True)
    print('Removed. Reconnect USB. Print logs were preserved.')
    return 0


if __name__=='__main__':
    try:sys.exit(main())
    except (OSError,ValueError,KeyError,subprocess.CalledProcessError) as exc:
        print('ERROR:',exc,file=sys.stderr);sys.exit(1)
