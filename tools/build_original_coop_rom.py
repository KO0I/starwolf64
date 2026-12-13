#!/usr/bin/env python3
"""Build the original story with optional local co-op for an Expansion Pak N64."""
import argparse
import fcntl
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import tarfile
import tempfile

from build_wolfen import TABLE, manifest, mio0
from comptool import calculate_crcs

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'tools/n64/original_coop'
HEADERS = '0a8c61789e5a04811a6efcd5c6af91637c5d8e57'
SYMBOLS = '9df4bbab71f3a4fac9437259f7906a7223d9aec9'
INPUT_SHA256 = 'f556c0668ee9e7247970f7bdef8227bc22b2b72ddb9bcf28bd919a5f032b7e34'
BASE_SHA256 = '385bcf1901ed12fb1152f3c227d1968cc54ae41e8566da66695df71af40a573f'
RAM = 0x80720000
MENU_VROM = 0xEBFBE0
MENU_RAM = 0x80187520
LOADER_RAM = 0x8002E040
LOADER_ROM = 0x2EC40
LOADER_CAPACITY = 416
LOADER_SHA256 = 'c0f9bffa258747ae0ac9a0185946b3f2e9626d5f7d8594647a15436a1cabf3da'
FLAGS = ['-march=vr4300', '-mtune=vr4300', '-mabi=32', '-mfp32', '-mno-abicalls', '-fno-pic', '-G0']
CORE_HOOKS = [
    (0x800AB2AC, 'InitializePlayers'), (0x800B71E4, 'CameraUpdate'),
    (0x80057814, 'PlayerSfx'), (0x80038140, 'ShotCollision'),
    (0x80039A50, 'ShotDraw'), (0x8003CC08, 'BombUpdate'),
    (0x8003C4D0, 'ExplosionDamage'), (0x8003BEF4, 'SearchLock'),
    (0x8008865C, 'StatusDraw'), (0x8007FE88, 'EnemyLaser'),
    (0x800A24DC, 'GameDraw'), (0x800A1980, 'GameState'), (0x800A26C0, 'GameUpdate'),
    (0x80053F7C, 'Reticle'), (0x80054E80, 'ArwingCharge'), (0x80055788, 'TankCharge'),
    (0x8006A3E8, 'ObjectUpdate'), (0x8008FA84, 'HudDraw'), (0x8008EA14, 'BombCounterDraw'),
    (0x80039210, 'DrawLaser'),
]
MENU_HOOKS = [
    (0x8019F600, 'MapSetup', 'OriginalCoop_Loader', '27bdffe03c038017'),
    (0x80193C4C, 'MenuUpdate', 'Coop_MenuLoader', '27bdff803c08801c'),
    (0x801944F0, 'MenuDraw', 'Coop_DrawLoader', '27bdffb0afbf004c'),
]
ALIASES = dict(
    sMenuEntryState=0x801B9124, sMainMenuState=0x801B912C, sVsMenuCursor=0x801B91A8,
    sDrawCursor=0x801B91BC, sMainMenuFromCancel=0x801B9244,
    Display_SetupPlayerSfxPos=0x80057814, HUD_PauseScreen_Update=0x80088970,
    sCoopCrewMarkDLs=0x800CA354, D_display_801615A8=0x801615A8,
    D_display_801615B8=0x801615B8, gPathTexScroll=0x80177CE8,
    gControllerRumble=0x80177984, gPathVelX=0x801779E4, gPathVelY=0x801779F4,
    sOverheadCamDist=0x800D2F58, sinf=0x80023090, cosf=0x80023250,
    floorf=0x8001FE60, ceilf=0x8001FE98,
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)


