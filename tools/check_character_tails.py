#!/usr/bin/env python3
"""Check tail attachments and rearward tips in the installed native run resources."""
import json
import struct
import xml.etree.ElementTree as ET
import zipfile

import numpy as np
from scipy.spatial import cKDTree

from build_wolfen import ROOT, crc64
from site_character_title_poses import rotation


SLOTS = {'wolf': 'Fox', 'panther': 'Falco', 'krystal': 'Peppy', 'kami': 'Slippy'}
RUNS = {'wolf': 'D_versus_301CFEC', 'panther': 'D_versus_301C3A8',
        'krystal': 'D_versus_301D888', 'kami': 'D_versus_301E19C'}


def native_rotations(archive, names, skeleton_path, animation_path, pelvis):
    data = archive.read(skeleton_path)
    count = struct.unpack_from('<I', data, 64)[0]
    hashes = struct.unpack_from(f'<{count}Q', data, 68)
    index = {value: i for i, value in enumerate(hashes)}
    limbs = [struct.unpack_from('<Q3f3hQQ', archive.read(names[value]), 64) for value in hashes]
    parents = [None] * count
    for parent, limb in enumerate(limbs):
        child = limb[-1]
        while child:
            i = index[child]; parents[i] = parent; child = limbs[i][-2]
    chain = []
    i = pelvis
    while i is not None:
        chain.append(i); i = parents[i]
    chain.reverse()
    data = archive.read(animation_path)
    frames, limb_count, joint_count = struct.unpack_from('<hhI', data, 64)
    keys = np.frombuffer(data, '<u2', count=joint_count * 6, offset=72).reshape(-1, 6)
    offset = 72 + joint_count * 12
    sample_count = struct.unpack_from('<I', data, offset)[0]
    samples = np.frombuffer(data, '<u2', count=sample_count, offset=offset + 4)
    assert limb_count == count and joint_count == count + 1
    result = []
    for frame in range(frames):
        matrix = np.eye(3)
        for limb in chain:
            key = keys[limb + 1]
            angles = [float(samples[int(key[2 * axis + 1]) +
                                   (frame if frame < int(key[2 * axis]) else 0)]) * 2 * np.pi / 65536
                      for axis in range(3)]
            matrix = matrix @ rotation(np.asarray(angles))
        result.append(matrix)
    return np.asarray(result)


def native_vertices(archive, names, path):
    data = archive.read(path)
    cursor, scale = 88, 1.
    stack, vertices = [], []
    while cursor < len(data):
        command, argument = struct.unpack_from('<II', data, cursor); cursor += 8
        opcode = command >> 24
        if opcode in (0x20, 0x31, 0x32):
            high, low = struct.unpack_from('<II', data, cursor); cursor += 8
            resource = archive.read(names[high << 32 | low])
            if opcode == 0x31:
                matrix = ET.fromstring(resource).find('Matrix')
                value = struct.unpack_from('<f', archive.read(matrix.get('Path')), 64)[0]
                stack.append(scale); scale *= value
            elif opcode == 0x32:
                count = struct.unpack_from('<I', resource, 64)[0]
                current = np.array([struct.unpack_from('<3h', resource, 68 + i * 16)
                                    for i in range(count)]) * scale
                vertices.extend(current)
        elif opcode in (0xB1, 0xBF):
            encoded = [command & 0xFFFFFF, argument] if opcode == 0xB1 else [argument]
            for face in encoded:
                xyz = current[[(face >> shift & 255) // 2 for shift in (16, 8, 0)]]
                assert np.linalg.norm(np.cross(xyz[1] - xyz[0], xyz[2] - xyz[0])) > 1e-8, path + ': packed tail/pelvis triangle collapsed'
        elif opcode == 0xBD:
            scale = stack.pop()
    assert not stack and vertices
    return np.asarray(vertices)


def rgb_texture(archive, entry):
    data = archive.read(entry['path'])
    kind, width, height, size = struct.unpack_from('<4I', data, 64)
    if kind == 3:
        packed = np.frombuffer(data[80:80 + size], np.uint8)
        ids = np.stack([packed >> 4, packed & 15], axis=-1).reshape(-1)
        palette = archive.read(entry['palette'])
        pixels = np.frombuffer(palette[80:112], '>u2')[ids]
    else:
        assert kind == 2
        pixels = np.frombuffer(data[80:80 + size], '>u2')
    rgb = np.stack([((pixels >> shift) & 31) * 255 // 31 for shift in (11, 6, 1)], axis=-1)
    return rgb[pixels & 1 == 1]


def main():
    report = json.loads((ROOT / 'build-cmake/character-assets.json').read_text())
    frames_checked = 0
    with zipfile.ZipFile(ROOT / 'build-cmake/mods/wolfen.o2r') as archive:
        names = {crc64(name): name for name in archive.namelist()}
        for rig in report['bodies']:
            character, variant = rig['character'], rig['variant']
            alignment = rig['tail_alignment']
            assert alignment['retained_root_vertices'] == alignment['source_root_vertices']
            assert alignment['attachment_max_displacement'] < 1e-6
            pelvis = alignment['pelvis_ordinal']
            points = native_vertices(archive, names, f'characters/{character}/{variant}/limb_{pelvis:02d}')
            tree = cKDTree(points)
            errors, matched = tree.query(np.asarray(alignment['far_end_bone_local']))
            assert errors.max() < .9, (character, variant, 'tail tip missing from packed vertices', errors)
            roots = np.asarray(alignment['root_bone_local'])
            assert tree.query(roots)[0].max() < .9, (character, variant, 'packed attachment missing')
            if variant == 'title':
                animation = f'ast_title/a{SLOTS[character]}RunningAnim'
            else:
                animation = f'ast_versus/{RUNS[character]}'
            rotations = native_rotations(archive, names, rig['skeleton'], animation, pelvis)
            delta = points[matched] - np.asarray(alignment['pivot_bone_local'])
            moving = np.einsum('fij,nj->fni', rotations, delta)
            # fox_play.c moves along actor-local +Z, using the same actor rotation as the draw.
            assert moving[:, :, 2].max() < 0, (character, variant, 'tail end points ahead of travel')
            frames_checked += len(rotations)
            print(f'{character}/{variant}: {len(rotations)} run frames, '
                  f'rearmost margin {-moving[:, :, 2].max():.2f}, full attachment retained')
        foreheads = [rig['forehead_jewelry'] for rig in report['bodies'] if rig['character'] == 'krystal']
        foreheads.append(report['pilot_heads']['krystal']['forehead_jewelry'])
        for forehead in foreheads:
            colors = np.concatenate([rgb_texture(archive, entry) for entry in forehead['native_textures']])
            red = (colors[:, 0] > 140) & (colors[:, 1] < 120) & (colors[:, 2] < 140)
            gold = (colors[:, 0] > 160) & (colors[:, 1] > 110) & (colors[:, 2] < 120)
            assert red.any() and gold.any(), 'Forehead ornament disappeared during texture packing'
    print(f'PASS: packed tail geometry trails travel through {frames_checked} native run frames; '
          'all source attachment roots retained; all three forehead textures retain red and gold')


if __name__ == '__main__':
    main()
