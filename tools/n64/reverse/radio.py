"""Compile native campaign portrait and allegiance policy against the cartridge ABI."""
from pathlib import Path
import re
import struct


def prepare(root: Path, build: Path, base_rom: bytes):
    from build_wolfen import manifest

    out = build / 'radio'
    out.mkdir(parents=True, exist_ok=True)
    native = (root / 'src/engine/fox_radio.c').read_text()
    start = native.index('void func_radio_800BAAE8(void) {')
    end = start + native[start:].index('{')
    depth = 1
    end += 1
    while depth:
        depth += (native[end] == '{') - (native[end] == '}')
        end += 1
    source = native[start:end].replace('func_radio_800BAAE8', 'RadioN64_DrawPortrait', 1)
    source = source.replace('    CALL_EVENT(PreSetupRadioMsgEvent, &sRadioUseRedBox);\n', '')
    source = source.replace('    if ((radioPortraitTex != NULL)',
                            '    radioPortraitTex = (u16*)((u32)radioPortraitTex & 0x1FFFFFFF);\n'
                            '    if ((radioPortraitTex != NULL)', 1)
    source = re.sub(r'    u16\* crewPortrait = .*?;\n    if .*? = crewPortrait;\n', '', source)
    header = ['#include "global.h"',
              '#define SETUPDL_76_OPTIONAL SETUPDL_76',
              'extern s32 sRadioUseRedBox;',
              'extern const char* VenomMission_RadioName(s32 character);',
              'extern bool VenomMission_IsArena(void);',
              'extern u16* VenomMission_RadioPortrait(s32 character);',
              '#undef gSPDisplayList',
              '#define gSPDisplayList(pkt,dl) gDma1p(pkt,G_DL,((u32)(dl)&0x1FFFFFFF),0,G_DL_PUSH)']
    resident = (build.parents[1] / 'symbols.ld').read_text()
    available = {}
    for file in sorted((root / 'assets/yaml/us/rev1').glob('*.yaml')):
        if file.stem == 'ast_audio':
            continue
        _, entries = manifest(file.stem)
        for name, entry in entries.items():
            if re.search(r'\b' + re.escape(name) + r'\b', source):
                available[name] = (file.stem, entry)
    textures = set(re.findall(r'radioPortraitTex = ([A-Za-z_]\w*);', source)) - {'NULL', 'rival'}
    missing = textures - available.keys()
    if missing:
        raise ValueError('Unknown cartridge radio assets: ' + repr(sorted(missing)))
    for name in sorted(textures):
        stem, entry = available[name]
        if stem in ('ast_common', 'ast_star_wolf') and re.search(r'^'+re.escape(name)+r'\s*=', resident, re.M):
            header.append('extern u16 ' + name + '[];')
        else:
            header.append(f'#define {name} ((u16*){entry["offset"]})')
    assert '__OTR__' not in source and 'CALL_EVENT' not in source
    file = out / 'radio_native.c'
    file.write_text('\n'.join(header) + '\n\n' + source + '\n')
    expected = [0x27BDFFB8, 0x3C038018]
    actual = list(struct.unpack_from('>II', base_rom, 0xBAAE8 + 0xC00))
    if actual != expected:
        raise ValueError('Radio portrait hook requires untouched US 1.1 function entry')
    return {
        'sources': [file],
        'include_dirs': [],
        'exports': ['RadioN64_DrawPortrait'],
        'symbols': {},
        'hooks': [{'space': 'engine', 'address': 0x800BAAE8,
                   'expected': expected, 'target': 'RadioN64_DrawPortrait'}],
    }
