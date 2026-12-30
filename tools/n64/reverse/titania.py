"""Adapt the shared native Titania encounter and pack its cartridge-only resources."""
from pathlib import Path
import re


def prepare(root: Path, build: Path, base_rom: bytes):
    from build_bolse_rom import raw_segment
    from build_wolfen import manifest
    from crew_portraits import encode_rgba16
    from PIL import Image

    out = build / 'titania'
    out.mkdir(parents=True, exist_ok=True)
    declarations = ['#pragma once']
    asm = ['.section .rodata.titania_assets,"a",@progbits']

    def blob(name, data, ctype='u8'):
        file = out / (name + '.bin')
        file.write_bytes(data)
        asm.extend(['.balign 16', '.globl ' + name, name + ':', '.incbin "' + str(file.resolve()) + '"'])
        declarations.append(f'extern {ctype} {name}[];')

    def asset(stem, source, target, size, ctype='u8'):
        virtual, entries = manifest(stem)
        raw, _ = raw_segment(base_rom, virtual)
        offset = int(entries[source]['offset'], 16) & 0xffffff
        entry = entries[source]
        length = min(size, int(entry['colors'])*2) if entry.get('format') == 'TLUT' else size
        data = bytes(raw[offset:offset+length])
        if len(data) != length:
            raise ValueError('Truncated Titania resource: '+source)
        blob(target, data + bytes(size-length), ctype)

    # The original Great Fox is segment E. Relocate only display-list pointer arguments.
    virtual, entries = manifest('ast_great_fox')
    raw, _ = raw_segment(base_rom, virtual)
    visited, relocations = set(), {}
    import struct
    def display_list(start):
        if start in visited:
            return
        visited.add(start)
        for at in range(start, len(raw)-7, 8):
            w0, w1 = struct.unpack_from('>II', raw, at)
            op = w0 >> 24
            if op in (0x04, 0x06, 0xfd, 0x01) and w1 >> 24 == 0xe and (w1 & 0xffffff) < len(raw):
                relocations[at+4] = w1 & 0xffffff
                if op == 0x06:
                    display_list(w1 & 0xffffff)
            if op == 0xb8 or (op == 0x06 and (w0 >> 16) & 0xff):
                return
        raise ValueError('Unterminated Great Fox display list')
    for entry in entries.values():
        if entry['type'] == 'GFX':
            display_list(int(entry['offset'], 16) & 0xffffff)
    great_fox = out / 'great-fox.bin'
    great_fox.write_bytes(raw)
    asm += ['.balign 16', '.globl TitaniaN64_GreatFoxData', 'TitaniaN64_GreatFoxData:']
    offset = 0
    for at, target in sorted(relocations.items()):
        if at > offset:
            asm.append(f'.incbin "{great_fox.resolve()}",{offset},{at-offset}')
        asm.append(f'.word TitaniaN64_GreatFoxData+{target}-0x80000000')
        offset = at+4
    asm.append(f'.incbin "{great_fox.resolve()}",{offset},{len(raw)-offset}')
    for source, name in [('aGreatFoxIntactDL','TitaniaN64_GreatFoxIntact'),('aGreatFoxDamagedDL','TitaniaN64_GreatFoxDamaged')]:
        offset = int(entries[source]['offset'], 16) & 0xffffff
        asm += ['.globl '+name, f'.set {name},TitaniaN64_GreatFoxData+{offset}']
        declarations.append(f'extern Gfx {name}[];')

    for name, source in [('Fox','aFoxPortraitTex'),('Falco','aFalcoPortraitTex'),('Peppy','aPeppyPortraitTex'),('Slippy','aSlippyPortraitTex'),('Rob','D_1009C80')]:
        asset('ast_common', source, 'TitaniaN64_'+name+'Portrait', 44*44*2, 'u16')
    asset('ast_star_wolf','D_STAR_WOLF_F00B580','TitaniaN64_WolfPortrait',44*44*2,'u16')
    asset('ast_allies','D_D000170','TitaniaN64_AndrossPortrait',44*44*2,'u16')
    for name in ['kami','krystal']:
        with Image.open(root/'assets/crew_portraits/native'/(name+'_closed.rgba16.png')) as image:
            blob('TitaniaN64_'+name.title()+'Portrait',encode_rgba16(image),'u16')
    for source, target, size, ctype in [
        ('aVsHandicapFrameTex','Frame',80*71//2,'u8'),('aVsHandicapFrameTLUT','FramePalette',32,'u16'),
        ('D_VS_MENU_70044D0','Label',64*19,'u8'),('D_VS_MENU_7004990','LabelPalette',512,'u16'),
        ('D_VS_MENU_7004050','ButtonA',256,'u8'),('D_VS_MENU_7004150','ButtonAPalette',512,'u16'),
        ('D_VS_MENU_70041F0','ButtonB',256,'u8'),('D_VS_MENU_70042F0','ButtonBPalette',512,'u16'),
        ('D_VS_MENU_7003F10','TankIcon',256,'u8')]:
        asset('ast_vs_menu',source,'TitaniaN64_'+target,size,ctype)
    asset('ast_common','aRadarMarkArwingTex','TitaniaN64_ArwingIcon',256)
    (out/'titania_assets.S').write_text('\n'.join(asm)+'\n')
    (out/'titania_assets.h').write_text('\n'.join(declarations)+'\n')

    source = (root/'src/overlays/ovl_i5/reverse_titania.inc').read_text()
    source = re.sub(r'^#include .*\n', '', source, flags=re.M)
    # Host archive aliases are replaced by extracted original assets and authored portraits.
    source = re.sub(r'    if \(Campaign_IsReverse\(\)\) \{.*?\n    \} else \{\n(.*?)\n    \}', r'\1', source, count=1, flags=re.S)
    source = re.sub(r'    if \(line->crewFace .*?\n    \} else if .*?\n    \}', '''    if (line->crewFace == FACE_SLIPPY) portrait = TitaniaN64_KamiPortrait;
    if (line->crewFace == FACE_PEPPY) portrait = TitaniaN64_KrystalPortrait;''', source, count=1, flags=re.S)
    source = re.sub(r'^    (?:FleetPaint previous|if \(role == RT_FIGHTER\) gFleetPaint|gFleetPaint = previous).*?;\n', '', source, flags=re.M)
    for old,new in {
        'aGreatFoxIntactDL':'TitaniaN64_GreatFoxIntact','aGreatFoxDamagedDL':'TitaniaN64_GreatFoxDamaged',
        'D_1009C80':'TitaniaN64_RobPortrait','D_D000170':'TitaniaN64_AndrossPortrait',
        'aFoxPortraitTex':'TitaniaN64_FoxPortrait','aFalcoPortraitTex':'TitaniaN64_FalcoPortrait',
        'aPeppyPortraitTex':'TitaniaN64_PeppyPortrait','aSlippyPortraitTex':'TitaniaN64_SlippyPortrait',
        'D_STAR_WOLF_F00B580':'TitaniaN64_WolfPortrait',
    }.items():
        source = re.sub(r'\b'+old+r'\b',new,source)
    source = source.replace('const char* portrait = NULL;', 'u16* portrait = NULL;')
    anchor = '        Object_SetInfo(&actor->info, actor->obj.id);'
    assert source.count(anchor)==1
    source = source.replace(anchor, anchor+'\n        actor->info.action = (ObjectFunc)TitaniaN64_ActorUpdate;\n        actor->info.draw = (ObjectFunc)TitaniaN64_ActorDraw;')
    assert '__OTR__' not in source and 'gReverseTitaniaAssets' not in source
    (out/'titania_native.inc').write_text(source)
    return {
        'sources':[root/'tools/n64/reverse/titania.c',root/'tools/n64/reverse/titania_hooks.S',out/'titania_assets.S'],
        'include_dirs':[out],
        'exports':['TitaniaN64_AfterSetup','TitaniaN64_RefreshAssets','TitaniaN64_LevelStart','TitaniaN64_LevelComplete','TitaniaN64_GorasUpdate','TitaniaN64_GorasDraw','TitaniaN64_DrawRadio'],
        'symbols':{'D_i5_801BBEF0':0x801BBEF0,'D_i5_801BBEF4':0x801BBEF4,'D_i5_801BBF00':0x801BBF00,'D_i5_801BCDC8':0x801BCDC8,'gTiStartLandmaster':0x80177BAC,'gGreatFoxIntact':0x80177B8C,'gPauseEnabled':0x801779BC,'gFadeoutType':0x8017837C},
        # Stock clear-screen HUD forces every Titania result to accomplished.
        # Remove only its Titania branch; retain the delay-slot mission-status save.
        'patches':[{'space':0,'address':0x80086E28,'expected':[0x1041000D],'replacement':[0]}],
        'hooks':[
            {'space':0xE6A810,'address':0x8018769C,'expected':[0x27BDFF98,0xAFB00028],'target':'TitaniaN64_LevelStart'},
            {'space':0xE6A810,'address':0x801882CC,'expected':[0x27BDFF88,0xAFB10028],'target':'TitaniaN64_LevelComplete'},
            {'space':0xE6A810,'address':0x80197A94,'expected':[0x27BDFFB8,0xAFB00020],'target':'TitaniaN64_GorasUpdate'},
            {'space':0xE6A810,'address':0x801982A8,'expected':[0x27BDFED8,0xAFB30050],'target':'TitaniaN64_GorasDraw'},
        ],
    }
