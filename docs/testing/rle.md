# RLE verification — 2026-12-02

Optional format-2 compression was checked on the host. No FPGA was configured
and no board firmware was changed during these tests.

## Measured example payloads

Existing iCE40 bitstream images were compressed and expanded byte-for-byte.
These measurements are payload sizes; a container adds its 256-byte header and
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

`python -m pytest tools/tests tests`: **179 passed** on macOS arm64 with Python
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

No FPGA synthesis was repeated for these measurements. Hardware loading,
CDONE, register/ID checks, SPI timing and actual upload/load speed remain
unverified for this change. MAIN must include format-2 support before loading
compressed containers. Existing firmware can continue using the default
uncompressed output.
