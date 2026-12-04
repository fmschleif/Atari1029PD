PYTHON ?= python3
CC ?= cc
USB_CFLAGS := $(shell pkg-config --cflags libusb-1.0)
USB_LIBS := $(shell pkg-config --libs libusb-1.0)
.PHONY: all test check
all: build/lotharek-switch
build/lotharek-switch: tools/lotharek-switch.c vendor/libftdi/include/ftdi.h
	mkdir -p build
	$(CC) $(CPPFLAGS) $(CFLAGS) -O2 -Wall -Wextra -Ivendor/libftdi/include $(USB_CFLAGS) $< -o $@ $(LDFLAGS) -l:libftdi1.so.2 $(USB_LIBS)
test:
	$(PYTHON) -m unittest discover -s tests -v
check: all test
