#!/usr/bin/env python3
"""Build the reverse campaign for an Expansion Pak N64 from native mission sources."""
import argparse
import hashlib
import fcntl
import importlib.util
import json
from pathlib import Path
import re
import struct
import subprocess
import sys

import build_bolse_rom as bolse
import build_multilock_rom as multilock
from build_wolfen import TABLE
from comptool import calculate_crcs
from check_reverse_routes import verify

ROOT = Path(__file__).resolve().parents[1]
RAM = 0x80720000
ENGINE = 0
CORE_HOOKS = [
    (0x800B0F50, 'PlayerSetup'),
    (0x80062664, 'LoadLevelObjects'), (0x800ADF58, 'UpdatePath'),
    (0x800AB2AC, 'InitializePlayers'), (0x800B71E4, 'CameraUpdate'),
    (0x80057814, 'PlayerSfx'),
    (0x80038140, 'ShotCollision'), (0x80039A50, 'ShotDraw'), (0x8003CC08, 'BombUpdate'),
    (0x8003C4D0, 'ExplosionDamage'), (0x8003BEF4, 'SearchLock'), (0x8008865C, 'StatusDraw'),
    (0x8007FE88, 'EnemyLaser'), (0x800A24DC, 'GameDraw'), (0x800A1980, 'GameState'), (0x800A26C0, 'GameUpdate'),
    (0x80053F7C, 'Reticle'), (0x80054E80, 'ArwingCharge'), (0x80055788, 'TankCharge'),
    (0x8006A3E8, 'ObjectUpdate'), (0x800BB5D0, 'RadioDraw'),
    (0x8008FA84, 'HudDraw'), (0x8004F8AC, 'ActorCutsceneUpdate'),
    (0x800319AC, 'AllRangeUpdate'), (0x8003088C, 'AllRangeDamage'),
    (0x80039210, 'DrawLaser'), (0x800C2890, 'MessageId'),
    (0x80088564, 'LegacyMissionSave'), (0x8004C930, 'LevelComplete'),
]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input-rom', type=Path, default=ROOT/'build/rom/6dof/starwolf64-flight.z64')
    parser.add_argument('--output', type=Path, default=ROOT/'build/rom/starwolf64-reverse.z64')
    parser.add_argument('--build-dir', type=Path, default=ROOT/'build/rom/reverse')
    parser.add_argument('--toolchain', type=Path, default=Path('/opt/libdragon/bin'))
    parser.add_argument('--escape', choices=('city', 'temple'), default='city')
    args = parser.parse_args()
    build = args.build_dir.resolve(); build.mkdir(parents=True, exist_ok=True)
    lock=(build/'reverse.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX)
    if args.output.resolve() in {args.input_rom.resolve(),(ROOT/'Star Fox 64 (U) (V1.1) [!].z64').resolve()}:
        raise ValueError('Output must differ from the input ROMs')
    routes = verify(args.escape)
    original = (ROOT/'Star Fox 64 (U) (V1.1) [!].z64').read_bytes()
    foundation = build/'bolse-foundation.z64'
    subprocess.run([sys.executable, '-B', str(ROOT/'tools/build_bolse_rom.py'),
        '--input-rom',str(args.input_rom.resolve()),'--output',str(foundation),
        '--build-dir',str(build),'--toolchain',str(args.toolchain),'--reverse-campaign'],check=True,cwd=ROOT)
    report = json.loads(foundation.with_suffix('.json').read_text())
    assert report['module_ram'] + report['resident_bytes'] <= 0x80510000, 'Co-op graphics overlap Bolse resident data'
    report['coop_graphics_ram'] = dict(start=0x80510000, end=0x80600000)
    rom = bytearray(foundation.read_bytes())
    used = max(report['module_rom']+report['module_image_bytes'],
               max(struct.unpack_from('>4I',rom,TABLE+i*16)[2] for i in range(64)))
    del rom[used:]
    source = ROOT/'tools/n64/reverse'
    campaign = build/'campaign'; campaign.mkdir(exist_ok=True)
    def run(tool,*items):
        cmd=[str(args.toolchain/('mips64-elf-'+tool)),*map(str,items)]
        result=subprocess.run(cmd,cwd=ROOT,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        if result.returncode:
            print(result.stdout,file=sys.stderr)
            raise subprocess.CalledProcessError(result.returncode,cmd)
        return result.stdout
    adapters=[]
    for name in ('map-port','venom_source','meteo','titania','radio','ships','coop'):
        spec=importlib.util.spec_from_file_location('reverse_'+name,source/(name+'.py'))
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        if name == 'ships': report['ship_visuals'] = module.upgrade_map_ship(rom)
        adapters.append(module.prepare(ROOT,campaign/name,original))
    # The reverse loader keeps the weapon code and its state resident across stages.
    weapon_source = ROOT / 'tools/n64/original_coop'
    weapon_hooks = campaign / 'multilock_hooks.S'
    weapon_hooks.write_text(multilock.hooks_assembly())
    weapon_entries = []
    for name, address, original_words in multilock.HOOKS:
        displaced = bytes.fromhex(original_words)
        multilock.validate_displaced(displaced)
        # The mission wrapper calls ML_Player_Update, which calls the retail trampoline.
        target = {'Player_Update': 'Reverse_PlayerUpdate', 'Player_Down': 'Coop_PlayerDown',
                  'PlayerShot_ApplyDamageToActor': 'Coop_ActorDamage',
                  'Display_LockOnIndicator': 'Coop_LockIndicator',
                  'PlayerShot_FindLockTarget': 'Coop_FindLockTarget',
                  'Actor_DrawOnRails': 'Coop_DrawOnRails', 'Actor_DrawAllRange': 'Coop_DrawAllRange'}.get(name, 'ML_' + name)
        weapon_entries.append(dict(space=ENGINE, address=address,
                                   expected=list(struct.unpack('>II', displaced)), target=target))
    retail_symbols = {name: int(value, 16) for name, value in re.findall(
        r'^(\w+) = (0x[\da-fA-F]+);', (weapon_source / 'symbols.ld').read_text(), re.M)}
    adapters.append(dict(sources=[weapon_source / 'multilock.c', weapon_source / 'multilock_gfx.c', weapon_hooks],
                         hooks=weapon_entries, symbols=retail_symbols, exports=['ML_Layout']))
    hooks=[h for a in adapters for h in a.get('hooks',[])]
    for h in hooks:
        if h.get('space')=='engine':h['space']=ENGINE
    patches=[p for a in adapters for p in a.get('patches',[])]
    trampolines=['.set noreorder','.set noat','.text']
    for address,name in CORE_HOOKS:
        expected=list(struct.unpack_from('>II',rom,address-0x80000000+0xC00))
        # Trampolines must never relocate a PC-relative branch or jump.
        for word in expected:
            assert word>>26 not in (1,2,3,4,5,6,7), (name,hex(word))
        trampolines += ['.globl Reverse_Original'+name,'Reverse_Original'+name+':',
                       *['.word '+hex(w) for w in expected], 'j '+hex(address+8),'nop']
        hooks.append(dict(space=ENGINE,address=address,expected=expected,target='Reverse_'+name))
    trampoline=campaign/'core_hooks.S';trampoline.write_text('\n'.join(trampolines)+'\n')
    engine=[h for h in hooks if h.get('space',0)==ENGINE]
    for h in engine:
        actual=list(struct.unpack_from('>II',rom,h['address']-0x80000000+0xC00))
        assert actual==h['expected'], (h['target'],actual,h['expected'])
    install=['#include "global.h"','extern volatile u32 gReverseProof[4];']
    install += ['extern void '+h['target']+'(void);' for h in engine]
    install += ['void Reverse_InstallHooks(void) {','volatile u32* p; u32 target;']
    for h in engine:
        install += [f'p=(volatile u32*){h["address"]:#x};',
            f'target=0x08000000 | (((u32){h["target"]} & 0x0fffffff)>>2);',
            'if (p[0] != target) {',
            f'if (p[0] != {h["expected"][0]:#x}) {{ gReverseProof[3]={h["address"]:#x}; return; }}',
            'p[0]=target; p[1]=0;',
            '__asm__ volatile("cache 0x19,0(%0)\\ncache 0x19,4(%0)\\ncache 0x10,0(%0)\\ncache 0x10,4(%0)\\nsync" :: "r"(p) : "memory");', '}']
    install += ['}']
    installer=campaign/'install.c';installer.write_text('\n'.join(install)+'\n')
    symbols={'BolseN64_DrawLaser':report['symbols']['BolseN64_DrawLaser'],
             'gBolseEnemyDropId':report['symbols']['gBolseEnemyDropId'],'D_ending_80196D00':0x80196D00,'sinf':0x80023090,'cosf':0x80023250,
             'floorf':0x8001FE60,'ceilf':0x8001FE98}
    for a in adapters:symbols.update(a.get('symbols',{}))
    # Newly named original symbols take priority over historical spellings.
    ledger=(build/'symbols.ld').read_text()
    ledger=re.sub(r'PROVIDE\((\w+) = (0x[0-9a-fA-F]+)\);',
        lambda m:'' if m[1] in symbols else m[0],ledger)
    ledger+='\n'+'\n'.join(f'PROVIDE({n} = {v:#x});' for n,v in symbols.items())
    (campaign/'symbols.ld').write_text(ledger)
    flags=[*bolse.FLAGS,'-std=gnu17','-Os','-ffreestanding','-fno-builtin',
        '-fno-stack-protector','-ffunction-sections','-fdata-sections','-fno-math-errno',
        f'-DVENOM_TEMPLE={int(args.escape == "temple")}', '-DNDEBUG','-D_LANGUAGE_C' ,'-DF3DEX_GBI','-I'+str(build/'original/include'),
        '-I'+str(ROOT/'include'),'-I'+str(source)]
    objects=[]
    for index,a in enumerate([dict(sources=[source/'core.c',trampoline,installer],include_dirs=[]),*adapters]):
        for j,unit in enumerate(a['sources']):
            obj=campaign/f'unit-{index}-{j}.o';objects.append(obj)
            extra=['-I'+str(p) for p in a.get('include_dirs',[])]
            run('gcc',*(bolse.FLAGS if Path(unit).suffix=='.S' else flags+extra),'-c',unit,'-o',obj)
    defined=set()
    for obj in objects:
        for line in run('nm','-g','--defined-only',obj).splitlines():
            col=line.split()
            if len(col)==3:defined.add(col[2])
    # Historical absolute symbols can capture --undefined roots before section GC.
    # A compiled replacement must never bind to its original cartridge entry.
    ledger=re.sub(r'PROVIDE\((\w+) = (0x[0-9a-fA-F]+)\);',
        lambda m:'' if m[1] in defined else m[0],ledger)
    (campaign/'symbols.ld').write_text(ledger)
    exports=['Reverse_Boot',*[h['target'] for h in hooks],*[n for a in adapters for n in a.get('exports',[])]]
    linker=f'''OUTPUT_ARCH(mips)
ENTRY(Reverse_Boot)
INCLUDE {campaign/'symbols.ld'}
SECTIONS {{
 . = {RAM:#x};
 .reverse_state : {{ KEEP(*(.reverse_state)) }}
 .text : {{ *(.text*) }}
 .rodata : {{ *(.rodata*) }}
 .data : {{ *(.data*) *(.sdata*) }}
 .bss (NOLOAD) : {{ *(.bss*) *(.sbss*) *(COMMON) }}
 . = ALIGN(16); Reverse_End = .;
 ASSERT(Reverse_End <= 0x80800000, "Reverse campaign exceeds Expansion Pak")
 /DISCARD/ : {{ *(.MIPS.abiflags) *(.reginfo) *(.comment) *(.pdr) *(.eh_frame*) *(.gnu.attributes) }}
}}
'''
    (campaign/'reverse.ld').write_text(linker)
    run('ld','-m','elf32bsmip','--gc-sections',*['--undefined='+n for n in set(exports)],
        '-T',campaign/'reverse.ld','-Map',campaign/'reverse.map','-o',campaign/'reverse.elf',*objects)
    run('objcopy','-O','binary',campaign/'reverse.elf',campaign/'reverse.bin')
    names={}
    for line in run('nm','-n',campaign/'reverse.elf').splitlines():
        col=line.split()
        if len(col)==3:names[col[2]]=int(col[0],16)
    for h in hooks:
        assert RAM<=names[h['target']]<names['Reverse_End'], h['target']
    image=(campaign/'reverse.bin').read_bytes()
    image+=bytes(names['Reverse_End']-RAM-len(image))
    assert report['module_ram']+report['module_image_bytes']<=RAM
    def append(data):
        rom.extend(bytes(-len(rom)%16));offset=len(rom);rom.extend(data);return offset
    module_rom=append(image)
    preset_address = names['gCoopPilotPreset']
    preset_offset = module_rom + preset_address - RAM
    assert rom[preset_offset:preset_offset+12] == struct.pack('>II4B', 0x4350494C, 1, 0, 1, 2, 3)
    pilot_preset = dict(symbol='gCoopPilotPreset', rom_offset=preset_offset,
        ram_address=preset_address, byte_length=12, byte_order='big',
        magic='CPIL', magic_hex='4350494c', version=1, version_offset=4,
        pilot_ids_offset=8, pilot_count=4, default_pilot_ids=[0,1,2,3],
        pilots=[dict(id=index, name=name, rgb=rgb) for index, (name, rgb) in enumerate([
            ('Wolf',[255,30,0]), ('Krystal',[90,90,255]), ('Kami',[0,220,160]), ('Panther',[255,220,0])])],
        duplicate_colors='First occurrence keeps its base hue; duplicates take the next unused crew hue, reserving all selected base hues.',
        invalid_ids='Each invalid ID falls back to its slot ID; invalid magic or version restores all defaults.',
        scope='Reverse campaign co-op pilot names, HUD, weapons, reticles, charges and teammate badges; shared vehicle models.')
    overlays={}
    def space(virtual):
        if virtual not in overlays:overlays[virtual]=bolse.raw_segment(rom,virtual)
        return overlays[virtual][0]
    # Undo the standalone Bolse boot shortcut, retaining normal menu startup.
    stock_menu,_=bolse.raw_segment(original,0xEBFBE0)
    menu=space(0xEBFBE0)
    for offset in (0x18204,0x1829C,0x18300,0x18308):menu[offset:offset+4]=stock_menu[offset:offset+4]
    rom[0xA3998:0xA399C]=original[0xA3998:0xA399C]
    # Native portrait policy selects the shared red/blue text flag, including Venom rivals.
    from radio_colors_rom import START, END, ORIGINAL, replacement
    assert bytes(rom[START:END]) in (ORIGINAL,replacement())
    rom[START:END]=ORIGINAL
    for h in hooks:
        if not h.get('space'):continue
        if h['target']=='Map_Setup_Menu':continue
        raw=space(h['space']);offset=h['address']-0x80187520
        for i,(old,new) in enumerate(zip(h['expected'],[bolse.jump(names[h['target']]),0])):
            bolse.patch_word(raw,offset+4*i,old,new)
    for p in patches:
        if p['space'] in (ENGINE,'engine'):
            raw=rom;offset=p['address']-0x80000000+0xC00
        else:
            raw=space(p['space']);offset=p['address']-0x80187520
        for i,(old,new) in enumerate(zip(p['expected'],p['replacement'])):
            bolse.patch_word(raw,offset+4*i,old,new)
    defines=dict(BOLSE_ROM=0xB0000000+report['module_rom'],
        BOLSE_END=report['module_ram']+report['module_image_bytes'],REVERSE_RAM=RAM,
        REVERSE_ROM=0xB0000000+module_rom,REVERSE_END=names['Reverse_End'],REVERSE_BOOT=names['Reverse_Boot'], COOP_MENU=names['Coop_MenuUpdate'], COOP_DRAW=names['Coop_MenuDraw'])
    run('gcc',*bolse.FLAGS,*[f'-D{k}={v:#x}' for k,v in defines.items()],'-c',source/'loader.S','-o',campaign/'loader.o')
    run('ld','-m','elf32bsmip','-Ttext','0x8019f600','-e','Reverse_Loader','-o',campaign/'loader.elf',campaign/'loader.o')
    run('objcopy','-j','.text','-O','binary',campaign/'loader.elf',campaign/'loader.bin')
    loader=(campaign/'loader.bin').read_bytes();assert len(loader)<=0x200
    offset=0x8019f600-0x80187520
    assert menu[offset:offset+8]==stock_menu[offset:offset+8]
    menu[offset:offset+len(loader)]=loader
    loader_names={col[2]:int(col[0],16) for line in run('nm',campaign/'loader.elf').splitlines()
                  if len(col:=line.split())==3}
    vs_offset=0x80193C4C-0x80187520
    assert menu[vs_offset:vs_offset+8] == bytes.fromhex('27bdff803c08801c')
    struct.pack_into('>II',menu,vs_offset,bolse.jump(loader_names['Coop_Loader']),0)
    draw_offset=0x801944F0-0x80187520
    assert menu[draw_offset:draw_offset+8] == bytes.fromhex('27bdffb0afbf004c')
    struct.pack_into('>II',menu,draw_offset,bolse.jump(loader_names['Coop_DrawLoader']),0)
    for virtual,(raw,index) in overlays.items():
        start=append(raw);struct.pack_into('>4I',rom,TABLE+index*16,virtual,start,start+len(raw),0)
    assert len(rom)<=32*1024*1024
    rom.extend(bytes(32*1024*1024-len(rom)))
    from intro_cards_rom import patch as patch_intro_cards
    patch_intro_cards(rom, reserved_end=module_rom+len(image))
    from versus_colors_rom import patch as patch_versus_colors
    report['versus_colors'] = patch_versus_colors(rom)
    struct.pack_into('>II',rom,0x10,*calculate_crcs(rom))
    args.output.parent.mkdir(parents=True,exist_ok=True)
    staging=args.output.with_suffix('.z64.tmp')
    staging.write_bytes(rom)
    staging.replace(args.output)
    report['venom_escape'] = args.escape
    report['venom_course'] = next(a['course'] for a in adapters if 'course' in a)
    report.update(format='starwolf64-reverse-n64-v2',rom_sha256=hashlib.sha256(rom).hexdigest(),
        campaign_symbols=names,campaign_ram=RAM,campaign_rom=module_rom,campaign_image_bytes=len(image),
        campaign=dict(name='reverse-story',status='n64-integrated',
            flight_mode='6dof',flight_starts_enabled=True,native_routes=routes,
            multilock=True, local_coop=dict(menu='versus',players=[2,3,4],split_screen=True,pilot_preset=pilot_preset), n64_missions=dict(meteo='crusher',bolse='ported',venom='ported',titania='ported'),
            n64_route_graph='vanilla-reversed',boot_mission='venom-2',bolse_continuation='reverse-map'))
    args.output.with_suffix('.json').write_text(json.dumps(report,indent=2)+'\n')
    print(f'Reverse campaign ROM: {args.output}; module {len(image):,} bytes; end {names["Reverse_End"]:#x}')

if __name__=='__main__':main()
