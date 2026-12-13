"""Match the Wolfen exhaust colors and launch alignment in US 1.1 ROM downloads."""
from hashlib import sha256
from pathlib import Path
import struct

from comptool import calculate_crcs
from rom_patch import DMA_TABLE


# Use Display_DrawEngineGlow's original allocation and retail orb commands.
# The palette includes EG_PINK at index 4.
FLIGHT_GLOW = (
    # Set up the display list and write the white primitive color.
    '27bdffe8 afbf0014 afa40018 3c048013 24847e64 0c02e374 24050043'
    ' 8fa90018 3c048013 8c827e64 3c08fa00 ac480000 2408ffff ac480004'
    # Write the indexed environmental color when the index is valid.
    ' 2d280005 11000009 24420008 00094880 3c088005 01094821 8d2946e8'
    ' 3c08fb00 ac480000 ac490004 24420008'
    # Draw aOrbDL, publish the new display pointer, and return.
    ' 3c080600 ac480000 3c080102 35084ac0 ac480004 24420008 ac827e64'
    ' 8fbf0014 03e00008 27bd0018'
    ' ff0000ff 0000ffff 00ff00ff ff4000ff ff50c0ff'
    # Preserve the existing player and actor entry addresses. Selection uses
    # the same cartridge model banks as the ship renderer (vitzy_exhaust.S).
    ' 0800b37d 00000000' + ' 00000000' * 3 +
    ' 0800b37f 00000000' + ' 00000000' * 22 +
    # 0x80054770. The four rival engine calls pass their original color in a1.
    # Override it in space and tail-call Actor_DrawEngineGlow.
    ' 3c088017 91087c98 55000001 24050004 08016c7a 00000000 00000000'
)

# Choose the phase's normal color/distance, then let the selected ship override them.
LAUNCH_GLOW = (
    '15210008 3c128014 3c01c1f0 44816000 3c01801b c4227024'
    ' 3c0cff80 10000007 358cd8ff'
    ' 3c01c282 44816000 3c01801b c4227028 3c0cff50 358cc0ff'
    ' 0c00b381 00000000 8e220000 3c0efb00 244d0008 ae2d0000 ac4e0000 ac4c0004'
    ' 10000003 00000000 00000000 00000000'
)


def menu_start(rom):
    for offset in range(DMA_TABLE, DMA_TABLE + 64 * 16, 16):
        virtual, start, end, compressed = struct.unpack_from('>4I', rom, offset)
        if (virtual == 0xEBFBE0 and not compressed
                and 0 < start < end <= len(rom) and end - start == 0x30680):
            return start
    raise ValueError('Expected the unpacked US 1.1 menu overlay for Wolfen exhaust')


def apply_changes(target, changes):
    for offset, expected, words in changes:
        replacement = bytes.fromhex(words)
        original = target[offset:offset + len(replacement)]
        if original == replacement:
            continue
        allowed = expected if isinstance(expected, tuple) else (expected,)
        actual = sha256(original).hexdigest() if isinstance(allowed[0], str) else original
        if actual not in allowed:
            raise ValueError(f'Unexpected Wolfen exhaust instructions at ROM offset {offset:#x}')
        target[offset:offset + len(replacement)] = replacement


def patch_player_glow(target):
    # US 1.1 RMON GetSRegs/SetSRegs are unused by the game and both campaigns.
    hooks = (Path(__file__).parent / 'n64/vitzy_exhaust.bin').read_bytes()
    # Stock and previously exported ROMs may carry different versions of the shared renderer.
    apply_changes(target, (
        (0x2D9E4, '1cb8ee5781ee2c63dc42faefa8b9beba63b4189f85c86f3002dd47c29c8cac0a', hooks.hex()),
        (0x5525C, ('cd1f50f06067d500f42cec339694ccf9f8d42075d4cc433a92fcacca73e27e66',
                   '8e690e73ce1796a91890d99e7f3cf8a660adf79478272fd7c5a40394baacc5f5',
                   '58339e6db79b4a34d809df6c01ec525e796a43d8a3a4a9cab3abbc31f44e8607',
                   '3612cab23014aac39ebb459e756e8a6d7bc2eed2947f4b6fa362f8c78d81b631'), FLIGHT_GLOW),
        (0x554EC, (bytes.fromhex('3c048017 0c015197 90847c98'), bytes.fromhex('3c048017 0c015197 24040002'),
                   bytes.fromhex('8fa40028 0c0151bf 00000000')), '8fa40028 0c0151bf 8c8901cc'),
    ))


def patch(rom):
    """Apply the exhaust fix without changing the input ROM or relocating its assets."""
    menu = menu_start(rom)
    # Verify the return addresses used to recognize the three allied actor paths.
    for offset, words in ((0x50B88, '0c016b6b 02402025'), (0x5C28C, '0c016b6b 00e02025'),
                          (0x76240, '0c016b6b 02202025')):
        if rom[offset:offset + 8] != bytes.fromhex(words):
            raise ValueError(f'Unexpected Wolfen actor call at ROM offset {offset:#x}')

    changes = (
        (0x5BBAC, (bytes.fromhex('3c048017 0c015197 24040002'), bytes.fromhex('8fa40060 0c0151cf 00000000')),
         '3c0a8005 0c0151c4 8fa40060'),
        *((offset, bytes.fromhex('0c016c7a'), '0c0151dc') for offset in (0x36308, 0x36350, 0x363D0, 0x363E0)),
        (menu + 0x6064, ('a7f6f98ab7d45cb2c6a47b001fa79f1e67037771d6877b190d60344b9137c483',
                         '84faa1b607a762875b4fd64216b53abcb9497cc444899759dde43ca2f2b682f4'), LAUNCH_GLOW),
        # Title_Arwing_DrawEngineGlow uses Y=0. The hull offset applies during flight.
        (menu + 0x610C, bytes.fromhex('3c06c160'), '44061000'),
        (0x56898, (bytes.fromhex('3c01c220 44818000'), bytes.fromhex('3c01c270 44818000')),
         '0c00b379 00000000'),  # Vitzy base Z=-72 before the existing boost calculation.
        (0x568B0, bytes(4), '3c01c160'),
        (0x568DC, bytes.fromhex('e7a20050'), 'afa10050'),  # Store Y=-14 in the transformed flight vector.
        (0x5BA60, bytes.fromhex('44060000'), '3c06c160'),  # Actor flight Y=-14.
        (0x5BA68, bytes.fromhex('0c0016c0 3c07c270'), '0c00b37b 00000000'),
    )
    target = bytearray(rom)
    patch_player_glow(target)
    apply_changes(target, changes)
    struct.pack_into('>II', target, 0x10, *calculate_crcs(target))
    return target
