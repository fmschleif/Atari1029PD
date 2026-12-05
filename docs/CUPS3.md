# Local IPP Printer Application

Atari1029PD exposes the Atari 1029 through a local, PPD-free IPP service. Desktop
printing uses standard PWG Raster or Apple Raster, then the existing raster
encoder and SIO transport. The service works with CUPS 2 tooling and with the
libcups 3 tools; replacing the installed CUPS scheduler is not required.
The existing `Atari1029` CUPS 2 queue remains independent.

## Install the service

Debian/Ubuntu prerequisites, in addition to the normal project dependencies:

```sh
sudo apt install cups-ipp-utils cups-client cups-filters avahi-daemon
make
```

Finish current jobs and stop any foreground `printer_app.py` session first.
Install a service that defaults to **simulation**:

```sh
sudo /usr/bin/python3 tools/install_ipp.py --install
```

For actual printing, use this command instead:

```sh
sudo /usr/bin/python3 tools/install_ipp.py --install --execute
```

The hardware installation selects exactly one Lotharek adapter, or accepts
`--serial YOUR_SERIAL`. Reconnect USB after installation so udev applies the
new permissions. The 1029 must be directly connected to this adapter; no other
SIO host or competing printer emulation may share the bus.

The installer deploys root-owned code to `/opt/Atari1029PD-IPP`, a systemd service
running as `lp` with a private writable temporary directory, exact-adapter udev permissions in hardware mode, and a shared
adapter lock. State is private under `/var/lib/atari1029pd-ipp`. It does not
change existing CUPS queues and does not submit a print job.
The endpoint is **`ipp://localhost:8631/ipp/print`**, accessible only locally.
TLS certificates and keys are stored in the private `keys/` directory inside
the service state directory, which remains writable under systemd protection.
Do not share these private keys. It is not advertised on the network. Other local users can submit jobs, so use
it on a trusted local machine. `--port` can select another port.

```sh
systemctl status atari1029pd-ipp
sudo journalctl -u atari1029pd-ipp -n 50 --no-pager
```

To update or change simulation/hardware mode, finish jobs, stop the service with
`sudo systemctl stop atari1029pd-ipp`, then run the installer again. A running
service or an unresolved transmission failure blocks installation.

## Add a desktop queue

For the installed CUPS 2 desktop environment:

```sh
sudo lpadmin -p Atari1029-IPP -E \
  -v ipp://localhost:8631/ipp/print -m everywhere \
  -o printer-is-shared=false -o printer-error-policy=stop-printer
lpoptions -p Atari1029-IPP -o media=iso_a4_210x297mm \
  -o sides=one-sided -o number-up=1 -o print-scaling=none
```

Select **Atari1029-IPP** in LibreOffice/GIMP. Use A4 portrait, one page per sheet,
100% / actual size, one copy. CUPS 2 may internally generate a driverless PPD;
the Printer Application itself reads no PPD and uses no legacy CUPS filter or
backend. On a CUPS 3 desktop add **`ipps://localhost:8631/ipp/print`** using that desktop's
printer setup; direct TLS/IPPS is included in the libcups 3 tests. The complete CUPS 3 desktop/scheduler has not been tested here;
libcups 3 client/server/raster interoperability has been tested separately.

