# Installation and removal

## Supported setup

- Linux, a local CUPS 2 installation, Python 3.10 or later, and systemd/udev.
- Atari 1029 printer with paper and ribbon.
- Lotharek **10502PC/SIO2PC-USB**, FTDI USB ID `0403:6001`, product string `10502PC/SIO2PC-USB`.
- Direct SIO connection between this adapter and the printer. Turn devices off before changing SIO wiring. Do not connect a powered Atari computer or another SIO host at the same time.

Ubuntu 24.04 is hardware-tested. The commands below target Debian/Ubuntu layouts, including `/usr/lib/cups`. They do not install packages from third-party Python indexes. Generic USB serial adapters and devices operating only in SIO2PC peripheral mode are not interchangeable with the required PC-host-capable adapter.

## 1. Dependencies

```sh
sudo apt update
sudo apt install git build-essential pkg-config libftdi1-2 libusb-1.0-0-dev \
  python3-pil python3-serial poppler-utils cups cups-client cups-filters \
  cups-filters-core-drivers acl
```

The source includes a libftdi header with its license. It links to the installed `libftdi1.so.2` and libusb. Compile on the target computer; no prebuilt binary is distributed.

## 2. Download, build, check

```sh
git clone https://github.com/fmschleif/Atari1029PD.git
cd Atari1029PD
make check PYTHON=/usr/bin/python3
/usr/bin/python3 tools/test_cups_pipeline.py
./atari1029pd devices
```

The tests do not access the printer. `devices` only reads sysfs. It should report exactly one matching adapter. Note its serial if several devices are connected.

## 3. Install CUPS integration

```sh
sudo /usr/bin/python3 tools/install_cups.py --install
```

Run from your regular account through `sudo`. `SUDO_USER` identifies the account whose print defaults and log permissions are configured. For an explicit account/adapter:

```sh
sudo /usr/bin/python3 tools/install_cups.py --install \
  --desktop-user YOUR_USER --serial YOUR_ADAPTER_SERIAL
```

The installer creates:

| Location | Purpose |
| --- | --- |
| `/opt/Atari1029PD` | Root-owned Python runtime, mode switch and install state |
| `/usr/lib/cups/filter/atari1029pd-filter` | PDF-to-printer-data filter |
| `/usr/lib/cups/backend/atari1029` | SIO transport backend, run as the CUPS user |
| `/usr/share/ppd/atari/Atari1029.ppd` | CUPS 2 printer description |
| `/etc/udev/rules.d/70-atari1029pd.rules` | Access for the selected serial, group `lp` and local-session uaccess |
| `/etc/tmpfiles.d/atari1029pd.conf` | Shared-lock permissions after reboot |
| `/var/lock/atari1029pd` | Lock shared by CLI and CUPS |
| `/var/log/atari1029pd` | Per-job transport logs |

It starts CUPS and creates/enables the **Atari1029** queue, without network sharing or a test print. It does not change the default printer. A previous USB rule is saved in root-only install state for removal. CLI and CUPS share a lock; unrelated SIO software does not use this lock and should be closed.

The adapter is switched to PC-host mode before each hardware job. No EEPROM is written. USB reconnection returns it to its original power-up mode.

## 4. Reconnect USB and print

Unplug the adapter's USB plug and reconnect it. This applies the new device permissions. Then:

```sh
lpstat -p Atari1029 -v
./atari1029pd status --execute
lp -d Atari1029 -o page-ranges=1 examples/pdf-test.pdf
```

Expected status: `00001429`. The status command sends no print payload, but resets printer formatting state; do not run it during a different print job.

Choose Atari1029 in GIMP or another application's print dialog. Use one copy and portrait for the first test. CUPS may show a warning that PPD drivers are deprecated; this project targets the currently installed CUPS 2 interface.

## Update

Inspect pending jobs before updating:

```sh
lpstat -o Atari1029
```

If a job failed or was partly printed, inspect the paper and deliberately cancel that job first. Do not re-enable a failed job expecting resume from the failure point.

```sh
git pull --ff-only
make check PYTHON=/usr/bin/python3
sudo /usr/bin/python3 tools/install_cups.py --install
```

Updating the checkout does not update `/opt` by itself. The installer refuses an update while jobs are pending. It preserves print logs and the original saved USB rule. Reconnect USB if the adapter or USB rule changed. The printer queue is not renamed, and an existing unrelated queue named Atari1029 should be renamed before installing this project.

## Remove

Inspect/cancel Atari1029 jobs first. Then:

```sh
sudo /usr/bin/python3 tools/uninstall_cups.py --uninstall
```

Without `--uninstall`, it only shows the removal plan. It removes this queue, runtime, backend, filter, PPD and tmpfiles rule; restores the saved previous USB rule, if any; and keeps job logs and the shared lock directory. It does not remove other printers or shared system packages. Reconnect USB afterward.

For manual removal when installation state is unavailable: remove the queue with `sudo lpadmin -x Atari1029`, then inspect the locations in the table before deleting them. Restore any prior USB rule, reload udev with `sudo udevadm control --reload-rules`, and reconnect USB. Keep `/var/log/atari1029pd` until diagnosis is complete.

## Troubleshooting

- **No adapter / multiple adapters:** `./atari1029pd devices`; specify `--serial` when installing. Only the matching Lotharek product is selected automatically.
- **USB open failed or tty permission denied:** reconnect USB after installation. Check `getfacl /dev/ttyUSB*` and the matching `/dev/bus/usb/…` node. The generated `70-` rule must precede `73-seat-late.rules`. The driver waits briefly for tty permissions after mode switching.
- **Queue stopped:** read the latest `/var/log/atari1029pd/*/summary.json`. CUPS can also report filter errors in `journalctl -u cups -n 80 --no-pager` and `/var/log/cups/error_log`.
- **Partly printed:** identify the job with `lpstat -o Atari1029`, cancel it using `cancel Atari1029-JOBNUMBER`, inspect/realign paper, then `cupsenable Atari1029`. Submit a new job deliberately. No automatic replay is performed by the backend.
- **Rotation:** `lpoptions -p Atari1029 -o pdftopdfAutoRotate=false -o orientation-requested=3`; reopen the application print dialog and check portrait there too.
- **Color preview:** application previews precede monochrome conversion. This does not mean the driver will send color data.
- **Huge margins / long feed:** use `ContentLayout=Compact`. `ContentLayout=Page` intentionally preserves PDF margins and advances to an approximate page boundary.

## Staging without root or hardware

A complete filesystem payload can be generated without installing anything:

```sh
/usr/bin/python3 tools/install_cups.py --stage /tmp/atari1029-stage --serial TEST123
```

The destination must be empty. This validates generated paths and permissions, not a live system installation. There is no printer access, queue creation, udev reload or CUPS service change in staging mode.
