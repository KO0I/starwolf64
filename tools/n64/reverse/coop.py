"""Cartridge hooks for local campaign co-op and the four-entry Versus menu."""
import struct
from build_bolse_rom import raw_segment

MENU_UPDATE = 0x80193C4C
MENU_DRAW = 0x801944F0

def prepare(root, build, base_rom):
    build.mkdir(parents=True, exist_ok=True)
    menu, _ = raw_segment(base_rom, 0xEBFBE0)
    assembly = ['.set noreorder', '.set noat', '.text']
    hooks = []
    for address, name in ((MENU_UPDATE, 'MenuUpdate'), (MENU_DRAW, 'MenuDraw')):
        words = struct.unpack_from('>II', menu, address - 0x80187520)
        assert all(word >> 26 not in (1, 2, 3, 4, 5, 6, 7) for word in words)
        assembly += [f'.globl Coop_Original{name}', f'Coop_Original{name}:',
                     *[f'.word {word:#x}' for word in words], f'j {address + 8:#x}', 'nop']
        # Both entries bootstrap: the transition frame can draw before updating.
    # Retail water reflections push once around the player loop but pop once
    # per player. s2 is the loop index at this exact instruction boundary.
    words = struct.unpack_from('>III', base_rom, 0x58848 + 0xC00)
    assert words == (0x3C048014, 0x0C0015D0, 0x2484B3C0)
    assembly += ['.globl Coop_ReflectionPop', 'Coop_ReflectionPop:',
                 'lui $t0,0x8017', 'lw $t0,0x78a8($t0)', 'addiu $t1,$s2,1',
                 'bne $t0,$t1,1f', 'nop', 'lui $t0,0x8014',
                 'lw $t1,-19520($t0)', 'addiu $t1,$t1,-64', 'sw $t1,-19520($t0)',
                 '1:', 'j 0x80058854', 'nop']
    hooks.append(dict(space='engine', address=0x80058848, expected=list(words[:2]),
                      target='Coop_ReflectionPop'))
    from build_wolfen import manifest
    versus, _ = raw_segment(base_rom, manifest('ast_versus')[0])
    assembly += ['.section .rodata.coop_hud,"a",@progbits']
    for name, offset, size, padded in [('sCoopShieldTex', 0xD440, 48*4, 48*4),
                                       ('sCoopShieldTLUT', 0xD500, 40*2, 256*2)]:
        payload = build / (name + '.bin')
        payload.write_bytes(versus[offset:offset+size] + bytes(padded-size))
        assembly += ['.balign 16', '.globl ' + name, name + ':', '.incbin "' + str(payload) + '"']
    trampolines = build / 'menu.S'
    trampolines.write_text('\n'.join(assembly) + '\n')
    return dict(sources=[root/'tools/n64/reverse/coop.c', trampolines], hooks=hooks,
                exports=['Coop_MenuUpdate', 'Coop_MenuDraw', 'gCoopPilotPreset', 'Coop_ApplyPilotPreset'], symbols=dict(
                    sMenuEntryState=0x801B9124, sMainMenuState=0x801B912C,
                    sVsMenuCursor=0x801B91A8, sDrawCursor=0x801B91BC,
                    sMainMenuFromCancel=0x801B9244, Display_SetupPlayerSfxPos=0x80057814,
                    HUD_PauseScreen_Update=0x80088970, sCoopCrewMarkDLs=0x800CA354,
                    D_display_801615A8=0x801615A8, D_display_801615B8=0x801615B8,
                    gPathTexScroll=0x80177CE8, gControllerRumble=0x80177984,
                    gPathVelX=0x801779E4, gPathVelY=0x801779F4, sOverheadCamDist=0x800D2F58))
