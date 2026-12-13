#!/usr/bin/env python3
"""Check the vehicle paint and display-list references in a built native archive."""
import argparse
from functools import cache
from pathlib import Path
import struct
from zipfile import ZipFile

import numpy as np
from PIL import Image

from build_wolfen import ROOT, crc64
from crew_portraits import decode_rgba16
from vehicle_accents import DRAW_LISTS


def verify(base, mod):
    @cache
    def resource(path):
        return (mod if path in mod.NameToInfo else base).read(path)

    for hue in (1, 2, 3):
        prefix = f'vehicles/v{hue}/'
        paths = [p.removeprefix(prefix) for p in mod.namelist() if p.startswith(prefix)]
        targets = {crc64(p): crc64(prefix + p) for p in paths}
        for path in DRAW_LISTS:
            assert path in paths, (path, hue, 'missing draw list')
        for path in paths:
            stock, alternate = resource(path), resource(prefix + path)
            kind = stock[4:8]
            assert len(stock) == len(alternate)
            if kind == b'TLDO':
                assert stock[:80] == alternate[:80]
                hi, lo = struct.unpack_from('<II', alternate, 80)
                assert hi << 32 | lo == crc64(prefix + path)
                refs = 0
                i = 88
                while i < len(stock):
                    assert stock[i:i+8] == alternate[i:i+8], (path, hue, 'geometry command changed')
                    op = stock[i+3]
                    i += 8
                    if op in (0x20, 0x31, 0x32):
                        a, b = struct.unpack_from('<II', stock, i)
                        c, d = struct.unpack_from('<II', alternate, i)
                        old, new = a << 32 | b, c << 32 | d
                        assert new == targets.get(old, old), (path, hue, 'wrong asset reference')
                        refs += old != new
                        i += 8
                assert refs > 0, (path, hue, 'unpainted')
                continue

            if kind == b'XETO':
                assert stock[:80] == alternate[:80]
                fmt, w, h = struct.unpack_from('<3I', stock, 64)
                assert fmt == 2
                a = np.asarray(decode_rgba16(stock[80:], w, h))
                b = np.asarray(decode_rgba16(alternate[80:], w, h))
            else:
                assert kind == b'XTVO' and stock[:68] == alternate[:68]
                before = np.frombuffer(stock[68:], np.uint8).reshape(-1, 16)
                after = np.frombuffer(alternate[68:], np.uint8).reshape(-1, 16)
                assert np.array_equal(before[:, :12], after[:, :12]), (path, hue, 'geometry changed')
                a, b = before[None, :, 12:], after[None, :, 12:]
            assert np.array_equal(a[:, :, 3], b[:, :, 3])
            ah = np.asarray(Image.fromarray(a).convert('HSV'), dtype=int)
            bh = np.asarray(Image.fromarray(b).convert('HSV'), dtype=int)
            changed = np.any(a[:, :, :3] != b[:, :, :3], axis=2)
            assert np.any(changed) and np.all(ah[:, :, 1][changed] > 40)
            # Five-bit channels can move a quantized hue most on dim texels.
            err = (bh[:, :, 0] - ah[:, :, 0] - hue * 64 + 128) % 256 - 128
            assert np.max(np.abs(err[changed])) <= 12, (path, hue, 'paint hue')
            if path.startswith('ast_allies/D_D00A'):
                gold_and_purple = (ah[:, :, 0] >= 25) & (ah[:, :, 0] < 235)
                assert not np.any(changed & gold_and_purple), (path, 'Katt trim')
    print(f'PASS: {len(DRAW_LISTS)} draw lists at three hues, original geometry, neutral metal, trim and alpha')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=ROOT / 'sf64.o2r')
    parser.add_argument('--mod', required=True, type=Path)
    args = parser.parse_args()
    with ZipFile(args.base) as base, ZipFile(args.mod) as mod:
        verify(base, mod)
