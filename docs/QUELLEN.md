# Sources and third-party components

- Lotharek hardware and revision information: https://lotharek.pl/productdetail.php?id=157
- AtariSIO by Matthias Reichl / HiassofT: https://github.com/HiassofT/AtariSIO
- Adapter mode-switch reference: https://github.com/HiassofT/AtariSIO/blob/master/contrib/lotharek/lotharek-switch.c
- Adapter notes: https://github.com/HiassofT/AtariSIO/blob/master/README.lotharek
- Userspace SIO reference: https://github.com/HiassofT/AtariSIO/blob/master/tools/UserspaceSIOWrapper.cpp
- Avery Lee, Altirra Hardware Reference Manual, 2024-09-21 edition, section 9.7: https://www.atari800xl.eu/docs/reference/altirra-hardware-reference-manual.pdf
- CUPS filter/backend interface: https://www.cups.org/doc/api-filter.html
- CUPS backend exit codes: https://www.cups.org/doc/man-backend.html
- OpenPrinting PDF filter options: https://github.com/OpenPrinting/cups-filters

`reference/atarisio` contains the consulted upstream files with their copyright notices. `tools/lotharek-switch.c` is an adaptation requiring an explicit serial and propagating control failures. It does not write EEPROM or install setuid.

The bundled `vendor/libftdi/include/ftdi.h` comes from libftdi 1.5 / Ubuntu libftdi1-dev 1.5-6build5. Its copyright notice and LGPL-2 license are included next to the header. The compiled helper links to the system libftdi and libusb libraries.

The graphics fixture and example files are original test material distributed with this project. Firmware, application disk images, historical print captures and private hardware logs are not included.
