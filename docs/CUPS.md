# CUPS printing

Install with [INSTALL.md](INSTALL.md). The queue is named **Atari1029**.

```sh
lp -d Atari1029 -o page-ranges=1 examples/pdf-test.pdf
lp -d Atari1029 document.pdf
```

In GIMP and other applications, select Atari1029 in the normal print dialog. Use one copy per job. CUPS processes PDF and formats for which the local system has a PDF conversion filter. Raw printer-language jobs are not supported.

## Options

| Option | Default | Effect |
| --- | --- | --- |
| `PageSize=A4` or `Letter` | A4 | Target page and page-mode paper advance |
| `RasterMode=Dither` | Dither | Monochrome point patterns for gray/color input |
| `RasterMode=Threshold` | — | Fixed black/white threshold, useful for line drawings |
| `ContentLayout=Compact` | Compact | Remove white outer margins after rasterizing; no full-page advance |
| `ContentLayout=Page` | — | Keep PDF margins and advance to approximate page length |
| `pdftopdfAutoRotate=false` | User default set by installer | Disable automatic rotation in the upstream PDF filter |
| `orientation-requested=3` | User default set by installer | Portrait; application choices may override it |

```sh
lp -d Atari1029 -o RasterMode=Threshold -o page-ranges=1 document.pdf
lp -d Atari1029 -o ContentLayout=Page document.pdf
```

CUPS fits each PDF page into a maximum 180 × 270 mm field before optional cropping. Compact mode skips entirely white pages. It preserves any rotation already present in the PDF. An application can position or resize an image on its PDF page before the driver receives it. Application previews can remain in color because monochrome conversion occurs later.

The installer sets the orientation defaults for its selected desktop user. For another account:

```sh
lpoptions -p Atari1029 -o pdftopdfAutoRotate=false -o orientation-requested=3
```

Reopen the application's print dialog after changing these defaults. In GIMP, check portrait and keep image width/height linked when changing the print size.

## Page alignment

The printer has no paper sensor or absolute page-position feedback. Position paper manually before starting. Page-mode A4 advance is rounded to 105 seven-dot bands, about 296.33 mm; Letter uses 99 bands, 279.4 mm. A4 rounding can accumulate over a long continuous form. Compact mode does not align subsequent pages to physical sheets.

## Errors and logs

The backend uses CUPS_BACKEND_STOP on failure. It does not automatically retry possibly printed data. Before enabling a stopped queue:

```sh
lpstat -o Atari1029
cancel Atari1029-JOBNUMBER
cupsenable Atari1029
```

Inspect/realign the paper and deliberately submit a new job. Logs are under `/var/log/atari1029pd/<run>/`: plan, byte-level events, summary and a human-readable report. They include print content in hexadecimal; review before sharing.

CUPS failures before the backend starts can appear in:

```sh
journalctl -u cups -n 80 --no-pager
sudo tail -n 80 /var/log/cups/error_log
```

## Hardware-free filter-chain check

```sh
/usr/bin/python3 tools/test_cups_pipeline.py
```

This invokes the installed system filters using a temporary local filter directory. Page selection and orientation are checked, then transport is simulated. It does not open USB, submit a queue job or print.
