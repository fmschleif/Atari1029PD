#!/usr/bin/python3
"""Install Atari1029PD for CUPS 2 on Debian/Ubuntu, or stage files without root."""
import argparse
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PREFIX = Path('/opt/Atari1029PD')
RULE = Path('/etc/udev/rules.d/70-atari1029pd.rules')
MARKER = '# Managed by Atari1029PD'
sys.path.insert(0, str(ROOT / 'src'))
from atari1029pd.devices import discover, select_adapter


def run(*args):
    subprocess.run(args, check=True)


def adapter_serial(value):
    if value is None:
        value = select_adapter(discover()).serial
    if not re.fullmatch(r'[A-Za-z0-9_-]+', value):
        raise ValueError('Invalid adapter serial number')
    return value


def desktop_user(value):
    value = value or os.environ.get('SUDO_USER') or pwd.getpwuid(os.getuid()).pw_name
    user = pwd.getpwnam(value)
    if user.pw_uid == 0:
        raise ValueError('Use --desktop-user with your regular Linux account')
    if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_-]*\$?', user.pw_name):
        raise ValueError('Account name cannot be represented in the generated ACL rules')
    return user.pw_name


def stage_files(destination, serial, user):
    """Build the complete file payload without USB, sudo, CUPS or udev operations."""
    destination = Path(destination)
    if destination.exists() and any(destination.iterdir()):
        raise ValueError('Staging directory must be empty')
    prefix = destination / str(PREFIX).lstrip('/')
    prefix.mkdir(parents=True, exist_ok=True)
    shutil.copytree(ROOT/'src', prefix/'src', ignore=shutil.ignore_patterns('__pycache__'))
    (prefix/'build').mkdir()
    shutil.copyfile(ROOT/'build/lotharek-switch', prefix/'build/lotharek-switch')
    files = {
        '/usr/lib/cups/backend/atari1029': ROOT/'cups/atari1029',
        '/usr/lib/cups/filter/atari1029pd-filter': ROOT/'cups/atari1029pd-filter',
        '/usr/share/ppd/atari/Atari1029.ppd': ROOT/'cups/Atari1029.ppd',
    }
    for name, source in files.items():
        target = destination/name.lstrip('/')
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    rule = destination/str(RULE).lstrip('/')
    rule.parent.mkdir(parents=True, exist_ok=True)
    rule.write_text(MARKER+'; must precede 73-seat-late.rules\n'+
        f'SUBSYSTEM=="usb", ATTR{{idVendor}}=="0403", ATTR{{idProduct}}=="6001", ATTR{{serial}}=="{serial}", GROUP="lp", MODE="0660", TAG+="uaccess"\n'+
        f'SUBSYSTEM=="tty", ATTRS{{idVendor}}=="0403", ATTRS{{idProduct}}=="6001", ATTRS{{serial}}=="{serial}", GROUP="lp", MODE="0660", TAG+="uaccess"\n')
    tmpfiles = destination/'etc/tmpfiles.d/atari1029pd.conf'
    tmpfiles.parent.mkdir(parents=True, exist_ok=True)
    tmpfiles.write_text('d /run/lock/atari1029pd 2770 root lp -\n'+
        f'a+ /run/lock/atari1029pd - - - - u:{user}:rwx,d:u:{user}:rwx,d:u::rwx,d:g::rwx,d:o::---,d:m::rwx\n')
    executable = {'/usr/lib/cups/backend/atari1029', '/usr/lib/cups/filter/atari1029pd-filter',
                  '/opt/Atari1029PD/build/lotharek-switch'}
    for node in destination.rglob('*'):
        name = '/'+str(node.relative_to(destination))
        node.chmod(0o755 if node.is_dir() or name in executable else 0o644)


def check_requirements():
    for name in ['lpadmin', 'lpstat', 'udevadm', 'setfacl', 'pdftoppm', 'pdfinfo',
                 'cupstestppd', 'systemctl', 'runuser', 'lpoptions']:
        if not shutil.which(name):
            raise RuntimeError('Missing command: '+name+'; see docs/INSTALL.md')
    run('/usr/bin/python3', '-c', 'import PIL,serial')
    # Fail before changing system files if the PPD itself is invalid.
    run('cupstestppd', '-I', 'filters', str(ROOT/'cups/Atari1029.ppd'))


