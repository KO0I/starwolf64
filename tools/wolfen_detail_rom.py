"""Use the browser game's Wolfen detail selection in the US 1.1 cartridge."""
import struct

from comptool import calculate_crcs


# ActorTeamArwing_Draw checks abs(camera Z) and abs(camera X) before the
# boss/mission conditions. Both stock branches have a NOP delay slot.
# Fall through to those conditions at every distance, as the browser does.
TEAM_DETAIL_PATCHES = {
    0x5BFEC: (0x4500000A, 0),
    0x5C004: (0x45000004, 0),
}


def patch(rom):
    target = bytearray(rom)
    for offset, (old, new) in TEAM_DETAIL_PATCHES.items():
        word, delay_slot = struct.unpack_from('>II', target, offset)
        if word not in (old, new) or delay_slot != 0:
            raise ValueError(f'Unexpected teammate detail branch at ROM offset {offset:#x}')
        struct.pack_into('>I', target, offset, new)
    struct.pack_into('>II', target, 0x10, *calculate_crcs(target))
    return target
