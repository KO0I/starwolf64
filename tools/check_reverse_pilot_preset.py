#!/usr/bin/env python3
"""Check the built ROM preset and run its actual C resolver and badge emitter on the host."""
import argparse
import ctypes
import hashlib
import itertools
import json
from pathlib import Path
import struct
import subprocess
import tempfile

from build_bolse_rom import raw_segment
from build_wolfen import commands, manifest

ROOT = Path(__file__).resolve().parents[1]
RGB = ((255, 30, 0), (90, 90, 255), (0, 220, 160), (255, 220, 0))
CREW = (0, 3, 2, 1)


def verify(rom_path):
    rom = rom_path.read_bytes()
    report = json.loads(rom_path.with_suffix('.json').read_text())
    assert report['rom_sha256'] == hashlib.sha256(rom).hexdigest()
    preset = report['campaign']['local_coop']['pilot_preset']
    offset = preset['rom_offset']
    assert preset['ram_address'] == report['campaign_symbols']['gCoopPilotPreset']
    assert offset == report['campaign_rom'] + preset['ram_address'] - report['campaign_ram']
    assert offset > 0x101000, 'Preset edits must be outside the N64 header checksum range'
    assert preset['byte_length'] == 12 and preset['pilot_ids_offset'] == 8
    assert rom[offset:offset + 12] == struct.pack('>II4B', 0x4350494C, 1, 0, 1, 2, 3)
    common, _ = raw_segment(rom, manifest('ast_common')[0])
    marks = struct.unpack_from('>4I', rom, 0xCAF54)
    streams = [commands(common, address & 0xFFFFFF) for address in marks]
    palettes = []
    palette_addresses = []
    for stream in streams:
        assert len(stream) == 19 and stream[-1][0] == 0xB8000000
        addresses = [w1 for w0, w1 in stream if w0 == 0xFD100000]
        assert len(addresses) == 1
        palette_addresses.append(addresses[0])
        palettes.append(struct.unpack_from('>16H', common, addresses[0] & 0xFFFFFF))

    source = (ROOT / 'tools/n64/reverse/coop.c').read_text()
    resolver = source[source.index('typedef struct {\n    u32 magic, version;'):source.index('bool Coop_Enabled(void)')]
    badge = source[source.index('static void drawCrewMark('):source.index('static void drawTeammateMarks(')]
    streams_c = ',\n'.join('{' + ','.join('{{%#x,%#x}}' % pair for pair in stream) + '}' for stream in streams)
    palettes_c = ',\n'.join('{' + ','.join(map(str, palette)) + '}' for palette in palettes)
    marks_c = ','.join('(Gfx*)(uintptr_t)%#x' % address for address in marks)
    palette_addresses_c = ','.join(hex(address) for address in palette_addresses)
    harness = '''#include <stdint.h>
#include <stdbool.h>
#include <stdlib.h>
typedef uint32_t u32; typedef uint16_t u16; typedef uint8_t u8; typedef int32_t s32;
typedef struct { struct { u32 w0, w1; } words; } Gfx;
#define G_ENDDL (-72)
''' + resolver + f'''
static Gfx streams[4][32] = {{{streams_c}}};
static u16 palettes[4][16] = {{{palettes_c}}};
Gfx* sCoopCrewMarkDLs[4] = {{{marks_c}}};
static u32 paletteAddresses[4] = {{{palette_addresses_c}}};
Gfx output[64]; Gfx* gMasterDisp = output;
static void* segmented(uintptr_t address) {{
    for (int i = 0; i < 4; i++) {{
        if (address == (uintptr_t)sCoopCrewMarkDLs[i]) return streams[i];
        if (address == paletteAddresses[i]) return palettes[i];
    }}
    abort();
}}
#define SEGMENTED_TO_VIRTUAL(value) segmented((uintptr_t)(value))
''' + badge + '''
int Check_Draw(int slot) { gMasterDisp = output; drawCrewMark(slot); return gMasterDisp - output; }
u16* Check_Palette(int slot) { return markerPalettes[slot]; }
'''
    with tempfile.TemporaryDirectory(prefix='reverse-pilots-') as temporary:
        build = Path(temporary)
        (build / 'check.c').write_text(harness)
        subprocess.run(['cc', '-std=c11', '-shared', '-fPIC', '-Wall', '-Wextra', '-Werror',
                        '-Wno-unused-variable', '-Wno-pointer-to-int-cast', '-Wno-sign-compare',
                        str(build / 'check.c'), '-o', str(build / 'check.so')], check=True)
        lib = ctypes.CDLL(str(build / 'check.so'))
        block = (ctypes.c_uint32 * 3).in_dll(lib, 'gCoopPilotPreset')
        raw_ids = (ctypes.c_uint8 * 4).from_address(ctypes.addressof(block) + 8)
        ids = (ctypes.c_uint8 * 4).in_dll(lib, 'gCoopPilotIds')
        colors = ((ctypes.c_uint8 * 3) * 4).in_dll(lib, 'gCoopPilotColors')
        output = ((ctypes.c_uint32 * 2) * 64).in_dll(lib, 'output')
        lib.Check_Palette.restype = ctypes.POINTER(ctypes.c_uint16)
        for choices in itertools.product(range(4), repeat=4):
            raw_ids[:] = choices
            lib.Coop_ApplyPilotPreset()
            assert tuple(ids) == choices
            actual_colors = [tuple(color) for color in colors]
            assert len(set(actual_colors)) == 4, choices
            for slot, pilot in enumerate(choices):
                if pilot not in choices[:slot]:
                    assert actual_colors[slot] == RGB[pilot], choices
                assert lib.Check_Draw(slot) == 18
                expected = streams[CREW[pilot]][:-1]
                for index, pair in enumerate(expected):
                    assert output[index][0] == pair[0]
                    if pair[0] != 0xFD100000:
                        assert output[index][1] == pair[1], 'Badge glyph must follow selected pilot'
                palette = lib.Check_Palette(slot)
                r, g, b = actual_colors[slot]
                assert palette[0] == (r >> 3) << 11 | (g >> 3) << 6 | (b >> 3) << 1 | 1
                assert tuple(palette[1:16]) == palettes[CREW[pilot]][1:16], 'Preserve glyph and outline colors'
            lib.Coop_ApplyPilotPreset()
            assert actual_colors == [tuple(color) for color in colors], 'Reapplying must preserve colors'
        for slot in range(4):
            for invalid in range(4, 256):
                raw_ids[:] = (3, 2, 1, 0)
                raw_ids[slot] = invalid
                lib.Coop_ApplyPilotPreset()
                expected = [3, 2, 1, 0]
                expected[slot] = slot
                assert list(ids) == expected
        for magic, version in ((0, 1), (0x4350494C, 0), (0x4350494C, 2)):
            block[0], block[1] = magic, version
            raw_ids[:] = (3, 3, 3, 3)
            lib.Coop_ApplyPilotPreset()
            assert list(ids) == [0, 1, 2, 3]
            assert [tuple(color) for color in colors] == list(RGB)
    print('PASS 256 pilot combinations, 1,008 invalid IDs, invalid headers, badge glyph/palette consistency, ROM descriptor')
    print(json.dumps(preset, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rom', type=Path, default=ROOT / 'build/rom/starwolf64-reverse-pilots.z64')
    verify(parser.parse_args().rom)
