# Experimental PPD-free IPP bridge

This development prototype exposes Atari1029PD as a local PDF/IPP service using
OpenPrinting's `ippeveprinter`. It reuses the tested raster encoder and SIO
transport without a PPD or a CUPS backend in this path. The existing Atari1029
CUPS 2 queue is independent and is not modified.

This is preparation for CUPS 3, **not a tested CUPS 3 installation or a complete
IPP Everywhere implementation**. Only A4 portrait PDF, one copy, one-sided output
is currently handled. PWG/Apple raster, automatic format conversion, page ranges,
media-col, landscape requests and service installation are not implemented.
Unsupported job options are rejected rather than silently ignored. Some generic
capabilities advertised by ippeveprinter are broader than this prototype's actual
capabilities; use the explicit PDF tests below. Do not select this prototype as
your regular desktop printer yet.

## Requirements and hardware-free test

Use the normal project dependencies plus `cups-ipp-utils` (Debian/Ubuntu).
No replacement of the installed CUPS daemon is needed.

```sh
/usr/bin/python3 tools/test_ipp_app.py
```

This starts a temporary local server, submits the example PDF using `ipptool`,
requires the IPP job state to become completed, and verifies a mock SIO report.
It also checks that the listener is loopback-only. No USB device is opened and
no print job is sent to the installed Atari1029 queue.

## Run manually

```sh
/usr/bin/python3 tools/printer_app.py
```

Default: **simulation**, `ipp://localhost:8631/ipp/print`, private state under
`logs/ipp-mock`. DNS-SD advertisement is disabled. Ctrl-C stops the service.
In a second terminal:

```sh
ipptool -T 60 -t -f examples/pdf-test.pdf \
  ipp://localhost:8631/ipp/print \
  /usr/share/cups/ipptool/print-job-and-wait.test
```

Check that the reported state is **completed**, not aborted. Preview and exact
raster PNGs, request plans, result files and simulated transport logs are in
`logs/ipp-mock/jobs/<unique-job>/`. They contain document content; do not publish
these directories. The two-page example has a small PDF page size; Actual size
preserves that size instead of enlarging it to A4.

## Explicit physical printing

Build the mode switch (`make`) and use the previously configured USB permissions.
Finish existing jobs and stop the mock service first. Ready the 1029 and paper.
The direct SIO bus must contain no other host or competing printer emulation.

```sh
/usr/bin/python3 tools/printer_app.py --execute
```

This selects exactly one Lotharek adapter, or accepts `--serial YOUR_SERIAL`.
The service stays in the foreground. Submit one PDF with the ipptool command
above. Physical printing is enabled for every accepted job during this session;
there is no per-job confirmation. Hardware state/logs default to
`logs/ipp-hardware`. Choose `--raster Dither` at startup for gray images; the
default is Threshold for text. Font and scaling guidance: [CUPS.md](CUPS.md).

A failed/interrupted transmission leaves `failure.json` and blocks subsequent
jobs. No job is automatically replayed. Stop the service, inspect/realign paper,
then deliberately clear the gate:

```sh
/usr/bin/python3 tools/printer_app.py --execute --clear-failure
```

Restart and submit a NEW job only if appropriate. Clearing the gate sends no
printer request. Jobs rejected before transmission do not create the gate.
The hardware transport uses the same adapter lock as the existing CLI/CUPS queue,
but avoid using both queues concurrently, especially between pages.

## Scope and next steps

Verified on the installed CUPS 2 tooling: real IPP request/response, PDF conversion,
mock SIO completion, loopback listener and failure gating. On 2026-12-04 the
project user also reported successful physical printing of the example through
the new IPP service with the Lotharek adapter and Atari 1029. This is a manual
user-reported hardware result, not an automated hardware test or a general
compatibility certification. No private device identifiers or document logs
are published.

A CUPS 3 client/server deployment still needs separate testing. A production
Printer Application needs accurate capabilities, required raster formats,
cancellation/recovery validation and service packaging, potentially using PAPPL.

Protocol integration follows the official
[ippeveprinter documentation](https://openprinting.github.io/cups/doc/man-ippeveprinter.html).
See also [OpenPrinting's driver transition](https://openprinting.github.io/cups/drivers.html)
and [PAPPL](https://www.msweet.org/pappl/).

## Readiness checklist

| Area | Current evidence / remaining work |
| --- | --- |
| Existing CUPS 2 queue | Separate path; retained and regression-tested |
| PDF/IPP to physical 1029 | Example print manually confirmed by project user, 2026-12-04 |
| Default hardware access | Disabled; callback tested with `mock=True` |
| Failure recovery | Gate unit-tested; actual cancellation during printing and restart recovery still need hardware tests |
| Client capabilities | Generic server capabilities exceed implemented options; must be constrained before normal desktop use |
| Driverless raster input | PWG/Apple raster not implemented; PDF only |
| CUPS 3 | No CUPS 3 deployment tested |
| Installation and lifecycle | Foreground prototype; no autostart, packaged service or unattended operation |
| Spool lifecycle | Private state directory; previews/plans remain until manually removed after jobs finish |

Do not replace the existing queue or enable unattended printing yet. The next
implementation milestone is accurate IPP capability reporting and compatible
raster input, followed by cancellation/recovery and desktop-client testing.
