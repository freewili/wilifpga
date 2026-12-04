# RLE verification — 2026-12-02

Optional format-2 compression passed host checks and hardware loading on a
FreeWili 2 (FX0106). MAIN was updated through its fused UF2 loader. The FPGA
was restored to stock gateware after the tests; MAIN retains RLE support.

## Measured example payloads

Existing iCE40 bitstream images were compressed and expanded byte-for-byte.
These host measurements are payload sizes; a container adds its 256-byte header and
optional manifest.

| Image | Raw bytes | RLE bytes | Saved |
| --- | ---: | ---: | ---: |
| Default v5 | 104,090 | 74,314 | 28.61% |
| Default v6 | 104,090 | 74,314 | 28.61% |
| I2C | 104,090 | 27,928 | 73.17% |
| SPI | 104,090 | 28,845 | 72.29% |
| UART | 104,090 | 29,043 | 72.10% |

The two default images had identical SHA-256 hashes, so these are four distinct
payloads. Zero bytes made up 57.44% of the default image and approximately 87%
of the three smaller examples. Savings depend on consecutive runs, not just
on the number of zero bytes.

Both raw and compressed containers for all five examples passed the generated
C header checks, decoded CRC and iCE40 preamble checks (ten containers). They
also passed the production firmware header and buffered file reader, matching
the original bytes exactly. Container metadata for these compression fixtures
was created for host testing; these are not hardware-validated install images.

## Automated coverage

`python -m pytest tools/tests tests`: **182 passed** on macOS arm64 with Python
3.13.15 and Apple Clang 21. The C decoder tests ran with address and undefined-
behavior sanitizers. Tests cover:

- Known wire bytes, literal values 0..255, zero and FF runs, packet length
  boundaries, random mixed data, and output buffers down to one byte.
- Automatic fallback to raw format 1 for incompressible input and forced RLE.
- Expanded CRC-32 and SHA-256, malformed encoding fields and excessive lengths.
- Truncated literal/repeat packets, extra data, expansion overruns/underruns,
  and injected source failures.
- Existing format-1 containers and the pack/check/inspect path.

The production firmware header, streaming reader and SD buffering also passed
an independent C++ host test under both sanitizers, including short reads and
seek failures. The MAIN firmware target built successfully with the Pico SDK
2.3.0 / Arm GCC 14.2 toolchain. Firmware uses a 1 KiB input buffer and 512-byte
SPI input/output buffers, plus small decoder state; it does not allocate a
whole expanded image.

## Reproduction and limits

Run `tools/rle_benchmark.py` on `.bin` or `.fwfpga` files for sizes and exact
round trips. Use `--compression auto` with `tools/fwfpga build` or
`tools/pack_fwfpga.py`; run `tools/check_container.py` on the result.

The five host images above were not synthesized again or installed. The
separate `rle_verify` design below was synthesized and exercised on hardware.
MAIN must include format-2 support before loading compressed containers.
Existing firmware can continue using the default uncompressed output.


## Hardware result — FX0106

The register-only [rle_verify](../../designs/rle_verify/README.md) design uses
ID 10/version 001, IO_BUFFER, a 31.25 MHz clock and all ten header modes `OFF`.
The pinned 2026-10-31 toolchain passed lint, simulation, netlist pad validation
and place-and-route at a 37.5 MHz requirement (43.25 MHz achieved). This
requirement covers the shortest cycle of the board's 31.25 MHz clock.

The tested MAIN build includes the RLE decoder, firmware revision `1d67a09d`.
Its UF2 SHA-256 is
`30104317e7ffe4620fcf21e119901242814124d8056e2520598f46f7c4c185b5`.
It was copied through `FW2Main FBL` (loader v1.1, FW2 rev1); USB serial
returned and the stock baseline passed. The first register reads before the
update failed until zone 6 was explicitly enabled with `h\p\s 6 1`.

Both representations contain exactly the same synthesized image and metadata.

