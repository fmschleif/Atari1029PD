# Atari1029PD

Print from Linux applications to an **Atari 1029** through a **Lotharek 10502PC/SIO2PC-USB** adapter. Includes a PPD-free IPP Printer Application, a legacy CUPS 2 driver and command-line tools for text, images and PDF pages. No Atari computer is required.

- Print from GIMP and other applications through the `Atari1029-IPP` queue or the legacy `Atari1029` queue.
- Convert color images to monochrome with dithering or a fixed threshold.
- Preview the raster before printing with the command-line tools.
- Use compact output or preserve A4/Letter page margins and advance.
- Record each job and stop on transmission errors without automatic replay.

**Tested hardware:** Atari 1029 with a recent Lotharek adapter. Tested software environment: Ubuntu 24.04, CUPS 2.4 and Python 3.12. Other Linux distributions and earlier adapter revisions are not hardware-verified.

## Local IPP printing (CUPS 2 / CUPS 3)

The independent IPP Printer Application accepts standard PWG and Apple Raster,
with native capability reporting, persistent failure gating and a systemd installer.
It stops after the printed content by default, without feeding the unused A4 tail.
Simulation is the default; `--execute` explicitly enables the physical printer.
CUPS 2 desktop filtering and libcups 3.0.3 client/server/raster interoperability
have been tested. The existing queue remains available.

See [installation and usage](docs/CUPS3.md) or
[deutsche Kurzanleitung](docs/INSTALL.de.md#ipp-anbindung-fuer-cups-2-und-cups-3).

## Legacy CUPS 2 installation on Ubuntu / Debian

Connect the printer directly to the Lotharek adapter and USB to the computer. Keep Atari computers, FujiNet and other SIO devices disconnected from this test setup.

```sh
sudo apt update
sudo apt install git build-essential pkg-config libftdi1-2 libusb-1.0-0-dev \
  python3-pil python3-serial poppler-utils cups cups-client cups-filters \
  cups-filters-core-drivers acl

git clone https://github.com/fmschleif/Atari1029PD.git
cd Atari1029PD
make check PYTHON=/usr/bin/python3
./atari1029pd devices
sudo /usr/bin/python3 tools/install_cups.py --install
```

The installer detects one matching adapter and the regular account invoking `sudo`. With multiple adapters, add `--serial YOUR_ADAPTER_SERIAL`. It installs a root-owned runtime, serial-specific USB rules and the local CUPS queue. It does not submit a print job or change the default printer.

**Unplug and reconnect USB after installation**, then test:

```sh
./atari1029pd status --execute
lp -d Atari1029 -o page-ranges=1 examples/pdf-test.pdf
```

Select **Atari1029** in your application's print dialog. Actual size, black/white rendering, page layout and portrait orientation are the installer defaults. Application settings can override orientation. The application's preview can remain in color; conversion happens later in the driver.

[Installation, updates and removal](docs/INSTALL.md) · [Deutsche Installation](docs/INSTALL.de.md) · [CUPS options](docs/CUPS.md) · [CLI and previews](docs/BILD_UND_PDF.md)

## Command-line examples

```sh
./atari1029pd text --execute --text 'HELLO FROM LINUX'
./atari1029pd image picture.png --width-mm 150 --method dither
./atari1029pd image picture.png --width-mm 150 --method dither --execute
./atari1029pd pdf document.pdf --page 1 --execute
```

Without `--execute`, printable commands save a plan and, for image/PDF input, a preview. `--mock` simulates transmission without opening USB or serial devices. Text mode accepts printable ASCII; rasterized images/PDFs can contain any rendered characters.

## Limits

The printer is monochrome, approximately 60 × 63 dots per inch. Actual-size rendering is the default. The legacy driver also offers optional `DocumentScale=Fit`, which fits the PDF page into a 180 × 270 mm field. The maximum graphics width is 203.2 mm. Fine detail and small lettering can disappear. There is no poster tiling, duplex or color printing. Both integrations accept one copy per job and up to 50 pages. The IPP application supports A4; the legacy driver supports A4 and Letter. In page mode, A4 advance is approximately 296.33 mm, so long continuous forms may require realignment. The printer cannot report whether paper is loaded.

The legacy `Atari1029` queue uses the PPD/filter interface of **CUPS 2**. The separate `Atari1029-IPP` Printer Application is PPD-free; CUPS 2 desktop filtering and libcups 3.0.3 client/server/raster interoperability have been tested. A complete CUPS 3 desktop/scheduler setup and IPP Everywhere/AirPrint certification are not claimed.

Older Lotharek adapters with inverted RTS require separate testing. The CLI has `--early-inverted-rts`; both printing integrations currently use the recent adapter polarity.

## Development and license

```sh
make check PYTHON=/usr/bin/python3
/usr/bin/python3 tools/test_cups_pipeline.py
```

Tests use simulated SIO and do not print. [Test plan](docs/TESTPLAN.md).

GPL-2.0-or-later. The adapter mode switch is based on Matthias Reichl's AtariSIO utility. Bundled third-party files retain their original licenses. See [NOTICE](NOTICE.md) and [sources](docs/QUELLEN.md).
