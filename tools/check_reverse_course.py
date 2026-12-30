#!/usr/bin/env python3
"""Verify the built Venom course against the supplied retail object schedule."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import struct

from build_bolse_rom import raw_segment
from build_wolfen import manifest

ROOT = Path(__file__).resolve().parents[1]


def rows(data, offset):
    result = []
    while True:
        row = struct.unpack_from('>f7h2x', data, offset)
        if row[7] <= 0:
            return result
        result.append(row)
        offset += 20


def verify(rom_path, base_path, source):
    meta = json.loads(rom_path.with_suffix('.json').read_text())
    rom = rom_path.read_bytes()
    raw, _ = raw_segment(base_path.read_bytes(), manifest('ast_venom_1')[0])
    original = rows(raw, 0x7E74)
    actual = rows(rom, meta['campaign_rom'] + meta['campaign_symbols']['sCourseObjects'] - meta['campaign_ram'])
    controls = [r for r in original if r[7] in (328, 329, 330)]
    playable = original[:-19]
    assert all(r[7] == 128 and r[5] == 90 for r in original[-19:])
    kept = [r for r in playable if r[7] not in (328, 329, 330)]
    assert Counter(r[7] for r in actual) == Counter(r[7] for r in kept), 'Retail encounters lost'
    endpoint = max(r[0] + 3000 - r[1] for r in playable)
    assert len(actual) == 1628 and sum(r[7] >= 1000 for r in actual) == 823
    assert all(a[0] <= b[0] for a, b in zip(actual, actual[1:])), 'Object stream is not ordered'
    # Every original object retains its position under the 180-degree world
    # transform. Golemech alone moves to the opening of the reversed corridor.
    transformed = defaultdict(list)
    for row in actual:
        transformed[(row[2], row[3], row[7])].append(row[0] + 3000 - row[1])
    for z, dz, x, y, rx, ry, rz, ident in kept:
        expected = 3000 if ident == 319 else endpoint - (z + 3000 - dz)
        candidates = transformed[(-x, y, ident)]
        closest = min(candidates, key=lambda distance: abs(distance - expected))
        assert abs(closest - expected) < 1.1, (ident, closest, expected)
        candidates.remove(closest)

    groups = []
    for row in sorted(controls, key=lambda r: r[0] + 3000 - r[1]):
        distance = row[0] + 3000 - row[1]
        if not groups or distance - groups[-1][0] > 1000:
            groups.append((distance, []))
        groups[-1][1].append(row)
    lanes, paths, reverse_edges = {0}, {0: 1}, []
    for _, group in groups:
        edges = []
        for lane in lanes:
            matches = [r for r in group if abs(r[2] - lane) < 100]
            assert len(matches) <= 1
            if not matches:
                exits = [lane]
            else:
                r = matches[0]
                width = r[6] * 100
                exits = [lane-width, lane+width] if r[7] == 328 else [lane + (-width if r[7] == 329 else width)]
            edges.extend((lane, target) for target in exits)
        end = max(r[0] + 3000 - r[1] + r[6] * 100 * .05 * 40 for r in group)
        reverse_edges.append((end, {(-b, -a) for a, b in edges}))
        counts = defaultdict(int)
        for a, b in edges:
            counts[b] += paths[a]
        lanes, paths = set(counts), counts
    assert paths == {0: 17}, paths
    text = source.read_text().split('static const ReverseJunction sJunctions[] = {', 1)[1].split('};', 1)[0]
    entries = [tuple(map(float, m)) for m in re.findall(r'\{([\d.]+)f,\s*(-?\d+),\s*(-?\d+),\s*(-?\d+),\s*(-?\d+)\}', text)]
    for end, expected in reverse_edges:
        selected = [r for r in entries if abs(r[0] - end) < .1]
        mapped = {int(r[1]): set(map(int, r[2:])) for r in selected}
        actual_edges = {(a, b) for a in {a for a, _ in expected} for b in mapped.get(a, {a})}
        assert actual_edges == expected, (end, actual_edges, expected)
    return dict(objects=len(actual), enemy_scripts=823, junctions=len(groups), complete_routes=17,
                course_endpoint=endpoint, passed=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rom', type=Path, default=ROOT/'build/rom/starwolf64-reverse.z64')
    parser.add_argument('--base-rom', type=Path, default=ROOT/'Star Fox 64 (U) (V1.1) [!].z64')
    args = parser.parse_args()
    print(json.dumps(verify(args.rom, args.base_rom, ROOT/'tools/n64/reverse/venom_course.c'), indent=2))
