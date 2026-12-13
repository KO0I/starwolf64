#!/usr/bin/env python3
"""Check compiled roster eye layers and Leon's standing height in a mod archive."""
import argparse
from pathlib import Path
import struct
import xml.etree.ElementTree as ET
import zipfile

import numpy as np

from build_wolfen import crc64
from site_character_title_poses import rotation

ROOT = Path(__file__).resolve().parents[1]
DECAL = 0x552D58
OPAQUE = (0x552078, 0x553078)
# Approved face overlays: Leon's pupils/nostrils, Andrew's eyes, and Pigma's goggles/eyes/lids.
FACES = (('leon', 25, 14), ('andrew', 19, 14), ('pigma', 17, 54))


def commands(data):
    assert data[4:8] == b'TLDO', 'Expected a native display list'
    cursor = 88
    while cursor + 8 <= len(data):
        command, argument = struct.unpack_from('<II', data, cursor)
        cursor += 8
        resource = None
        if command >> 24 in (0x20, 0x31, 0x32):
            high, low = struct.unpack_from('<II', data, cursor)
            resource = high << 32 | low
            cursor += 8
        yield command, argument, resource


def check_face(data, path, expected):
    mode, alpha, opaque, decals = None, 0, 0, 0
    for command, argument, _ in commands(data):
        if command == 0xB900031D:
            mode = argument
        elif command == 0xB9000002:
            alpha = argument
        elif command >> 24 in (0xB1, 0xBF):
            count = 2 if command >> 24 == 0xB1 else 1
            if mode == DECAL:
                assert opaque, f'{path}: eye layer draws before its opaque head'
                assert not alpha, f'{path}: eye decal uses masked alpha'
                decals += count
            else:
                assert mode in OPAQUE, f'{path}: unexpected head depth mode {mode!r}'
                assert not decals, f'{path}: opaque geometry draws over eye layers'
                opaque += count
    assert decals == expected, f'{path}: expected {expected} eye decal triangles, found {decals}'


def leon_bounds(archive, names, variant):
    """Decode the emitted idle pose and vertices, including precision matrix wrappers."""
    prefix = f'roster/leon/v{variant}'
    skeleton = archive.read(prefix + '/skeleton')
    count = struct.unpack_from('<I', skeleton, 64)[0]
    limbs = struct.unpack_from('<' + 'Q' * count, skeleton, 68)
    ordinals = {value: index for index, value in enumerate(limbs)}
    animation = archive.read('roster/leon/idle')
    frames, animated_limbs, joints = struct.unpack_from('<hhI', animation, 64)
    assert frames > 0 and animated_limbs == count and joints == count + 1
    samples = 72 + joints * 12 + 4
    angles = []
    # CrewRoster_DrawRig uses mode 1: skeleton root position, then animated limb rotations.
    for joint in range(1, joints):
        keys = struct.unpack_from('<6H', animation, 72 + joint * 12)
        angles.append(np.array([struct.unpack_from('<H', animation, samples + 2 * keys[axis])[0]
                                for axis in (1, 3, 5)]) * (2 * np.pi / 65536))
    points = []

    def draw(display_list, world):
        stack = [np.eye(4)]
        for command, _, resource in commands(archive.read(names[display_list])):
            opcode = command >> 24
            if opcode == 0x31:
                wrapper = ET.fromstring(archive.read(names[resource]))
                matrix = wrapper.find('Matrix')
                assert matrix is not None and matrix.attrib['Param'] == 'G_MTX_PUSH'
                values = struct.unpack_from('<16f', archive.read(matrix.attrib['Path']), 64)
                stack.append(stack[-1] @ np.asarray(values).reshape(4, 4))
            elif opcode == 0xBD:
                assert len(stack) > 1, 'Unbalanced precision matrix pop'
                stack.pop()
            elif opcode == 0x32:
                vertices = archive.read(names[resource])
                length = struct.unpack_from('<I', vertices, 64)[0]
                xyz = np.array([struct.unpack_from('<3h', vertices, 68 + index * 16)
                                for index in range(length)])
                points.append((np.c_[xyz, np.ones(length)] @ (world @ stack[-1]).T)[:, :3])
        assert len(stack) == 1, 'Unbalanced precision matrix push'

    def visit(limb, parent):
        data = struct.unpack_from('<Q3f3hQQ', archive.read(names[limb]), 64)
        display_list, sibling, child = data[0], data[-2], data[-1]
        local = np.eye(4)
        local[:3, :3] = rotation(angles[ordinals[limb]])
        local[:3, 3] = data[1:4]
        world = parent @ local
        if display_list:
            draw(display_list, world)
        if child:
            visit(child, world)
        if sibling:
            visit(sibling, parent)

    visit(limbs[0], np.eye(4))
    vertices = np.concatenate(points)
    return float(np.ptp(vertices[:, 1])), float(vertices[:, 1].min())


def check_archive(path):
    with zipfile.ZipFile(path) as archive:
        for pilot, head_limb, expected in FACES:
            for variant in range(4):
                prefix = f'roster/{pilot}/v{variant}'
                for suffix in (f'geometry/{head_limb}', 'head'):
                    name = prefix + '/' + suffix
                    check_face(archive.read(name), name, expected)
        names = {crc64(name): name for name in archive.namelist()}
        heights = []
        for variant in range(4):
            height, feet = leon_bounds(archive, names, variant)
            assert 450 < height < 470, f'Leon hue {variant}: standing height is {height:.3f}'
            assert abs(feet) < 1, f'Leon hue {variant}: feet are at {feet:.3f}'
            heights.append(height)
        assert max(heights) - min(heights) < .01, 'Leon hue variants have different heights'
    print(f'PASS: {len(FACES) * 8} body/cockpit face lists preserve eye depth; '
          f'all four Leon hues stand {heights[0]:.3f} units tall with grounded feet')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', nargs='?', type=Path, default=ROOT / 'build-cmake/mods/wolfen.o2r')
    check_archive(parser.parse_args().archive)


if __name__ == '__main__':
    main()