def raw_segment(rom, virtual):
    for index in range(64):
        vrom, start, end, compressed = struct.unpack_from('>4I', rom, TABLE + index * 16)
        if vrom == virtual:
            if not 0 <= start < end <= len(rom) or compressed not in (0, 1):
                raise ValueError(f'Invalid DMA segment {virtual:#x}')
            raw = rom[start:end]
            return bytearray(mio0(raw) if compressed else raw), index
    raise ValueError(f'Missing DMA segment {virtual:#x}')


def jump(address):
    if address & 3 or address >> 28 != 8:
        raise ValueError(f'Invalid resident target {address:#x}')
    return 0x08000000 | ((address & 0x0FFFFFFF) >> 2)


def displaced_words(data):
    words = list(struct.unpack('>II', data))
    for word in words:
        opcode = word >> 26
        if (opcode in {1, 2, 3, 4, 5, 6, 7, 20, 21, 22, 23}
                or (opcode == 0 and word & 63 in {8, 9})
                or (opcode in {16, 17, 18} and (word >> 21) & 31 == 8)):
            raise ValueError(f'Control transfer in displaced instructions {word:08x}')
    return words


def trampoline(name, address, words):
    return [f'.globl {name}', name + ':', *[f'.word {word:#x}' for word in words],
            f'j {address + 8:#x}', 'nop']


def original_headers(build):
    destination = build / 'original'
    with tarfile.open(fileobj=io.BytesIO(git('archive', HEADERS, 'include'))) as archive:
        for member in archive.getmembers():
            if member.isfile():
                path = destination / member.name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(archive.extractfile(member).read())
    player = destination / 'include/sf64player.h'
    player.write_text(player.read_text().replace('state_1C8', 'state').replace('PLAYERSTATE_1C8_', 'PLAYERSTATE_'))
    assets = destination / 'include/assets'
    assets.mkdir(exist_ok=True)
    for stem in ('ast_radio', 'ast_common'):
        (assets / (stem + '.h')).write_text('#pragma once\n')
    return destination / 'include'


def original_symbols():
    text = ''
    for name in git('ls-tree', '-r', '--name-only', SYMBOLS, 'linker_scripts/us/rev1').decode().splitlines():
        if 'symbol_addrs' in name:
            text += git('show', SYMBOLS + ':' + name).decode() + '\n'
    text += (SOURCE / 'symbols.ld').read_text()
    result = {name: int(value, 16) for name, value in re.findall(r'^(\w+)\s*=\s*(0x[\da-fA-F]+)\s*;', text, re.M)}
    result.update(ALIASES)
    for stem in ('ast_common', 'ast_radio', 'ast_versus'):
        _, entries = manifest(stem)
        result.update({name: int(data['offset'], 16) for name, data in entries.items() if 'offset' in data})
    return result


