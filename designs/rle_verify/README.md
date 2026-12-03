# rle_verify

Register-only fixture for comparing raw format-1 and RLE format-2 containers.
All ten header signals are `OFF`; the core never enables an external output.
It uses the shared shell and design ID 10, version 001.

## What you learn

How the same design travels as a raw container and as an RLE container:
compression changes only how the bitstream is stored in the `.fwfpga` file.
The expanded image, its checksums and the fabric ID block are identical, so
the board answers the same either way.

## Build & load

```sh
tools/fwfpga lint rle_verify
tools/fwfpga sim rle_verify
tools/fwfpga build rle_verify --freq 37.5 --compression rle
tools/fwfpga install rle_verify
tools/fwfpga load rle_verify
```

The 37.5 MHz timing target covers the shortest cycle of the 31.25 MHz clock.
Leave out `--compression rle` (or pass `--compression none`) for the raw
container. An RLE container needs MAIN firmware that reads format 2; older
firmware refuses it.

## Verify

Verified on FX0106 on 2026-12-02: raw and RLE loads returned `10 1 1 330`
and `10 1 1 246`; matching ID/register checks, compressed power-cycle reload,
and rejection/recovery for four malformed files passed. Final restore returned
`Ok`, stock direction bytes `6D 01`, and a zero ID block.

Full hardware results are recorded in [RLE testing](../../docs/testing/rle.md).
No electrical measurement is implied by successful register checks. The
board's transient behavior during configuration still applies; see
[IO direction](../../docs/io-direction.md).

## Pins used

None. Every header signal is `OFF`: the FPGA drives no header pin and no
RP2350 pin, and the design is reached through its registers only.

## Registers

| addr | R/W | contents |
|---|---|---|
| 0x10-0x17 | RW | eight scratch bytes, reset to zero |
| 0x18 | R | number of writes into 0x10-0x17 (mod 256) |
| 0x19 | R | number of host reads of 0x17 (mod 256) |
| 0x1A | R | XOR of the eight bytes |
