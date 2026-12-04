# CLI images, PDF and previews

From the source checkout:

```sh
./atari1029pd image examples/bildtest.png --width-mm 90
./atari1029pd image examples/bildtest.png --width-mm 90 --execute
./atari1029pd pdf examples/pdf-test.pdf --page 1 --width-mm 120
```

Without `--execute`, printable commands save a plan only. Image/PDF commands also create:

- `preview.png`: enlarged preview with approximate physical dot proportions;
- `raster.png`: the exact monochrome dot matrix;
- `printer-data.bin`: prepared 40-byte WRITE payloads, including padding;
- `plan.json`, `events.jsonl`, `summary.json` and `protocol.txt`.

Each run gets a unique directory under `logs/`. Existing runs are not overwritten. Use `--log-dir PATH` to select another base directory. `--mock` simulates all transactions and never opens hardware.

## Images

```sh
./atari1029pd image picture.png --width-mm 150 --method dither
./atari1029pd image picture.png --width-mm 150 --method dither --execute
```

Pillow reads PNG, JPEG and its other supported image formats. Transparency is composited on white; EXIF orientation is applied. The entire image fits proportionally into the requested bounding box, without cropping. Default maximum dimensions are 180 × 270 mm. Maximum width is 203.2 mm / 480 dots; maximum requested height is 280 mm. The final seven-dot band is padded with white.

Use `--method threshold --threshold 160` for a fixed black/white cutoff; higher thresholds make output darker. Use `--method dither` for grayscale and photos. The CLI default is threshold, while the CUPS default is dithering. Thin lines can merge or disappear when scaled down. Large images are not automatically tiled as posters.

## PDF

```sh
./atari1029pd pdf document.pdf --page 2 --width-mm 180
./atari1029pd pdf document.pdf --page 2 --width-mm 180 --method dither --execute
```

The CLI prints exactly one selected page, counted from 1. PDF text is rasterized, so it is not restricted to the printer's built-in character set. Small type is limited by the physical dot resolution. PDF rendering requires `pdftoppm` from poppler-utils.

## Adapter and protocol

`--serial YOUR_SERIAL` or `--device /dev/ttyUSB0` resolves ambiguity. Normal operation auto-detects one matching Lotharek. Do not select a bootloader or unrelated USB serial device. `--no-switch` skips mode switching only when the adapter is already in PC-host mode for the current USB session. USB reconnection resets that mode.

`--early-inverted-rts` is only for verified early adapters predating 2019-08-15; it is not automatically probed. This option is CLI-only. Normal hardware uses address `$40`. Status probes are real commands and clear printer formatting state; do not interleave them with printing.

The encoder uses seven-dot vertical bands, bit 6 at the top, at approximately 60 × 63 dpi. It handles automatic wrapping at 480 columns and discards padding after EOL only at SIO frame boundaries. Every command/write is confirmed. A failed transfer stops the session without automatic replay.
