import random
import os
import struct
import subprocess
from pathlib import Path

import pytest

import fwfpga_format as ff
import rle
import pack_fwfpga as pk
import check_container
import rle_benchmark
from conftest import REPO, fake_bitstream
from test_fwfpga_format import header
from test_fwfpga_format_c import GCC


def patch(blob, offset, value):
    b = bytearray(blob)
    b[offset:offset + len(value)] = value
    struct.pack_into('<I', b, 252, ff.crc32(b[:252]))
    return bytes(b)


@pytest.fixture(scope='module')
def decoder(tmp_path_factory):
    if not GCC:
        pytest.skip('no C compiler')
    exe = tmp_path_factory.mktemp('rle') / ('decode.exe' if os.name == 'nt' else 'decode')
    cmd = [GCC, '-std=c11', '-Wall', '-Wextra', '-Werror',
           '-I', str(REPO / 'firmware'), str(REPO / 'tools/tests/c/test_rle.c'), '-o', str(exe)]
    result = subprocess.run(cmd + ['-fsanitize=address,undefined', '-fno-omit-frame-pointer'], capture_output=True)
    if result.returncode:
        # Some Windows toolchains do not ship the sanitizer runtimes.
        subprocess.run(cmd, check=True)
    return exe


def c_decode(exe, tmp_path, packed, expanded, chunk=1024, budget=-1, stored=None):
    src = tmp_path / 'input.rle'
    src.write_bytes(packed)
    return subprocess.run([str(exe), str(src), str(len(packed) if stored is None else stored),
                           str(expanded), str(chunk), str(budget)], capture_output=True)


def test_known_encoding_vectors():
    assert rle.encode(b'ABC') == b'\x02ABC'
    assert rle.encode(b'\0' * 3) == b'\x80\0'
    assert rle.encode(b'\xff' * 130) == b'\xff\xff'
    assert rle.encode(bytes(range(128))) == b'\x7f' + bytes(range(128))


@pytest.mark.parametrize('size', [0, 1, 2, 3, 127, 128, 129, 130, 131, 259, 260, 1023, 1024, 1025, 104090])
def test_runs_and_literals(size, decoder, tmp_path):
    for data in (bytes(size), b'\xff' * size, bytes(i % 256 for i in range(size))):
        packed = rle.encode(data)
        assert rle.decode(packed, len(data)) == data
        for cap in (1, 127, 1024):
            result = c_decode(decoder, tmp_path, packed, len(data), cap)
            assert result.returncode == 0, result.stderr
            assert result.stdout == data


def test_random_packets(decoder, tmp_path):
    rng = random.Random(24)
    for _ in range(50):
        data = b''.join(bytes([rng.randrange(256)]) * rng.randrange(1, 600)
                        if rng.randrange(2) else rng.randbytes(rng.randrange(1, 260)) for _ in range(20))
        packed = rle.encode(data)
        assert rle.decode(packed, len(data)) == data
        result = c_decode(decoder, tmp_path, packed, len(data), rng.choice([2, 3, 64, 129, 1023, 4096]))
        assert result.returncode == 0, result.stderr
        assert result.stdout == data


@pytest.mark.parametrize('packed,expanded', [
    (b'\x00', 1), (b'\x7fAB', 128), (b'\x80', 3),
    (b'\xff\0', 129), (b'\x00A', 2), (b'', 1),
    (b'\x00A\x00B', 1), (b'\x80\0', 0),
])
def test_malformed(packed, expanded, decoder, tmp_path):
    with pytest.raises(ValueError):
        rle.decode(packed, expanded)
    result = c_decode(decoder, tmp_path, packed, expanded)
    assert result.returncode == 1, result.stderr


def test_io_failure_and_declared_stored_length(decoder, tmp_path):
    packed = rle.encode(b'A' * 500 + bytes(range(256)))
    for budget in [0, 1, 5, len(packed) - 1]:
        assert c_decode(decoder, tmp_path, packed, 756, budget=budget).returncode == 1
    for stored in [len(packed) - 1, len(packed) + 1]:
        assert c_decode(decoder, tmp_path, packed, 756, stored=stored).returncode == 1


def test_container_roundtrip_and_auto_fallback():
    data = ff.ICE40_PREAMBLE + bytes(104090 - 4)
    raw = ff.pack(header(), {'test': 1}, data)
    for mode in ['rle', 'auto']:
        packed = ff.pack(header(), {'test': 1}, data, compression=mode)
        h, manifest, decoded = ff.validate(packed)
        assert decoded == data and h.format_version == 2 and h.compression == 'rle'
        assert h.bitstream_crc32 == ff.crc32(data)
        assert h.bitstream_sha256 == ff.sha256(data)
        assert len(packed) < len(raw) / 10
    random_data = fake_bitstream()
    assert ff.pack(header(), None, random_data, compression='auto') == ff.pack(header(), None, random_data)
    # Forced RLE also handles incompressible images, including literal overhead.
    assert ff.validate(ff.pack(header(), None, random_data, compression='rle'))[2] == random_data
    reused = ff.Header.from_bytes(packed)
    assert ff.pack(reused, None, data, compression='none') == ff.pack(header(), None, data)


def test_container_limits_and_corruption():
    data = ff.ICE40_PREAMBLE + bytes(104090 - 4)
    b = ff.pack(header(), None, data, compression='rle')
    for offset, value, message in [
        (227, b'\x02', 'codec'), (232, b'\x01', 'reserved'),
        (228, struct.pack('<I', 0), 'stored_len'),
        (228, struct.pack('<I', 0xffffffff), 'stored_len'),
        (16, struct.pack('<I', 0xffffffff), 'expanded length'),
        (16, struct.pack('<I', 104089), 'expanded length'),
        (16, struct.pack('<I', 104091), 'expanded length'),
        (24, b'\0' * 32, 'SHA-256'),
    ]:
        with pytest.raises(ff.FormatError, match=message):
            ff.validate(patch(b, offset, value))
    for bad in [b[:-1], b + b'\0']:
        with pytest.raises(ff.FormatError, match='header says'):
            ff.validate(bad)
    bad = bytearray(b)
    bad[-1] ^= 1
    with pytest.raises(ff.FormatError, match='CRC32'):
        ff.validate(bad)


def test_cli_pack_and_install_validation(tmp_path, capsys):
    data = ff.ICE40_PREAMBLE + bytes(104090 - 4)
    src, dst = tmp_path / 'example.bin', tmp_path / 'example.fwfpga'
    src.write_bytes(data)
    design = REPO / 'designs/hello_blink/design.toml'
    assert pk.main([str(design), str(src), '-o', str(dst), '--compression', 'auto']) == 0
    h, errors, _ = check_container.check_file(dst, design)
    assert not errors and h.compression == 'rle'
    assert 'stored' in capsys.readouterr().out
    assert rle_benchmark.main([str(src), str(dst)]) == 0
    assert capsys.readouterr().out.count('PASS') == 2
    src.write_bytes(b'invalid')
    assert rle_benchmark.main([str(src)]) == 1