def check_inputs(base, source):
    if digest(base) != BASE_SHA256:
        raise ValueError('Expected the clean US 1.1 big-endian Star Fox 64 ROM')
    if digest(source) != INPUT_SHA256:
        raise ValueError('Expected the audited browser/wolfen.z64 original-story asset ROM')
    if len(source) != 0x1000000 or source[:4] != bytes.fromhex('80371240'):
        raise ValueError('Expected a 16 MiB big-endian source ROM')
    for start, end in ((0, 0x10), (0x18, 0x1000)):
        if source[start:end] != base[start:end]:
            raise ValueError('Original cartridge header and boot code must remain intact')
    for image in (base, source):
        if struct.unpack_from('>II', image, 0x10) != tuple(calculate_crcs(image)):
            raise ValueError('Input cartridge checksum mismatch')
        for index in range(64):
            _, start, end, compressed = struct.unpack_from('>4I', image, TABLE + index * 16)
            if not 0 <= start <= end <= len(image) or compressed not in (0, 1):
                raise ValueError(f'Invalid input DMA row {index}')
    if digest(source[LOADER_ROM:LOADER_ROM + LOADER_CAPACITY]) != LOADER_SHA256:
        raise ValueError('Unused retail RMON loader allocation differs from the audited bytes')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input-rom', type=Path, default=ROOT / 'browser/wolfen.z64')
    parser.add_argument('--output', type=Path, default=ROOT / 'build/rom/starwolf64-original-coop.z64')
    parser.add_argument('--build-dir', type=Path, default=ROOT / 'build/rom/original-coop')
    parser.add_argument('--toolchain', type=Path, default=Path('/opt/libdragon/bin'))
    args = parser.parse_args()
    base_path = ROOT / 'Star Fox 64 (U) (V1.1) [!].z64'
    if args.output.resolve() in {args.input_rom.resolve(), base_path.resolve()}:
        parser.error('Output must differ from the input ROMs')
    base, source = base_path.read_bytes(), args.input_rom.read_bytes()
    check_inputs(base, source)
    build = args.build_dir.resolve()
    build.mkdir(parents=True, exist_ok=True)
    lock = (build / 'build.lock').open('a')
    fcntl.flock(lock, fcntl.LOCK_EX)
    source_paths = [Path(__file__).resolve(), ROOT / 'src/engine/charge_shot_hud.inc',
                    ROOT / 'tools/landmaster_assets.py', ROOT / 'tools/landmaster_jets.py', ROOT / 'tools/wolfen_detail_rom.py',
                    ROOT / 'tools/blue_marine_assets.py', ROOT / 'tools/starwolf_insignia.py',
                    ROOT / 'assets/landmaster/starwolf-mark.jpg',
                    ROOT / 'tools/wolfen_exhaust_rom.py',
                    ROOT / 'tools/landmaster_lasers_rom.py', ROOT / 'tools/n64/landmaster_lasers.bin',
                    *sorted(path for path in SOURCE.iterdir() if path.is_file())]
    source_hashes = {str(path.relative_to(ROOT)): digest(path.read_bytes()) for path in source_paths}
    inc = original_headers(build)
    (build / 'tmp').mkdir(exist_ok=True)
    env = dict(os.environ, TMPDIR=str(build / 'tmp'))

    def run(tool, *arguments):
        command = [str(args.toolchain.resolve() / ('mips64-elf-' + tool)), *map(str, arguments)]
        result = subprocess.run(command, cwd=ROOT, env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if result.returncode:
            raise RuntimeError(result.stdout)
        return result.stdout

    menu, menu_index = raw_segment(source, MENU_VROM)
    stock_menu, _ = raw_segment(base, MENU_VROM)
    setup_start, setup_end = 0x8019F600 - MENU_RAM, 0x8019F83C - MENU_RAM
    if menu[setup_start:setup_end] != stock_menu[setup_start:setup_end]:
        raise ValueError('Original story requires retail map setup and its Corneria start')
    original_menu = bytes(menu)
    routes_at = 0x801AFD18 - MENU_RAM
    route_bytes = bytes(menu[routes_at:routes_at + 24 * 28])
    if route_bytes != stock_menu[routes_at:routes_at + 24 * 28]:
        raise ValueError('Original story requires the retail route table')
    routes = [list(row) for row in struct.iter_unpack('>7I', route_bytes)]
    if routes[0][:3] != [0, 9, 0] or routes[15][:3] != [2, 9, 5]:
        raise ValueError('Expected original Corneria routes to Meteo and Sector Y')
    spec = importlib.util.spec_from_file_location('original_coop_weapons', SOURCE / 'weapon_hooks.py')
    weapons = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(weapons)
    hooks, assembly = [], ['.set noreorder', '.set noat', '.text']
    redirects = {'Player_Update': 'Coop_PlayerUpdate', 'Player_Down': 'Coop_PlayerDown',
                 'PlayerShot_ApplyDamageToActor': 'Coop_ActorDamage',
                 'Display_LockOnIndicator': 'Coop_LockIndicator',
                 'PlayerShot_FindLockTarget': 'Coop_FindLockTarget',
                 'Actor_DrawOnRails': 'Coop_DrawOnRails', 'Actor_DrawAllRange': 'Coop_DrawAllRange'}
    for name, address, expected in weapons.HOOKS:
        words = displaced_words(bytes.fromhex(expected))
        assembly += trampoline('Original_' + name, address, words)
        hooks.append(dict(address=address, expected=words, target=redirects.get(name, 'ML_' + name)))
    for address, name in CORE_HOOKS:
        offset = address - 0x80000000 + 0xC00
        words = displaced_words(base[offset:offset + 8])
        assembly += trampoline('OriginalCoop_Original' + name, address, words)
        hooks.append(dict(address=address, expected=words, target='OriginalCoop_' + name))
    # Radio drawing is delegated but the original radio function is never hooked.
    address = 0x800BB5D0
    assembly += trampoline('OriginalCoop_OriginalRadioDraw', address,
                           displaced_words(base[address - 0x80000000 + 0xC00:address - 0x80000000 + 0xC08]))
    for address, name, _, expected in MENU_HOOKS:
        offset = address - MENU_RAM
        if menu[offset:offset + 8] != bytes.fromhex(expected):
            raise ValueError(f'Unexpected retail menu entry {name}')
        assembly += trampoline('Coop_Original' + name, address, displaced_words(bytes.fromhex(expected)))
    reflection = struct.unpack_from('>III', base, 0x58848 + 0xC00)
    if reflection != (0x3C048014, 0x0C0015D0, 0x2484B3C0):
        raise ValueError('Unexpected retail reflection matrix pop')
    assembly += ['.globl Coop_ReflectionPop', 'Coop_ReflectionPop:',
                 'lui $t0,0x8017', 'lw $t0,0x78a8($t0)', 'addiu $t1,$s2,1',
                 'bne $t0,$t1,1f', 'nop', 'lui $t0,0x8014', 'lw $t1,-19520($t0)',
                 'addiu $t1,$t1,-64', 'sw $t1,-19520($t0)', '1:', 'j 0x80058854', 'nop']
    hooks.append(dict(address=0x80058848, expected=list(reflection[:2]), target='Coop_ReflectionPop'))
    versus_vrom, _ = manifest('ast_versus')
    versus, _ = raw_segment(base, versus_vrom)
    assembly += ['.section .rodata.coop_hud,"a",@progbits']
    for name, offset, size, padded in [('sCoopShieldTex', 0xD440, 192, 192),
                                      ('sCoopShieldTLUT', 0xD500, 80, 512)]:
        payload = build / (name + '.bin')
        payload.write_bytes(versus[offset:offset + size] + bytes(padded - size))
        assembly += ['.balign 16', '.globl ' + name, name + ':', '.incbin "' + str(payload) + '"']
    (build / 'hooks.S').write_text('\n'.join(assembly) + '\n')
    installer = ['#include "global.h"', 'extern volatile u32 gOriginalCoopProof[5];']
    installer += ['extern void ' + hook['target'] + '(void);' for hook in hooks]
    installer += ['void OriginalCoop_InstallHooks(void) {', 'volatile u32* p; u32 target;']
    for hook in hooks:
        address, expected, target = hook['address'], hook['expected'], hook['target']
        if list(struct.unpack_from('>II', source, address - 0x80000000 + 0xC00)) != expected:
            raise ValueError(f'Unexpected source engine hook {target}')
        installer += [f'p=(volatile u32*){address:#x};',
                      f'target=0x08000000 | (((u32){target} & 0x0fffffff)>>2);',
                      'if (p[0] != target || p[1] != 0) {',
                      f'if (p[0] != {expected[0]:#x} || p[1] != {expected[1]:#x}) {{ gOriginalCoopProof[3]={address:#x}; return; }}',
                      'p[0]=target; p[1]=0;',
                      '__asm__ volatile("cache 0x19,0(%0)\\ncache 0x19,4(%0)\\ncache 0x10,0(%0)\\ncache 0x10,4(%0)\\nsync" :: "r"(p) : "memory");', '}']
    installer += ['}']
    (build / 'install.c').write_text('\n'.join(installer) + '\n')
    cflags = [*FLAGS, '-std=gnu17', '-Os', '-ffreestanding', '-fno-builtin', '-fno-stack-protector',
              '-ffunction-sections', '-fdata-sections', '-fno-math-errno', '-DNDEBUG',
              '-D_LANGUAGE_C', '-DF3DEX_GBI', '-I' + str(inc), '-I' + str(SOURCE)]
    objects = []
    for unit in [SOURCE / name for name in ('core.c', 'coop.c', 'multilock.c', 'multilock_gfx.c')] + [build / 'hooks.S', build / 'install.c']:
        obj = build / (unit.stem + '.o')
        run('gcc', *(FLAGS if unit.suffix == '.S' else cflags), '-c', unit, '-o', obj)
        objects.append(obj)
    defined, needed = set(), set()
    for obj in objects:
        for line in run('nm', '-g', obj).splitlines():
            fields = line.split()
            if len(fields) == 3:
                defined.add(fields[2])
            elif len(fields) == 2 and fields[0] == 'U':
                needed.add(fields[1])
    aliases = original_symbols()
    unresolved = needed - defined - aliases.keys()
    if unresolved:
        raise ValueError('Missing original symbols: ' + ', '.join(sorted(unresolved)))
    aliases = {name: aliases[name] for name in sorted(needed - defined)}
    (build / 'symbols.ld').write_text('\n'.join(f'{name} = {address:#x};' for name, address in aliases.items()) + '\n')
    linker = f'''OUTPUT_ARCH(mips)
ENTRY(OriginalCoop_Boot)
INCLUDE {build / 'symbols.ld'}
SECTIONS {{
 . = {RAM:#x};
 .original_coop_state : {{ KEEP(*(.original_coop_state)) }}
 .text : {{ *(.text*) }}
 .rodata : {{ *(.rodata*) }}
 .data : {{ *(.data*) *(.sdata*) }}
 .bss (NOLOAD) : {{ OriginalCoop_BssStart = .; *(.bss*) *(.sbss*) *(COMMON) OriginalCoop_BssEnd = .; }}
 . = ALIGN(16); OriginalCoop_End = .;
 ASSERT(OriginalCoop_End <= 0x80800000, "Original co-op module exceeds Expansion Pak")
 /DISCARD/ : {{ *(.MIPS.abiflags) *(.reginfo) *(.comment) *(.pdr) *(.eh_frame*) *(.gnu.attributes) }}
}}
gReverseProof = gOriginalCoopProof;
'''
    (build / 'module.ld').write_text(linker)
    exports = ['OriginalCoop_Boot', 'Coop_MenuUpdate', 'Coop_MenuDraw', 'gCoopPilotPreset', 'ML_Layout',
               *[hook['target'] for hook in hooks]]
    run('ld', '-m', 'elf32bsmip', '--gc-sections', *['--undefined=' + name for name in exports],
        '-T', build / 'module.ld', '-Map', build / 'module.map', '-o', build / 'module.elf', *objects)
    run('objcopy', '-O', 'binary', build / 'module.elf', build / 'module.bin')
    names = {fields[2]: int(fields[0], 16) for line in run('nm', '-n', build / 'module.elf').splitlines()
             if len(fields := line.split()) == 3}
    image = bytearray((build / 'module.bin').read_bytes())
    image.extend(bytes(names['OriginalCoop_End'] - RAM - len(image)))
    if names['gOriginalCoopProof'] != RAM or image[:4] != b'OGCP':
        raise ValueError('Resident module must begin with its loader signature')
    # Static RSP commands need physical addresses even though the CPU uses KSEG0.
    for line in run('nm', '-S', build / 'module.elf').splitlines():
        fields = line.split()
        if len(fields) == 4 and fields[3] == 'sCoopLaserMesh':
            start, size = int(fields[0], 16) - RAM, int(fields[1], 16)
            for offset in range(start, start + size, 8):
                first, pointer = struct.unpack_from('>II', image, offset)
                if first >> 24 in (0x04, 0x06, 0xFD, 0x01):
                    struct.pack_into('>I', image, offset + 4, pointer & 0x1FFFFFFF)
    if any(image[names['OriginalCoop_BssStart'] - RAM:names['OriginalCoop_BssEnd'] - RAM]):
        raise ValueError('Resident BSS must be loaded as zeroes')
    (build / 'module.bin').write_bytes(image)
    rom = bytearray(source)

    def append(data):
        rom.extend(bytes(-len(rom) % 16))
        offset = len(rom)
        rom.extend(data)
        return offset

    module_rom = append(image)
    defines = dict(COOP_RAM=RAM, COOP_ROM=0xB0000000 + module_rom, COOP_END=names['OriginalCoop_End'],
                   COOP_BOOT=names['OriginalCoop_Boot'], COOP_MENU=names['Coop_MenuUpdate'], COOP_DRAW=names['Coop_MenuDraw'])
    run('gcc', *FLAGS, *[f'-D{name}={value:#x}' for name, value in defines.items()],
        '-c', SOURCE / 'loader.S', '-o', build / 'loader.o')
    run('ld', '-m', 'elf32bsmip', '-Ttext', hex(LOADER_RAM), '-e', 'OriginalCoop_Loader',
        '-o', build / 'loader.elf', build / 'loader.o')
    run('objcopy', '-j', '.text', '-O', 'binary', build / 'loader.elf', build / 'loader.bin')
    loader = (build / 'loader.bin').read_bytes()
    loader_names = {fields[2]: int(fields[0], 16) for line in run('nm', build / 'loader.elf').splitlines()
                    if len(fields := line.split()) == 3}
    if len(loader) > LOADER_CAPACITY:
        raise ValueError('Loader exceeds unused retail RMON allocation')
    rom[LOADER_ROM:LOADER_ROM + len(loader)] = loader
    menu_changes = []
    for address, name, target, expected in MENU_HOOKS:
        offset = address - MENU_RAM
        replacement = struct.pack('>II', jump(loader_names[target]), 0)
        menu[offset:offset + 8] = replacement
        menu_changes.append(dict(name=name, address=address, expected=expected, replacement=replacement.hex(), target=loader_names[target]))
    restored_menu = bytearray(menu)
    for address, _, _, expected in MENU_HOOKS:
        restored_menu[address - MENU_RAM:address - MENU_RAM + 8] = bytes.fromhex(expected)
    if restored_menu != original_menu or menu[routes_at:routes_at + len(route_bytes)] != route_bytes:
        raise ValueError('The original map, routes or mission setup changed outside checked entries')
    menu_rom = append(menu)
    struct.pack_into('>4I', rom, TABLE + menu_index * 16, MENU_VROM, menu_rom, menu_rom + len(menu), 0)
    if len(rom) > 0x2000000:
        raise ValueError('ROM exceeds its 32 MiB cartridge allocation')
    rom.extend(bytes(0x2000000 - len(rom)))
    struct.pack_into('>II', rom, 0x10, *calculate_crcs(rom))
    preserved = bytearray(rom[:len(source)])
    preserved[0x10:0x18] = source[0x10:0x18]
    preserved[LOADER_ROM:LOADER_ROM + len(loader)] = source[LOADER_ROM:LOADER_ROM + len(loader)]
    row = TABLE + menu_index * 16
    preserved[row:row + 16] = source[row:row + 16]
    if preserved != source:
        raise ValueError('An original cartridge byte changed outside the loader, checksum or menu DMA row')
    for hook in hooks:
        if not RAM <= names[hook['target']] < names['OriginalCoop_End']:
            raise ValueError('Engine hook target is outside the resident module')
    if source_hashes != {str(path.relative_to(ROOT)): digest(path.read_bytes()) for path in source_paths}:
        raise ValueError('Original co-op sources changed during compilation; rebuild stable sources')
    preset = names['gCoopPilotPreset'] - RAM
    if image[preset:preset + 12] != b'CPIL\0\0\0\1' + bytes(range(4)):
        raise ValueError('Unexpected pilot preset descriptor')
    report = dict(
        format='starwolf64-original-coop-n64-v1', rom_sha256=digest(rom), input_sha256=digest(source),
        source_sha256=digest(source), base_sha256=digest(base), file_bytes=len(rom),
        requires_expansion_pak=True, required_ram_bytes=0x800000, hardware_verified=False,
        module_rom=module_rom, module_ram=RAM, module_image_bytes=len(image), module_sha256=digest(image),
        campaign_rom=module_rom, campaign_ram=RAM, campaign_image_bytes=len(image),
        symbols=names, campaign_symbols=names, original_symbols=aliases,
        hooks=hooks, menu_hooks=menu_changes,
        loader=dict(rom=LOADER_ROM, ram=LOADER_RAM, bytes=len(loader), capacity=LOADER_CAPACITY,
                    original_sha256=LOADER_SHA256, symbols=loader_names, without_expansion='retail solo and versus'),
        coop_graphics_ram=dict(start=0x80510000, end=0x80600000),
        original_routes=dict(address=0x801AFD18, count=24, record_bytes=28, rows=routes,
                             sha256=digest(route_bytes), unchanged_from_clean_us11=True),
        original_story=dict(menu_overlay_sha256=digest(original_menu), only_menu_entry_hooks=True,
                            setup_menu_address=0x8019F600, setup_menu_body_preserved=True,
                            setup_menu_end=0x8019F83C, setup_menu_sha256=digest(stock_menu[setup_start:setup_end]),
                            source_bytes_preserved_before_vehicle_updates=True,
                            mission_overlays_unchanged=True, legacy_save_unhooked=True,
                            level_complete_unhooked=True, area6_corneria_and_ending_unhooked=True),
        pilot_preset=dict(rom_offset=module_rom + preset, ram_address=names['gCoopPilotPreset'],
                          magic='CPIL', version=1, bytes=12, ids=list(range(4)),
                          names=['WOLF', 'KRYSTAL', 'KAMI', 'PANTHER']),
        campaign=dict(name='original', main_story=dict(menu='main-game'),
                      local_coop=dict(menu='versus', entry='CO-OP CAMPAIGN', players=[2, 3, 4], split_screen=True),
                      boot_mission='corneria', n64_route_graph='vanilla', multilock=True),
        source_files_sha256=source_hashes, headers_commit=HEADERS, symbols_commit=SYMBOLS,
    )
    from wasm.downloads import prepare_original_cartridge
    from rom_roster import SLOT_ROLES
    rom, report['roster_slots'] = prepare_original_cartridge(ROOT, rom, base, report)
    report['roster_slot_order'] = SLOT_ROLES
    report.update(rom_sha256=digest(rom), file_bytes=len(rom),
                  module_sha256=digest(rom[module_rom:module_rom + len(image)]))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.original-coop-', dir=args.output.parent) as temporary:
        staged = Path(temporary) / 'candidate.z64'
        staged.write_bytes(rom)
        staged.replace(args.output)
        staged = Path(temporary) / 'candidate.json'
        staged.write_text(json.dumps(report, indent=2) + '\n')
        staged.replace(args.output.with_suffix('.json'))
    print(f'Original story + co-op ROM: {args.output}; module {len(image):,} bytes; {len(hooks)} engine hooks')
    print('SHA256', report['rom_sha256'])


if __name__ == '__main__':
    main()
