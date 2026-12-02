#!/usr/bin/env python3
"""Measure RLE and verify exact round trips on .bin or .fwfpga examples.

    python tools/rle_benchmark.py build/designs/*/*.bin

Does not alter files, metadata, or hardware. .fwfpga input is fully validated
and decoded first; measurements describe its expanded FPGA payload.
"""
import argparse
import sys
from pathlib import Path

import fwfpga_format as ff
import rle


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("files", nargs="+")
    args = p.parse_args(argv)
    print("image\traw_bytes\trle_bytes\tsaved_percent\troundtrip")
    for filename in args.files:
        path = Path(filename)
        try:
            raw = path.read_bytes()
            if path.suffix == '.fwfpga':
                raw = ff.validate(raw)[2]
            if not ff.has_preamble(raw) or not ff.BITSTREAM_MIN <= len(raw) <= ff.BITSTREAM_MAX:
                raise ValueError("expected an iCE40 image of 100 KiB..1 MiB")
            packed = rle.encode(raw)
            if rle.decode(packed, len(raw)) != raw:
                raise ValueError("RLE round trip differs")
            print(f"{path.name}\t{len(raw)}\t{len(packed)}\t{100 * (1 - len(packed) / len(raw)):.2f}\tPASS")
        except (OSError, ValueError) as exc:
            print(f"{path}: {exc}", file=sys.stderr)
            return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
