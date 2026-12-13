#!/usr/bin/env python3
"""Verify materials on the actual Story and Versus Landmaster meshes in both game formats."""
import argparse
from collections import Counter
from pathlib import Path
import struct
import zipfile

from build_wolfen import ROOT, commands, manifest
from landmaster_assets import ARMOR, BLUE, INSIGNIA_PANEL, VERSUS_INSIGNIA_PANEL, VERSUS_INSIGNIA_UVS, segment


def rgb(pixel):
    return pixel >> 11, (pixel >> 6) & 31, (pixel >> 1) & 31


def verify(clean, archive, rom):
    for stem, roots in (('ast_landmaster', ('aLandmasterModelDL', 'aLandmasterCanonDL')),
                        ('ast_versus', ('aVsLandmasterModelDL', 'aVsLandmasterCanonDL'))):
        virtual, fields = manifest(stem)
        stock = segment(clean, virtual)[3]
        final = segment(rom, virtual)[3]
        if stem == 'ast_versus':
            for path, (offset, _, expected) in VERSUS_INSIGNIA_UVS.items():
                vertices = archive.read(path)[68:]
                for i, uv in enumerate(expected):
                    start = offset + 16 * i
                    assert final[start:start + 10] == stock[start:start + 10], path
                    assert final[start + 12:start + 16] == stock[start + 12:start + 16], path
                    assert struct.unpack_from('>h', final, start + 10)[0] == uv, path
                    assert struct.unpack_from('<h', vertices, 16 * i + 10)[0] == uv, path
        if stem == 'ast_landmaster':
            # Both lives counters use this CI4 image and its eight-entry palette.
            icon = int(fields['aLandmasterLifeIconTex']['offset'], 16) & 0xFFFFFF
            palette = int(fields['aLandmasterLifeIconTLUT']['offset'], 16) & 0xFFFFFF
            assert final[icon:icon + 128] == stock[icon:icon + 128]
            old = struct.unpack_from('>8H', stock, palette)
            new = struct.unpack_from('>8H', final, palette)
            assert archive.read(f'{stem}/aLandmasterLifeIconTLUT')[80:] == struct.pack('>8H', *new)
            for i, (before, after) in enumerate(zip(old, new)):
                if i in (4, 5, 6):
                    r, g, b = rgb(before)
                    assert b > max(r, g) and rgb(after) == (b, g, r)
                    assert before & 1 == after & 1
                else:
                    assert before == after
            print('Red Landmaster life icon verified in cartridge and browser assets')
        by_offset = {int(f['offset'], 16) & 0xFFFFFF: name for name, f in fields.items() if 'offset' in f}
        textures = set()
        for root in roots:
            addr = int(fields[root]['offset'], 16) & 0xFFFFFF
            display_list = commands(final, addr)
            assert commands(stock, addr) == display_list, root
            textures.update(by_offset[arg & 0xFFFFFF] for op, arg in display_list if op >> 24 == 0xFD)
        paint = set(ARMOR[stem]) | {BLUE[stem]}
        assert paint <= textures
        for name in textures:
            field = fields[name]
            start = int(field['offset'], 16) & 0xFFFFFF
            size = 2 * int(field['width']) * int(field['height'])
            before, after = stock[start:start + size], final[start:start + size]
            path = f'{stem}/{name}'
            if name not in paint:
                assert before == after, path
                if path in archive.namelist():
                    assert archive.read(path)[80:] == before, path
                continue
            asset = archive.read(path)
            assert struct.unpack_from('<4I', asset, 64) == (2, int(field['width']), int(field['height']), size)
            assert asset[80:] == after and after != before, path
            old = struct.unpack(f'>{size // 2}H', before)
            new = struct.unpack(f'>{size // 2}H', after)
            assert all((a & 1) == (b & 1) for a, b in zip(old, new))
            assert len(set(new)) > 4, path
            dominant, _ = Counter(old).most_common(1)[0]
            r, g, b = rgb(new[old.index(dominant)])
            if name == BLUE[stem]:
                assert r > max(g, b) * 2, path
            else:
                assert b >= r > g and sum((r, g, b)) < sum(rgb(dominant)), path
            if name == INSIGNIA_PANEL:
                assert any(rgb(p)[0] - rgb(p)[1] > 6 for p in old), 'missing stock decal'
                assert all(rgb(p)[0] - rgb(p)[1] <= 6 for p in new), 'stock insignia remains'
                for row in (23, 24):
                    assert all(new[row * 64 + x] == new[row * 64 + 6] for x in range(16, 45)), 'panel seam interrupted'
            if name in (INSIGNIA_PANEL, VERSUS_INSIGNIA_PANEL):
                width = int(field['width'])
                emblem = [divmod(i, width) for i, pixel in enumerate(new) if rgb(pixel) == (29, 28, 30)]
                assert len(emblem) > (20 if name == INSIGNIA_PANEL else 5), 'Star Wolf mark is missing'
                assert all((1 <= y < 23 and 15 <= x < 48) if name == INSIGNIA_PANEL else
                           (5 <= y < 15 and 2 <= x < 14) for y, x in emblem), 'mark escaped its panel'
            if name.endswith('3001680'):
                assert all(a == b for a, b in zip(old, new) if rgb(a)[1] > rgb(a)[0]), 'cyan optic'
        print(f'{stem}: painted {len(paint)} original textures shared by the hull and cannon; '
              f'{len(textures) - len(paint)} other mesh textures retained')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=ROOT / 'Star Fox 64 (U) (V1.1) [!].z64')
    parser.add_argument('--rom', required=True, type=Path)
    parser.add_argument('--mod', required=True, type=Path)
    args = parser.parse_args()
    with zipfile.ZipFile(args.mod) as archive:
        verify(args.base.read_bytes(), archive, args.rom.read_bytes())
