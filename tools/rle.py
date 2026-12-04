"""FWFPGA RLE: tokens 0..127 carry 1..128 literal bytes; tokens 128..255
carry one byte repeated 3..130 times. No terminator or padding.
"""


def encode(data):
    data = bytes(data)
    out = bytearray()
    i = 0
    while i < len(data):
        run = 1
        while i + run < len(data) and run < 130 and data[i + run] == data[i]:
            run += 1
        if run >= 3:
            out.extend((0x80 | (run - 3), data[i]))
            i += run
        else:
            start = i
            i += 1
            while i < len(data) and i - start < 128:
                if i + 2 < len(data) and data[i] == data[i + 1] == data[i + 2]:
                    break
                i += 1
            out.append(i - start - 1)
            out.extend(data[start:i])
    return bytes(out)


def decode(data, expanded_len, max_size=1024 * 1024):
    if not 0 <= expanded_len <= max_size:
        raise ValueError("RLE expanded length exceeds limit")
    out = bytearray()
    i = 0
    while i < len(data):
        token = data[i]
        i += 1
        count = (token & 127) + (3 if token & 128 else 1)
        if count > expanded_len - len(out):
            raise ValueError("RLE packet exceeds expanded length")
        stored = 1 if token & 128 else count
        if stored > len(data) - i:
            raise ValueError("truncated RLE packet")
        out.extend(bytes([data[i]]) * count if token & 128 else data[i:i + count])
        i += stored
    if len(out) != expanded_len:
        raise ValueError("RLE expanded length mismatch")
    return bytes(out)
