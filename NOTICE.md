# License and attribution

Atari1029PD's Python code, installer, documentation and original examples are distributed under **GPL-2.0-or-later**, unless a file states otherwise. See LICENSE for the GNU General Public License version 2; the grant permits using any later version as well.

The Lotharek mode switch in `tools/lotharek-switch.c` is derived from AtariSIO's `contrib/lotharek/lotharek-switch.c`, Copyright © 2018–2019 Matthias Reichl, GPL-2.0-or-later. Original notices and reference files are retained in `reference/atarisio`. Those upstream components retain their own copyright and license statements.

`vendor/libftdi/include/ftdi.h` is a libftdi header with its upstream LGPL notices. `vendor/libftdi/COPYRIGHT` and `vendor/libftdi/LICENSE` include its attribution and license. Runtime libraries are supplied by the operating system, not bundled as binaries.

Atari and Lotharek names identify compatible hardware. This project is independent and is not an official product of those vendors.

The raster input binding uses the system OpenPrinting CUPS public raster API.
Its version-2 header layout is described in the official cups/raster.h. No CUPS
library binary is bundled. See https://github.com/OpenPrinting/libcups.

The CUPS-everywhere regression PPD under tests/fixtures is generated configuration
from CUPS 2.4.7 for the project IPP capabilities; it contains no device serial or
user print data and is used only to reproduce client raster conversion.
