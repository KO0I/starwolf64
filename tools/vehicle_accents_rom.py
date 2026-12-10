"""Link alternate paint into the original Wolfen and Landmaster display lists."""
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import struct

from build_wolfen import TABLE, manifest
from comptool import file_names_us
from landmaster_assets import BLUE, segment
from vehicle_accents import tint_texture, tint_vertices

# Two banks between the Reverse flight module and campaign, one above its
# campaign BSS. Main Game's selected dialogue bank ends at 0x807a8000.
BANK_BYTES = 0x4000
ACCENT_ROM = 0x1FE4000
TABLES = (0x8002DCC0, 0x80718000, 0x8071C000, 0x807AB000)
ACTIVE = 0x8002DC80
# Order is shared with the skeletal limb remapper and fixed retail draw sites.
ROOTS = {
    'ast_arwing': (0x03009B60, 0x0300F438, 0x0300FA28, 0x03014BF0, 0x03015120),
    'ast_enmy_planet': (0x040018A0,),
    'ast_enmy_space': (0x04003BD0, 0x04007870),
    'ast_versus': (0x0300EE80, 0x03010A90, 0x03011470, 0x0300D550, 0x0300FB80),
    'ast_landmaster': (0x03000090, 0x03004680),
}
ORIGINAL = tuple(address for group in ROOTS.values() for address in group)



# US 1.1 Object_SetInfo calls in the retail formation initializers. At each
# site the role is still in the original stack argument or the loop's s2.
ROLE_BASE = 0x8002D940
ARG34, ARG2C, ARG54, INDEX_S2, REVERSE_S2, SECTOR_Z, KATINA_FLEE = (
    ROLE_BASE + offset for offset in (0, 0x10, 0x20, 0x30, 0x40, 0x60, 0x80))
ARG6C, REVERSE_2C, TITANIA_START, TITANIA_END, MACBETH, PLAYER = (
    ROLE_BASE + offset for offset in (0xC0, 0xD0, 0xE0, 0x100, 0x110, 0x140))
FORMATION_SITES = {
    'ovl_i1': ((0x82FC, ARG2C), (0x9BEC, ARG6C)),  # Corneria
    'ovl_i2': ((0x530C, ARG34), (0x6A9C, ARG34), (0xC498, ARG34), (0xD13C, ARG6C)),  # Meteo, Sector X
    'ovl_i3': ((0x63B8, ARG54), (0x7810, ARG54), (0x19B8C, REVERSE_2C), (0x20398, REVERSE_S2)),  # Area 6 and Solar
    'ovl_i4': ((0x1C74, ARG34), (0x76AC, ARG2C), (0x83DC, ARG2C), # Fortuna, Bolse
               (0xF9D0, ARG2C), (0xFAB4, KATINA_FLEE), (0xFCE8, INDEX_S2), (0x142E4, SECTOR_Z), (0x15110, ARG34)),
    'ovl_i5': ((0x134, TITANIA_START), (0xCD0, TITANIA_END), (0x27E44, MACBETH), (0x2C11C, MACBETH)),
    'ovl_i6': ((0x106FC, PLAYER), (0x17890, REVERSE_S2), (0x19264, ARG34)),  # Sector Y
}


def role_call(data, offset, entry):
    if struct.unpack_from('>I', data, offset)[0] != 0x0C0184AE:
        raise ValueError(f'Unexpected crew formation setup at {offset:#x}')
    struct.pack_into('>I', data, offset, 0x0C000000 | ((entry & 0x0FFFFFFF) >> 2))


