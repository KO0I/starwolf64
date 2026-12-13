"""Use the browser game's Wolfen detail selection in the US 1.1 cartridge."""
import struct

from comptool import calculate_crcs
from starwolf_insignia import starwolf_insignia


# ActorTeamArwing_Draw checks abs(camera Z) and abs(camera X) before the
# boss/mission conditions. Both stock branches have a NOP delay slot.
# Fall through to those conditions at every distance, as the browser does.
TEAM_DETAIL_PATCHES = {
    0x5BFEC: (0x4500000A, 0),
    0x5C004: (0x45000004, 0),
}


def rear_plate(metal, *, crest=True):
    plate = b''.join(metal[y * 64:(y + 1) * 64] * 2 for y in range(32))
    # Both rear fairing faces share this UV island. The cockpit cap samples columns 0–32.
    return starwolf_insignia(plate, 64, (34, 3), (24, 13)) if crest else plate


def patch_rear_crest(rom, source):
    """Refresh the rear fairing material in a cached cartridge build."""
    from build_wolfen import commands, manifest
    from landmaster_assets import segment

    _, _, _, wolf = segment(source, manifest('ast_star_wolf')[0])
    metal = wolf[0x11F00:0x12700]
    plain = rear_plate(metal, crest=False)
    marked = rear_plate(metal)
    _, start, compressed, arwing = segment(rom, manifest('ast_arwing')[0])
    branch, body = struct.unpack_from('>II', arwing, 0x9B60)
    if compressed or start < 0x101000 or branch != 0x06010000 or body >> 24 != 3:
        raise ValueError('Expected the rendered Wolfen body in the cartridge')
    for op, address in commands(arwing, body & 0xFFFFFF):
        if op >> 24 != 0xFD or address >> 24 != 3:
            continue
        offset = address & 0xFFFFFF
        current = arwing[offset:offset + len(plain)]
        if current in (plain, marked):
            rom[start + offset:start + offset + len(marked)] = marked
            return
    raise ValueError('Missing Wolfen rear fairing material')


def patch(rom):
    target = bytearray(rom)
    for offset, (old, new) in TEAM_DETAIL_PATCHES.items():
        word, delay_slot = struct.unpack_from('>II', target, offset)
        if word not in (old, new) or delay_slot != 0:
            raise ValueError(f'Unexpected teammate detail branch at ROM offset {offset:#x}')
        struct.pack_into('>I', target, offset, new)
    struct.pack_into('>II', target, 0x10, *calculate_crcs(target))
    return target