Text is still graphics at **60 × 63 dpi**. Prefer simple sans-serif fonts,
12–14 pt or larger and black/white output. See [text and font guidance](CUPS.md#fonts-and-text-readability).
A4 graphics width is limited to 203.2 mm; normal document margins prevent clipping.
Paper must be aligned manually. By default **Compact** layout stops after the
last ink band and skips entirely blank pages; it preserves physical font size,
top margin and horizontal placement. It does not feed the unused white remainder
of the A4 canvas. Multiple document pages follow one another without automatic
alignment to sheet boundaries.

Use `--layout Page` when installing or starting the service only if you want
full-page alignment: then page advance is approximately 296.33 mm, including the
white remainder. White bands use line-feed commands, not full-width zero data.

The service defaults to threshold black/white rendering. For gray images, use
`--raster Dither` when installing or starting a foreground session. To change an
installed service, finish jobs, stop it, and rerun the installer with the same
hardware/simulation selection and the desired `--raster` option.

## PDF test without a desktop queue

With paper ready and the service in hardware mode, this **submits a print job**:

```sh
/usr/bin/python3 tools/ipp_submit.py examples/pdf-test.pdf
```

The helper renders PDF pages at physical printer resolution and submits standard
PWG Raster once. `--pages 1` selects a page; `--uri` selects another endpoint.
`--raster-only output.pwg` only creates a raster file and submits nothing.
Submission success is not confirmation of completed physical printing: check the
service's job result and paper. No automatic retry is performed by the helper.
The example contains two small PDF pages; actual-size output preserves their
size rather than enlarging them to A4.

## Foreground use and tests

```sh
/usr/bin/python3 tools/printer_app.py
# Explicit physical printing instead:
/usr/bin/python3 tools/printer_app.py --execute
```

Default is simulation. State is `logs/ipp-mock` or `logs/ipp-hardware`; Ctrl-C stops
the session. Do not run a foreground session and the installed service on the
same port. `--server /path/to/ippeveprinter` selects independently built libcups
3 tools. The raster reader auto-detects libcups 3 or CUPS 2; no scheduler is used
for decoding. `ATARI1029PD_CUPS_LIBRARY` can select an explicit library for tests.

Hardware-free checks:

```sh
make check PYTHON=/usr/bin/python3
/usr/bin/python3 tools/test_cups_pipeline.py
/usr/bin/python3 tools/test_ipp_app.py
```

The IPP integration test checks native capabilities over IPP and direct TLS/IPPS,
CUPS desktop PDF-to-PWG
conversion with a generated driverless client configuration, Apple Raster (including the RGB output of the CUPS core everywhere queue),
completed jobs, rejection of multiple copies without SIO, and loopback binding.
No USB device is opened. `--ipptool` and `--server` select separately built
libcups 3 tools for the same test. Unit tests cover truncated raster, pixel
polarity, page ranges, media collections, staging, failed jobs, SIGTERM and
SIGKILL with persistent failure gating.

## Errors, recovery and logs

If the desktop queue reports that the printer is unavailable, check
`systemctl status atari1029pd-ipp` and
`journalctl -u atari1029pd-ipp -n 50 --no-pager`.
Older installations could fail at boot when USB was absent. Current versions
start with the configured adapter serial and check USB when transmitting.
Connect the adapter before printing. Starting the service with
`sudo systemctl start atari1029pd-ipp` can release an already queued job;
do not submit a duplicate.

If an update reports `Unresolved transmission failure`, first inspect the paper
and cancel unwanted queued jobs. Stop the service and clear the gate using the
commands below, then rerun `sudo /usr/bin/python3 tools/install_ipp.py --install --execute`
from your updated checkout instead of the service-start command. Installation
starts the updated service but does not resubmit a rejected job. Submit a new
job once after recovery if the original is no longer queued.

A failed/interrupted transmission leaves `failure.json` and blocks all later
jobs. The gate is written durably before any SIO command. The service does not
automatically replay a request, and the installed unit does not automatically
restart. Invalid documents/options rejected before transmission do not create
the gate. Some unsupported options are rejected when the job is processed,
rather than during IPP Validate-Job.

Cancel an active job in the desktop queue (or with `cancel Atari1029-IPP-JOBNUMBER`).
The worker polls the IPP job state at most every 250 ms between SIO requests and
stops sending requests when cancellation is observed. An in-flight SIO request
and data already buffered by the printer can still finish. If the IPP server
cannot be reached, transmission stops rather than continuing unchecked.
Cancellation during transmission leaves the failure gate set: inspect the paper
and use the recovery steps below before submitting a new job. No job is replayed.

After an error: stop the service, inspect/realign paper, cancel pending jobs in
`Atari1029-IPP` and clear the gate deliberately. For the installed service:

```sh
sudo systemctl stop atari1029pd-ipp
lpstat -o Atari1029-IPP
# Cancel each unwanted job: cancel Atari1029-IPP-JOBNUMBER
sudo /usr/bin/python3 /opt/Atari1029PD-IPP/tools/printer_app.py \
  --state-dir /var/lib/atari1029pd-ipp --clear-failure
sudo systemctl start atari1029pd-ipp
# If the desktop queue was stopped, after canceling unwanted jobs:
sudo cupsenable Atari1029-IPP
```

Clearing the gate sends nothing. Submit a NEW job only after deciding a reprint
is appropriate. Do not use both the legacy and IPP queues concurrently; the
shared adapter lock prevents simultaneous transmission but cannot align paper
for you. If an IPP response is lost, check logs/paper before resubmitting.
If USB descriptor/status access reports a temporary error before SIO starts, stop
the service and reconnect the adapter at USB before deliberately retrying. Check
the failed-job log first; a USB reconnect does not resolve an uncertain print job.

Each `jobs/<unique-id>/` contains previews, exact raster, request plan, result and
transport logs. These include document contents; do not publish them. Completed
job directories can be removed manually after the service is stopped. Keep
failed-job logs until the print outcome has been resolved. Files are not
silently pruned.

## Remove

Finish/cancel jobs, inspect paper and stop the service first:

```sh
sudo systemctl stop atari1029pd-ipp
sudo /usr/bin/python3 tools/install_ipp.py --uninstall
# Remove the separate desktop queue only if no longer needed:
sudo lpadmin -x Atari1029-IPP
```

Runtime, unit and IPP-specific udev rule are removed. State/logs, shared locks and
other CUPS queues are retained. Adapter permissions already applied last until
USB reconnect.

## Supported scope and verification

A4 portrait, one copy, one-sided, actual size; PWG gray 1/8-bit and Apple gray
8-bit, plus 8-bit RGB raster converted to monochrome. Page ranges and standard A4 media collections are handled. RGB raster from desktop clients is accepted and converted to grayscale before
thresholding/dithering; physical output remains monochrome. Unsupported raster layouts,
oversized/truncated jobs, duplex and extra copies are rejected before SIO.
Input limit: 64 MiB, 50 pages, 128 million decoded pixels per job.

Physical printing was verified on the Atari 1029 on 2026-12-04: a compact IPP/PWG
example completed with 202 confirmed SIO transactions, and the user confirmed
correct stopping after the content. The installed systemd service running as
`lp` was also verified through the normal `Atari1029-IPP` desktop queue: the short
PDF test completed and its paper output was confirmed by the user. Automated
protocol/raster tests otherwise use simulated SIO.
The local integration matrix includes CUPS 2.4.7 and separately built **libcups
3.0.3** client, server and raster library; the installed system CUPS was unchanged.
The libcups 3 TLS test uses direct IPPS; its HTTP Upgrade path is not a verified
compatibility claim. This is not an IPP Everywhere/AirPrint certification or a hardware test of every
cancellation/power-loss scenario. The service intentionally runs locally.

References: [OpenPrinting ippeveprinter](https://openprinting.github.io/cups/doc/man-ippeveprinter.html),
[libcups 3](https://github.com/OpenPrinting/libcups),
[OpenPrinting driver transition](https://openprinting.github.io/cups/drivers.html).

With an explicitly configured adapter serial (as installed by the hardware
installer), the IPP service starts even if USB is disconnected at boot. Connect
the adapter before submitting a job. Adapter identity and access are verified
when the job is transmitted; interrupted/failed jobs are never replayed
automatically.