def patch_formations(rom, cursor):
    for address, entry in ((0x48D78, ARG34), (0x49A4C, ARG2C), (0x4A7F8, ARG34)):
        role_call(rom, address + 0xC00, entry)
    for stem, sites in FORMATION_SITES.items():
        virtual = struct.unpack_from('>I', rom, TABLE + 16 * file_names_us.index(stem))[0]
        entry, start, compressed, data = segment(rom, virtual)
        for offset, routine in sites:
            role_call(data, offset, routine)
        if stem == 'ovl_i5':
            for offset, expected in ((0x8CD4, '3c0e0400 25ce18a0'), (0xA9E4, '3c080400 250818a0')):
                if data[offset:offset+8] != bytes.fromhex(expected):
                    raise ValueError('Unexpected Titania captive fighter draw')
                struct.pack_into('>II', data, offset, 0x0C000000 | (0x2DC00 >> 2), 0)
        if compressed:
            start = cursor
            cursor = (start + len(data) + 15) & ~15
            if cursor > ACCENT_ROM:
                raise ValueError('No cartridge space for crew formations')
            struct.pack_into('>4I', rom, entry, virtual, start, start + len(data), 0)
        rom[start:start+len(data)] = data
    return cursor


def build_banks(rom):
    assets = {key: segment(rom, manifest(key)[0])[3] for key in ROOTS}
    # Wing skinning gives the skeleton separate attached-wing display lists.
    # The detached debris wrappers preload hinge vertices and do not reach the limb override.
    arwing = assets['ast_arwing']
    for limb_index, expected_draw in zip((17, 12, 13), ROOTS['ast_arwing']):
        limb, = struct.unpack_from('>I', arwing, 0x16610 + limb_index * 4)
        if limb >> 24 != 3 or struct.unpack_from('>I', arwing, limb & 0xFFFFFF)[0] != expected_draw:
            raise ValueError(f'Unexpected Wolfen skeleton draw for limb {limb_index}')
    # Both campaign builders copy the authored Star Wolf plate into ast_arwing.
    if sha256(assets['ast_arwing'][0xA720:0xAF20]).hexdigest() != '289ca7d904315c9eb1124c8ca95ad3a2c72b36004afbca28365dbd18a69ada51':
        raise ValueError('Unexpected Wolfen wing paint')
    plates = {'ast_arwing': (0xA720, 2048, 'ast_star_wolf/D_STAR_WOLF_F012700')}
    for stem, name in BLUE.items():
        field = manifest(stem)[1][name]
        plates[stem] = int(field['offset'], 16) & 0xFFFFFF, int(field['width']) * int(field['height']) * 2, stem+'/'+name

    def build(hue):
        base = TABLES[hue] & 0xFFFFFF
        bank = bytearray(64)
        addresses = {}

        def put(data):
            data = bytes(data)
            if data not in addresses:
                bank.extend(bytes(-len(bank) % 8))
                addresses[data] = base + len(bank)
                bank.extend(data)
            return addresses[data]

        @lru_cache(None)
        def link(stem, pointer, lod):
            data = assets[stem]
            cursor = pointer & 0xFFFFFF
            result = bytearray()
            while True:
                op, arg = struct.unpack_from('>II', data, cursor)
                cursor += 8
                kind = op >> 24
                offset = arg & 0xFFFFFF
                if op == 0x06010000 and not result:
                    return link(stem, arg, lod)
                if kind == 6:
                    arg = link(stem, arg, lod)
                elif kind == 0xFD and stem in plates and offset == plates[stem][0]:
                    _, size, path = plates[stem]
                    old = data[offset:offset + size]
                    paint = tint_texture(path, old, hue)
                    if paint == old:
                        raise ValueError('Missing base vehicle paint in '+path)
                    arg = put(paint)
                elif kind == 4 and lod:
                    size = (op & 1023) + 1
                    arg = put(tint_vertices('wolfen_player/lod_vtx_0', data[offset:offset+size], hue))
                result.extend(struct.pack('>II', op, arg))
                if kind == 0xB8 or op == 0x06010000:
                    return put(result)

        roots = [link(stem, pointer, stem.startswith('ast_enmy') or
                      (stem == 'ast_versus' and pointer != 0x0300FB80))
                 for stem in ROOTS for pointer in ROOTS[stem]]
        struct.pack_into('>15I', bank, 0, *roots)
        if len(bank) > BANK_BYTES:
            raise ValueError(f'Vehicle paint needs {len(bank):#x} bytes in a {BANK_BYTES:#x}-byte bank')
        return bytes(bank).ljust(BANK_BYTES, b'\0')

    return b''.join(build(hue) for hue in range(1, 4))


