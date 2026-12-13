#!/usr/bin/env python3
"""Compare a prepared browser mod and a personalized Main Game cartridge."""
import argparse
from pathlib import Path
import struct
import zipfile

from build_wolfen import TABLE, manifest
from rom_roster_dialogue import LOOKUP_OFFSET, TABLE_OFFSET, TEXT_RAM, TEXT_ROM
from roster_dialogue import GLYPHS, PILOT_NAMES
from wolf_dialogue import RADIO_BASE


def browser_lines(archive, crew):
    lines = {}
    for path in archive.namelist():
        if not path.startswith('ast_radio/gMsg_ID_'):
            continue
        data = archive.read(path)
        count, = struct.unpack_from('<I', data, 64)
        cursor = 68 + count * 2
        version = data[cursor:cursor + 4]
        if version not in (b'CRW1', b'CRW2'):
            continue
        codes = struct.unpack_from(f'<{count}H', data, 68)
        slot, = struct.unpack_from('<H', data, cursor + 4)
        cursor += 6
        for pilot in (PILOT_NAMES[:7] if version == b'CRW1' else PILOT_NAMES):
            size, = struct.unpack_from('<H', data, cursor)
            cursor += 2
            if size and pilot == crew[slot]:
                codes = struct.unpack_from(f'<{size}H', data, cursor)
            cursor += size * 2
        assert cursor == len(data) and codes[-1] == 0, path
        lines[int(path.rsplit('_', 1)[1])] = codes
    return lines


def verify(mod, rom, crew):
    # Message variants use the retail role order. The command line uses picker order.
    fox, peppy, slippy, falco = crew
    with zipfile.ZipFile(mod) as archive:
        lines = browser_lines(archive, (fox, falco, peppy, slippy))
    checkins = {2020: f"{falco} here. I'm fine.", 2030: f'This is {peppy}. All systems go.',
                2040: f"{slippy} here. I'm OK."}
    for message_id, expected in checkins.items():
        visible = ''.join(GLYPHS.get(code, '') for code in lines[message_id])
        assert ' '.join(visible.split()) == expected, (message_id, visible)

    memory = rom.read_bytes()
    virtual, _ = manifest('ast_radio')
    dma = struct.iter_unpack('>4I', memory[TABLE:TABLE + 64 * 16])
    radio, end, compressed = next(row[1:] for row in dma if row[0] == virtual)
    assert not compressed
    relocated = {}
    for cursor in range(TEXT_ROM + TABLE_OFFSET, len(memory), 8):
        original, selected = struct.unpack_from('>II', memory, cursor)
        if original == 0:
            break
        offset = TEXT_ROM + selected - TEXT_RAM
        if struct.unpack_from('>I', memory, offset - 4)[0] == original:
            relocated[original] = offset
    checked = set()
    for cursor in range(radio + LOOKUP_OFFSET, end - 7, 8):
        message_id, address = struct.unpack_from('>iI', memory, cursor)
        if message_id == -1:
            break
        if message_id in lines:
            codes = lines[message_id]
            start = relocated.get(address, radio + address - RADIO_BASE)
            assert struct.unpack_from(f'>{len(codes)}H', memory, start) == codes, message_id
            checked.add(message_id)
    assert checked == lines.keys(), 'Messages missing from Main Game'
    print(f'PASS: {len(checked)} browser and cartridge messages match for {", ".join(crew)}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mod', type=Path, required=True)
    parser.add_argument('--rom', type=Path, required=True)
    parser.add_argument('--crew', required=True, nargs=4, type=str.title, choices=PILOT_NAMES,
                        help='Selected pilots in Fox, Peppy, Slippy, Falco order')
    args = parser.parse_args()
    verify(args.mod, args.rom, args.crew)
