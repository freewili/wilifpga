# rle_verify

Register-only fixture for comparing raw format-1 and RLE format-2 containers.
All ten header signals are `OFF`; the core never enables an external output.
It uses the shared shell and design ID 10, version 001.

| Registers | Behavior |
| --- | --- |
| 0x10–0x17 | Eight read/write bytes, reset to zero |
| 0x18 | Number of writes to the eight-byte window, modulo 256 |
| 0x19 | Number of reads of register 0x17, modulo 256 |
| 0x1A | XOR of the eight bytes |

Build and simulate:

```sh
tools/fwfpga lint rle_verify
tools/fwfpga sim rle_verify
tools/fwfpga build rle_verify --freq 37.5 --compression rle
```

The 37.5 MHz timing target covers the shortest cycle of the 31.25 MHz clock.
Compression changes only the container representation; the expanded image and
its fabric ID are identical to the raw container.

## Verify

Verified on FX0106 on 2026-12-02: raw and RLE loads returned `10 1 1 330`
and `10 1 1 246`; matching ID/register checks, compressed power-cycle reload,
and rejection/recovery for four malformed files passed. Final restore returned
`Ok`, stock direction bytes `6D 01`, and a zero ID block.

Full hardware results are recorded in [RLE testing](../../docs/testing/rle.md).
No electrical measurement is implied by successful register checks. The
board's transient behavior during configuration still applies; see
[IO direction](../../docs/io-direction.md).