def install_vehicle_accents(rom, report):
    if report:
        low, high = report['module_ram'], report['module_ram'] + report['module_image_bytes']
        if (low < 0x80720000 and high > TABLES[1]) or report['campaign_ram'] + report['campaign_image_bytes'] > TABLES[3]:
            raise ValueError('Cartridge modules overlap vehicle paint banks')
    banks = build_banks(rom)
    if any(rom[ACCENT_ROM:ACCENT_ROM+len(banks)]):
        raise ValueError('Cartridge paint bank ROM allocation is occupied')
    rom[ACCENT_ROM:ACCENT_ROM+len(banks)] = banks
    patch_draws(rom)


def patch_draws(rom):
    # These retail RMON debugger routines are unused by both campaigns.
    start = 0x2E540
    if sha256(rom[start:0x2E900]).hexdigest() != '9e86b9af3cc9b1643ed709e7f16744031b7df6ddf16424e397c247a95e0041d9':
        raise ValueError('US 1.1 vehicle accent allocation is occupied')
    code = (Path(__file__).parent / 'n64/vehicle_accents.bin').read_bytes()
    if len(code) > ACTIVE - ROLE_BASE:
        raise ValueError('Vehicle accent code overlaps the root tables')
    rom[start:start+len(code)] = code
    addresses = struct.pack('>15I', *ORIGINAL)
    for table in (ACTIVE, TABLES[0]):
        offset = table - 0x80000000 + 0xC00
        rom[offset:offset+len(addresses)] = addresses

    # Every pointer pair is local to the issuing player's draw. Preserve the
    # retail paths for weapons, damage effects, jets and intact / broken wings.
    sites = {
        0x80052908: 0x03000090, 0x80052938: 0x0300FB80, 0x80052AF8: 0x03004680,
        0x8005B600: 0x040018A0, 0x8005B640: 0x04003BD0, 0x8005B670: 0x04007870,
        0x80075604: 0x040018A0, 0x80075628: 0x04007870,
        0x80053E44: 0x0300EE80, 0x80053E88: 0x03010A90, 0x80053ECC: 0x03011470, 0x80053EF8: 0x0300D550,
    }
    for ram, original in sites.items():
        address = ram - 0x80000000 + 0xC00
        hi, lo = struct.unpack_from('>II', rom, address)
        register = (hi >> 16) & 31
        if (hi != (0x3C000000 | register << 16 | (original + 0x8000) >> 16) or
                lo != (0x24000000 | register << 21 | register << 16 | original & 0xFFFF)):
            raise ValueError(f'Unexpected vehicle draw pointer at {ram:#x}')
        pointer = ACTIVE + 4 * ORIGINAL.index(original)
        struct.pack_into('>II', rom, address, 0x3C000000 | register << 16 | (pointer + 0x8000) >> 16,
                         0x8C000000 | register << 21 | register << 16 | pointer & 0xFFFF)

    # The override callback has finished stock wing/limb selection here.
    offset = 0x53644 + 0xC00
    if rom[offset:offset+8] != bytes.fromhex('00001025 8fbf0014'):
        raise ValueError('Unexpected Wolfen limb callback')
    struct.pack_into('>II', rom, offset, 0x08000000 | (0x2DB00 >> 2), 0)
    patch_cockpit_face(rom)


def patch_cockpit_face(rom):
    # The skeleton has finished. Retail has decided whether the head is visible.
    offset = 0x5379C + 0xC00
    if rom[offset:offset+8] != bytes.fromhex('1040005e 3c048014'):
        raise ValueError('Unexpected Wolfen cockpit face selection')
    struct.pack_into('>II', rom, offset, 0x08000000 | (0x2DC40 >> 2), 0)
