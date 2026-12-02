#!/usr/bin/env python3
"""Apply the single-player crew palette to the reverse cartridge's versus UI and weapons."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from build_wolfen import TABLE
from comptool import calculate_crcs
from crew_hud import COLORS, RADAR_OFFSET, radar_bytes

# Versus slots are Wolf, Krystal, Kami, Panther; campaign ally slots differ.
PLAYER_TO_CREW = (0, 3, 2, 1)
PLAYER_COLORS = tuple(COLORS[i] for i in PLAYER_TO_CREW)
ORIGINAL_COLUMNS = (177, 255, 0, 30, 242, 30, 179, 30, 12, 0, 67, 255)
NAME_COLUMNS = (177, 255, 0, 30, 242, 0, 255, 30, 12, 255, 67, 255)


def patch(rom):
    if rom[RADAR_OFFSET:RADAR_OFFSET + 128] != radar_bytes():
        raise ValueError('Expected the reverse ROM single-player crew radar palette')
    changes = []

    def replace(offset, old, new, label):
        actual = rom[offset:offset + len(old)]
        if len(old) != len(new) or actual not in (old, new):
            raise ValueError(f'Unexpected {label} bytes at ROM {offset:#x}')
        rom[offset:offset + len(old)] = new
        changes.append(dict(label=label, offset=offset, bytes=len(new)))

    def colors(addresses, originals, alpha, label):
        for player, (address, original, rgb) in enumerate(zip(addresses, originals, PLAYER_COLORS, strict=True)):
            offset = address - 0x80000000 + 0xC00
            high, low = struct.unpack_from('>II', rom, offset)
            register = high >> 16 & 31
            if high >> 21 != 0x1E0 or low >> 26 != 13 or (low >> 21 & 31) != register or (low >> 16 & 31) != register:
                raise ValueError(f'Expected a LUI/ORI color load at {address:#x}')
            value = int.from_bytes(bytes((*rgb, alpha)), 'big')
            old = struct.pack('>II', high & 0xFFFF0000 | original >> 16,
                              low & 0xFFFF0000 | original & 0xFFFF)
            new = struct.pack('>II', high & 0xFFFF0000 | value >> 16,
                              low & 0xFFFF0000 | value & 0xFFFF)
            replace(offset, old, new, f'{label}-player-{player + 1}')

    colors((0x80039890, 0x800398BC, 0x800398E8, 0x80039914),
           (0xFFFF20FF, 0xFF64C8FF, 0x20FF20FF, 0x2020FFFF), 255, 'laser')
    charge = (0xFFFF2080, 0xFF202080, 0x20FF2080, 0x2020FF80)
    colors((0x80055134, 0x80055158, 0x8005517C, 0x800551A0), charge, 128, 'arwing-charge')
    colors((0x8005590C, 0x80055930, 0x80055954, 0x80055978), charge, 128, 'landmaster-charge')
    colors((0x8003AB2C, 0x8003AB50, 0x8003AB74, 0x8003AB98),
           tuple(value & 0xFFFFFF00 | 255 for value in charge), 255, 'charged-shot-glow')

    columns = tuple(rgb[channel] for channel in range(3) for rgb in PLAYER_COLORS)
    old, new = struct.pack('>12i', *ORIGINAL_COLUMNS), struct.pack('>12i', *columns)
    for offset, label in ((0xD2C98, 'kill-stars'), (0xD2D50, 'hud-player-numbers'),
                          (0xD583C, 'lock-alerts'), (0xD58D8, 'result-kill-markers')):
        replace(offset, old, new, label)

    # This shared versus projectile table supplies the charged laser body.
    replace(0xCA800, bytes((255, 255, 32, 32, 255, 32, 255, 32, 32, 32, 32, 255)),
            bytes(columns), 'charged-shot-body')

    menus = [struct.unpack_from('>4I', rom, TABLE + i * 16) for i in range(64)]
    menu = next((row for row in menus if row[0] == 0xEBFBE0), None)
    if menu is None or menu[3] or menu[2] - menu[1] < 0x27D3C:
        raise ValueError('Expected the reverse ROM uncompressed menu overlay')
    replace(menu[1] + 0x27D0C, struct.pack('>12i', *NAME_COLUMNS), new, 'menu-player-numbers-and-names')
    return dict(players=[dict(name=name, rgb=rgb) for name, rgb in
                            zip(('Wolf', 'Krystal', 'Kami', 'Panther'), PLAYER_COLORS, strict=True)],
                radar='Shared single-player palette and original multiplayer slot mapping; blinking preserved',
                changes=changes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input-rom', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    if args.input_rom.resolve() == args.output.resolve():
        parser.error('Use a separate output path to preserve the input cartridge')
    rom = bytearray(args.input_rom.read_bytes())
    source_hash = hashlib.sha256(rom).hexdigest()
    report = json.loads(args.input_rom.with_suffix('.json').read_text())
    if report.get('rom_sha256') != source_hash or report.get('format') != 'starwolf64-reverse-n64-v2':
        raise ValueError('Input ROM must match its reverse-campaign build metadata')
    report['versus_colors'] = patch(rom)
    struct.pack_into('>II', rom, 0x10, *calculate_crcs(rom))
    report['versus_colors']['input_sha256'] = source_hash
    report['rom_sha256'] = hashlib.sha256(rom).hexdigest()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(rom)
    args.output.with_suffix('.json').write_text(json.dumps(report, indent=2) + '\n')
    print(f'Updated versus colors: {args.output}')


if __name__ == '__main__':
    main()