def install(serial, user):
    check_requirements()
    # Never re-enable a partially printed job while updating the driver.
    jobs = subprocess.run(['lpstat', '-o', 'Atari1029'], capture_output=True, text=True)
    if jobs.stdout.strip():
        raise RuntimeError('Atari1029 has pending jobs. Inspect/cancel them before installing an update.')
    previous = None
    state_file = PREFIX/'install-state.json'
    if state_file.exists():
        previous = json.loads(state_file.read_text()).get('previous_udev_rule')
    elif RULE.exists():
        previous = RULE.read_text()
    with tempfile.TemporaryDirectory(prefix='atari1029-install-') as td:
        payload = Path(td)/'root'
        stage_files(payload, serial, user)
        for source in payload.rglob('*'):
            if not source.is_file():
                continue
            target = Path('/')/source.relative_to(payload)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
            target.chmod(source.stat().st_mode & 0o777)
            os.chown(target, 0, 0)
    # Directories and Python code must be readable by the unprivileged CUPS user.
    for node in [PREFIX, *PREFIX.rglob('*')]:
        os.chown(node, 0, 0)
        if node.is_dir():node.chmod(0o755)
    state_file.write_text(json.dumps(dict(serial=serial,desktop_user=user,
                                        previous_udev_rule=previous), indent=2)+'\n')
    state_file.chmod(0o600)
    run('cupstestppd', '/usr/share/ppd/atari/Atari1029.ppd')
    run('install', '-d', '-o', 'root', '-g', 'lp', '-m', '2770',
        '/var/log/atari1029pd', '/var/lock/atari1029pd')
    for directory in ['/var/log/atari1029pd', '/var/lock/atari1029pd']:
        run('setfacl', '-m', f'u:{user}:rwx,d:u:{user}:rwx,d:u::rwx,d:g::rwx,d:o::---,d:m::rwx', directory)
    run('udevadm', 'control', '--reload-rules')
    run('systemctl', 'start', 'cups')
    run('lpadmin', '-p', 'Atari1029', '-E', '-v', 'atari1029:/'+serial,
        '-P', '/usr/share/ppd/atari/Atari1029.ppd',
        '-o', 'printer-is-shared=false', '-o', 'printer-error-policy=stop-printer',
        '-o', 'PageSize=A4', '-o', 'RasterMode=Threshold', '-o', 'ContentLayout=Page',
        '-o', 'DocumentScale=Actual',
        '-o', 'job-sheets-default=none,none')
    run('runuser', '-u', user, '--', 'lpoptions', '-p', 'Atari1029',
        '-o', 'pdftopdfAutoRotate=false', '-o', 'orientation-requested=3')
    print('Installed. Unplug/reconnect USB, then: lpstat -p Atari1029 -v')
    print('No print job was submitted. Test: lp -d Atari1029 -o page-ranges=1 examples/pdf-test.pdf')


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--install', action='store_true', help='Install system files and create the queue (sudo)')
    mode.add_argument('--stage', type=Path, help='Generate the file payload in an empty directory; no system changes')
    p.add_argument('--serial', help='Adapter serial; otherwise auto-detect exactly one matching Lotharek')
    p.add_argument('--desktop-user', help='Regular account; defaults to SUDO_USER or the current user')
    args = p.parse_args(argv)
    serial, user = adapter_serial(args.serial), desktop_user(args.desktop_user)
    print(f'Atari1029PD: adapter={serial}, desktop user={user}, queue=Atari1029')
    if not (ROOT/'build/lotharek-switch').is_file():
        raise RuntimeError('Build the mode switch first: make')
    if args.stage:
        stage_files(args.stage, serial, user)
        print('Staged files:', args.stage)
    elif args.install:
        if os.geteuid()!=0:raise ValueError('Use sudo for --install')
        install(serial, user)
    else:
        print('Plan: /opt/Atari1029PD; CUPS backend/filter/PPD; serial-specific USB rules;')
        print('/var/log/atari1029pd; shared process lock; local Atari1029 queue. No test print.')
        print('Install: sudo /usr/bin/python3 tools/install_cups.py --install')
    return 0


if __name__ == '__main__':
    try:sys.exit(main())
    except (OSError,ValueError,RuntimeError,KeyError,subprocess.CalledProcessError) as exc:
        print('ERROR:',exc,file=sys.stderr);sys.exit(1)
