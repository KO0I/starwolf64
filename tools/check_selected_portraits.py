#!/usr/bin/env python3
"""Check the selected website crew in an exported Main Game cartridge and mod."""
import argparse
from pathlib import Path
import struct
import zipfile

from PIL import Image

from check_star_wolf_portraits import check_pixels, segment
from crew_portraits import encode_rgba16
from roster_portraits import PACK, PILOTS, SURFACES


def group_region(image, width, x, y, w, h):
    start = 2 * (width * y + x)
    return b''.join(image[start + row * width * 2:start + (row * width + w) * 2] for row in range(h))


def check(archive, rom, crew):
    art = {name: segment(rom, name) for name in ('ast_common', 'ast_vs_menu', 'ast_map',
                                                  'ast_ending_expert', 'ast_option')}
    authored = {
        'prologue': ('ast_map', 0x3CC80, 96, 'team_prologue.png'),
        'expert': ('ast_ending_expert', 0, 316, 'ending_expert_team.png'),
        'invoice': ('ast_option', 0xE170, 188, 'invoice_team.png'),
        'signature': ('ast_option', 0xE170, 188, 'invoice_team.png'),
    }
    default = tuple(crew) == ('wolf', 'krystal', 'kami', 'panther')
    # The picker lists Fox, Peppy, Slippy, Falco. The cartridge art is indexed
    # by Fox, Falco, Peppy, Slippy, and duplicate hues follow picker order.
    for player, slot in enumerate((0, 2, 3, 1)):
        pilot = crew[player]
        hue = crew[:player].count(pilot)
        prefix = f'roster/{pilot}/v{hue}/'

        def texture(kind):
            resource = archive.read(prefix + kind)
            width, height = SURFACES[kind]
            size = width * height * 2
            if len(resource) != 80 + size or struct.unpack_from('<4I', resource, 64) != (2, width, height, size):
                raise ValueError(f'Invalid texture {prefix + kind}')
            return resource[80:]

        destinations = [('ast_common', (0x50E0, 0x32A0, 0xBAC0, 0xD900)[slot]),
                        ('ast_vs_menu', (0x8EE0, 0x70A0, 0xAD20, 0xCB60)[slot])]
        if slot == 0:
            destinations.append(('ast_common', 0x6F20))
        for stem, offset in destinations:
            for index, frame in enumerate(('portrait', 'portrait-open')):
                pos = offset + 3872 * index
                check_pixels(art[stem][pos:pos + 3872], texture(frame), f'{pilot} {stem} {frame}')

        panels = ([('status', (0, 0x32440, 0x32A60, 0x44180)[slot])] if slot
                  else [('briefing', 0x44820), ('briefing-mouth', 0x46CD0)])
        for kind, pos in panels:
            expected = texture(kind)
            check_pixels(art['ast_map'][pos:pos + len(expected)], expected, pilot + ' ' + kind)

        groups = [('prologue', 24 * slot, 0), ('expert', 79 * slot, 80),
                  ('invoice', (0, 16, 128, 144)[slot], 13)]
        if slot == 0:
            groups.append(('signature', 10, 31))
        for kind, x, y in groups:
            stem, pos, width, filename = authored[kind]
            w, h = SURFACES[kind]
            actual = group_region(art[stem][pos:], width, x, y, w, h)
            if default:
                with Image.open(PACK / filename) as original:
                    expected = encode_rgba16(original.crop((x, y, x + w, y + h)))
            else:
                expected = texture(kind)
            check_pixels(actual, expected, pilot + ' ' + kind)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mod', type=Path, required=True)
    parser.add_argument('--rom', type=Path, required=True)
    parser.add_argument('--crew', nargs=4, choices=PILOTS, required=True)
    args = parser.parse_args()
    with zipfile.ZipFile(args.mod) as archive:
        check(archive, args.rom.read_bytes(), args.crew)
    print('PASS: Main Game radio, Expert, versus, map, prologue, reward and invoice portraits for ' + ', '.join(args.crew))