| Measurement | Raw format 1 | RLE format 2 |
| --- | ---: | ---: |
| Payload bytes | 104,090 | 17,313 |
| Container bytes, including manifest | 105,700 | 18,923 |
| USB upload, one sample | 0.643 s | 0.269 s |
| Reported load time | 330, 322 ms | 246, 246, 246 ms |

Payload savings were **83.37%** (82.10% for the whole container). These are
small-sample measurements on one board/card, not a general speed guarantee.
The load order was raw, RLE, RLE, raw, RLE. Each load reset the user registers,
then passed the same checks. Representative replies (payloads quoted exactly):

```text
h\f\l "/fpga/rle-test-raw.fwfpga" -> 10 1 1 330
h\f\l "/fpga/rle-test-rle.fwfpga" -> 10 1 1 246
h\f\s -> file 1 1 10 1 01 31244914 36DB6DB6 rle_verify 246 - -
h\f\r 70 16 -> 46 57 32 46 01 0A 00 01 00 01 00 B6 6D DB 36 58
h\f\r 02 2 -> 00 00
h\f\r 0F 1 -> 01
h\f\r 10 8 -> 00 00 00 00 00 00 00 00
h\f\w 10 00 01 55 AA 7F 80 FE FF -> Ok
h\f\r 10 8 -> 00 01 55 AA 7F 80 FE FF
h\f\r 18 1 -> 08
h\f\r 1A 1 -> 00
```

The complete 16-byte fabric ID matched the generated ID, including checksum,
clock and profile. Status reported CDONE=1, armed=1, error `-`, contention `-`.
Turning zone 6 off and back on automatically reloaded the last RLE file;
ID, arm, reset-register and read/write checks passed again.

Four malformed format-2 files were uploaded directly for decoder testing:
a repeat token missing its value, an incomplete literal packet, an extra
packet after the expanded image, and corrupted expanded data. Their headers
had valid CRCs and exact stored lengths. Each load failed with `bitstream-crc`,
then status reported:

```text
stock 0 1 0 0 00 31244914 00000000 - 201 bitstream-crc -
```

The stock direction bytes were `6D 01` after every rejection. A valid RLE
reload and register check succeeded after each failure.

Finally `h\f\t` returned `Ok`, status was
`stock 0 1 0 0 00 31244914 00000000 - 201 - -`, direction bytes were `6D 01`,
and the ID block was sixteen zero bytes. All six test files were removed from
the card. Stock FPGA operation was restored; the updated MAIN firmware remains.

No scope or logic analyzer was used. This verifies container decoding,
configuration, register behavior and recovery on this board; it does not
measure electrical contention, transient header levels or SPI signal timing.
The profile disabled all header signals during the test design's operation.

## Second run: Windows host, FX0103, firmware rebased on main (2026-12-03)

The same sequence was repeated from a Windows 11 host with the containers
built there (oss-cad-suite 2026-10-31), on board FX0103. MAIN was built from
firmware `main` at `acff41ba` with the RLE commit on top (UF2 SHA-256
`623a589b8a6f522d16733410f4be63ad0c0b3e7a14b4fc63d29fe1e7199e2e60`) and
installed through the fused loader.

| | raw (format 1) | RLE (format 2) |
|---|---|---|
| container | 105678 bytes | 19340 bytes |
| stored payload | 104090 bytes | 17752 bytes |
| upload to the SD card | 0.88 s | 0.20 s |
| load time reported by `h\f\l` | 329 and 333 ms | 251, 252 and 252 ms |

The five loads (raw, RLE, RLE, raw, RLE), the ID block, arm and register
checks, the zone-6 power-cycle reload, the four malformed files (each refused
with `bitstream-crc`, stock restored, then a good RLE load), the final restore
and the removal of the six test files all passed.

Two differences from the first run. This build of rle_verify stores 17752
bytes where the first stored 17313: the place-and-route result differs
between the two hosts. And FX0103's stock direction bytes read `00 00`, not
`6D 01`; they follow the board's saved IO direction settings, so the run
compared them with the value read before the first load instead.

The same limits apply: no scope or logic analyzer was used.
