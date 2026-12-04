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
| `RasterMode=Dither` | — | Monochrome point patterns for gray/color input |
| `RasterMode=Threshold` | Installer default | Fixed black/white threshold, useful for line drawings |
| `ContentLayout=Compact` | — | Remove white outer margins after rasterizing; no full-page advance |
| `ContentLayout=Page` | Installer default | Keep PDF margins and advance to approximate page length |
| `pdftopdfAutoRotate=false` | User default set by installer | Disable automatic rotation in the upstream PDF filter |
| `orientation-requested=3` | User default set by installer | Portrait; application choices may override it |

```sh
lp -d Atari1029 -o RasterMode=Threshold -o page-ranges=1 document.pdf
lp -d Atari1029 -o ContentLayout=Page document.pdf
```

The installer selects **Actual size**, **Black and white**, and **Preserve page margins and advance** for documents. In LibreOffice select A4 portrait, one page per sheet, and 100% / original size. The driver preserves physical font size rather than shrinking the entire A4 page. The printer's maximum graphics width is 203.2 mm: the outer approximately 3.4 mm on each A4 side is clipped. Keep text inside normal document margins. A4 paper advance remains approximately 296.33 mm.

For photographs or GIMP images choose **Graphics → Grayscale dots** (`RasterMode=Dither`). For text and line drawings use **Black and white** (`RasterMode=Threshold`). All application output is still graphics at 60 × 63 dpi; small fonts have limited detail. Native printer text is not implemented.

**Document size → Fit page (smaller)** (`DocumentScale=Fit`) retains the older 180 × 270 mm fit behavior when needed. **Actual size (100 percent)** (`DocumentScale=Actual`) is the default. Compact layout removes outer whitespace without enlarging the content; it is intended for individual images, not page alignment. Application previews can remain colored because monochrome conversion occurs later.

To update an existing installation, run the installer again from the updated source (after completing current jobs):

```sh
make
sudo /usr/bin/python3 tools/install_cups.py --install --desktop-user "$USER"
lpoptions -p Atari1029 -o DocumentScale=Actual -o RasterMode=Threshold -o ContentLayout=Page -o scaling=100 -o number-up=1
```

Reopen the print dialog. These defaults apply to subsequent jobs; no test job is submitted by installation.

The installer sets the orientation defaults for its selected desktop user. For another account:

```sh
lpoptions -p Atari1029 -o pdftopdfAutoRotate=false -o orientation-requested=3
```

Reopen the application's print dialog after changing these defaults. In GIMP, check portrait and keep image width/height linked when changing the print size.

## Fonts and text readability

The CUPS driver renders LibreOffice text as graphics at **60 × 63 dpi**, rather
than using the printer's built-in characters. At 12 pt the full font em height
occupies only about ten vertical dots; visible letters occupy fewer. Thin
strokes, serifs and narrow gaps can disappear or merge. Actual-size printing
fixes page scaling but does not increase resolution.

Try **DejaVu Sans or Liberation Sans at 12–14 pt** as a starting point. Bold may
help thin strokes, but can also close narrow gaps. Increase the size further if
necessary. These are starting suggestions, not guaranteed results for every font.
Use **Black and white**, **Actual size (100 percent)** and one page per sheet
for text. Grayscale dithering is intended for photographs and gray tones and can
make letter edges ragged.

A CUPS mode using the built-in printer characters is not implemented. It could
suit plain text, but would not preserve arbitrary application fonts or exact
LibreOffice layout.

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
