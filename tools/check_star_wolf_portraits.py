#!/usr/bin/env python3
"""Compare Main Game crew portraits with the US v1.1 radio artwork."""
import argparse
import hashlib
from pathlib import Path
import struct
import zipfile

from build_wolfen import ROOT, TABLE, manifest, mio0


# RCID_PIGMA, RCID_LEON and RCID_ANDREW in fox_radio.c use these pairs.
# The mouth timer selects the second 44×44 RGBA16 texture.
ORIGINALS = {
    'pigma': (0x3C80, (
        'f4b81d100b064f37f8913bf8bb1066a299ea0c471c45ea85b62936a1e8b237c4',
        '3f7d1bd3a509638845d3d7222386983e394cc46a541c943aa6606fe9169f9185')),
    'leon': (0x7900, (
        '2eb83b58374ba0960ecab737f3d657e7af6302e670af2c20f9c9e9f780783da2',
        'b6d262f712e2e1b81c4b83779f063fc52db5e5d1cf7d5f93cc51da5a4831dee0')),
    'andrew': (0, (
        '048422a81febb189f323532c810eeb9ca2b94970946460d97a0b3b854ed6679a',
        '49fedc1f9c9f994569c9a9c7dab941dec16ab05348bad5393eebd3d0e7211e2b')),
}
SIZE = 44 * 44 * 2
FRAMES = ('portrait', 'portrait-open')


def segment(rom, name):
    vrom, _ = manifest(name)
    rows = struct.iter_unpack('>4I', rom[TABLE:TABLE + 64 * 16])
    start, end, compressed = next(row[1:] for row in rows if row[0] == vrom)
    return mio0(rom[start:end]) if compressed else rom[start:end]


def check_pixels(actual, expected, description):
    if actual != expected:
        digest = hashlib.sha256(actual).hexdigest()
        raise ValueError(f'{description} has unexpected pixels (SHA-256 {digest})')


def check_mod(path, originals):
    portraits = {}
    with zipfile.ZipFile(path) as archive:
        for (pilot, frame), original in originals.items():
            variants = set()
            for hue in range(4):
                name = f'roster/{pilot}/v{hue}/{frame}'
                resource = archive.read(name)
                pixels = resource[80:]
                if struct.unpack_from('<4I', resource, 64) != (2, 44, 44, SIZE) or len(pixels) != SIZE:
                    raise ValueError(f'{name} is not 44×44 RGBA16')
                if hue == 0:
                    check_pixels(pixels, original, name)
                elif any((a ^ b) & 1 for a, b in zip(pixels[1::2], original[1::2])):
                    raise ValueError(f'{name} changed transparency from the retail portrait')
                variants.add(pixels)
                portraits[pilot, frame, hue] = pixels
            if len(variants) != 4:
                raise ValueError(f'{pilot}/{frame} is missing distinct duplicate hues')
    return portraits


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=ROOT / 'Star Fox 64 (U) (V1.1) [!].z64')
    parser.add_argument('--mod', type=Path, help='check roster resources in a prepared wolfen.o2r')
    parser.add_argument('--rom', type=Path, help='check a personalized Main Game .z64')
    parser.add_argument('--crew', nargs=4, help='selected pilots in launch order for --rom')
    args = parser.parse_args()
    if bool(args.rom) != bool(args.crew):
        parser.error('--rom and --crew must be supplied together')
    stock = segment(args.base.read_bytes(), 'ast_star_wolf')
    originals = {}
    for pilot, (start, hashes) in ORIGINALS.items():
        for index, (frame, expected) in enumerate(zip(FRAMES, hashes)):
            offset = start + index * SIZE
            pixels = stock[offset:offset + SIZE]
            if hashlib.sha256(pixels).hexdigest() != expected:
                raise ValueError(f'Retail {pilot}/{frame} does not match US v1.1')
            originals[pilot, frame] = pixels
    print('PASS: six original US v1.1 Pigma, Leon and Andrew portrait frames')
    portraits = {(pilot, frame, 0): pixels for (pilot, frame), pixels in originals.items()}
    if args.mod:
        portraits = check_mod(args.mod, originals)
        print(f'PASS: original radio frames and distinct duplicate hues in {args.mod}')
    if args.rom:
        if not set(args.crew).intersection(ORIGINALS):
            parser.error('--crew must include Pigma, Leon or Andrew (lowercase pilot names)')
        rom = args.rom.read_bytes()
        common = segment(rom, 'ast_common')
        versus = segment(rom, 'ast_vs_menu')
        radio = segment(rom, 'ast_radio')
        for slot, pilot in enumerate(args.crew):
            label = (0x10CC, 0x10D4, 0x10DC, 0x617C)[slot]
            if radio[label:label + 8].rstrip(b'\0') != pilot.upper().encode():
                raise ValueError(f'Wrong speaker name for slot {slot + 1} ({pilot})')
            if pilot not in ORIGINALS:
                continue
            hue = args.crew[:slot].count(pilot)
            if hue and not args.mod:
                parser.error('provide --mod for the selected duplicate pilot hues')
            locations = [(common, (0x50E0, 0x32A0, 0xBAC0, 0xD900)[slot]),
                         (versus, (0x8EE0, 0x70A0, 0xAD20, 0xCB60)[slot])]
            if slot == 0:
                locations.append((common, 0x6F20))  # Expert player radio portrait
            for data, start in locations:
                for index, frame in enumerate(FRAMES):
                    pos = start + index * SIZE
                    check_pixels(data[pos:pos + SIZE], portraits[pilot, frame, hue],
                                 f'Slot {slot + 1} {pilot}/{frame} at {pos:#x}')
        print(f'PASS: selected names and original Star Wolf radio / versus portraits in {args.rom}')


if __name__ == '__main__':
    main()
