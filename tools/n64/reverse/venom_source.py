"""Generate the Venom cartridge adapter from the native mission and cloud scene."""
from pathlib import Path
import re
import struct
import sys
from n64.reverse.venom_course import generate as generate_course


def function(source, name):
    match = re.search(r"^(?:static )?[\w* ]+\b" + re.escape(name) + r"\([^;]*?\)\s*\{", source, re.M)
    if not match:
        raise ValueError("Missing native function: " + name)
    start = match.start()
    pos = match.end()
    depth = 1
    while depth:
        if source[pos] == '{': depth += 1
        elif source[pos] == '}': depth -= 1
        pos += 1
    return source[start:pos] + '\n'


def prepare(root, build, base_rom):
    root, build = Path(root), Path(build)
    build.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(root / 'tools'))
    from build_bolse_rom import raw_segment
    from build_wolfen import manifest
    rom = base_rom if isinstance(base_rom, (bytes, bytearray)) else Path(base_rom).read_bytes()
    assets = {}
    assembly = ['.section .rodata.venom_assets,"a",@progbits']
    for stem, symbol in [('ast_common', 'gVenomN64Common'), ('ast_enmy_planet', 'gVenomN64EnemyPlanet'),
                         ('ast_radio', 'gVenomN64Radio')]:
        virtual, _ = manifest(stem)
        raw, _ = raw_segment(rom, virtual)
        assets[stem] = raw
        path = build / ('venom_' + stem + '.bin')
        path.write_bytes(raw)
        assembly += ['.balign 16', '.globl ' + symbol, symbol + ':', '.incbin "' + str(path.resolve()) + '"']
    virtual, _ = manifest('ast_venom_1')
    venom1, _ = raw_segment(rom, virtual)
    course = generate_course(venom1, build)
    assets['venom_title'] = venom1[0xD80:0x1B80]
    title_path = build / 'venom_title.bin'
    title_path.write_bytes(assets['venom_title'])
    assembly += ['.balign 16', '.globl gVenomN64Title', 'gVenomN64Title:',
                 '.incbin "' + str(title_path.resolve()) + '"']
    # Load the original faces before any of the crew portrait substitutions.
    from wolf_portraits import station_portrait_payloads
    rucker = station_portrait_payloads('rucker')
    portraits = bytearray()
    for segment, offset in (('ast_star_wolf', 0), ('ast_star_wolf', 0x7900), ('ast_allies', 0x7a70)):
        raw, _ = raw_segment(rom, manifest(segment)[0])
        portraits.extend(raw[offset:offset + 2 * 44 * 44 * 2])
    portraits.extend(rucker['closed'] + rucker['talking'])
    assert len(portraits) == 4 * 2 * 44 * 44 * 2
    assets['rivals'] = portraits
    faces = build / 'rivals.bin'
    faces.write_bytes(portraits)
    assembly += ['.balign 16', '.globl gReverseFaces', 'gReverseFaces:', '.incbin "' + str(faces.resolve()) + '"']
    asm = build / 'venom_assets.S'
    asm.write_text('\n'.join(assembly) + '\n')

    radio = assets['ast_radio']
    messages = {}
    for at in range(0xCCAC, len(radio) - 7, 8):
        ident, pointer = struct.unpack_from('>iI', radio, at)
        if ident < 0 or not pointer:
            break
        offset = pointer - 0x80179010
        if not 0 <= offset < len(radio):
            raise ValueError('Original radio pointer outside its segment')
        messages[ident] = offset

    native = (root / 'src/engine/fox_venom_mission.c').read_text()
    co = (root / 'src/overlays/ovl_i1/fox_co.c').read_text()
    allrange = (root / 'src/engine/fox_360.c').read_text()
    hud = (root / 'src/engine/fox_hud.c').read_text()
    effects = (root / 'src/engine/fox_effect.c').read_text()
    radio_source = (root / 'src/engine/fox_radio.c').read_text()
    native = re.sub(r'^#include.*\n', '', native, flags=re.M)
    native = re.sub(r'static const ALIGN_ASSET\(2\) char sStarFoxArwingDL\[\] =\s*"[^"]+";', '', native)
    native = native.replace('extern Vec3f sStarWolfSpawnPos[4];', '')
    native = native.replace('extern f32 sStarWolfVE2SpawnRot[4];', '')
    native = native.replace('extern void HUD_ShieldGaugeBars_Draw(f32, f32, f32, f32, f32);', '')
    native = native.replace('extern void Venom1_80198414(void);', '')
    native = native.replace('char path[96];', '')
    native = native.replace('Message_RawId(*message)', 'Message_IdFromPtr(*message)')
    native = native.replace('    snprintf(path, sizeof(path), "ast_radio/gMsg_ID_%d", target);', '')
    native = native.replace('Reverse_BaseData(path)', 'VenomN64_Message(target)')
    native = native.replace(function(native, 'VenomMission_RadioPortrait'), '''u16* VenomMission_RadioPortrait(s32 character) {
    extern u16 gReverseFaces[4][2][44 * 44];
    s32 id = character & ~1;
    if (!gVersusMode && id == RCID_BOSS_METEO) return gReverseFaces[0][character & 1];
    if (!gVersusMode && id == RCID_BILL) return gReverseFaces[1][character & 1];
    if (VenomMission_IsEscape() && id == RCID_BOSS_CORNERIA2) return gReverseFaces[2][character & 1];
    if (VenomMission_IsEscape() && id == RCID_BOSS_CORNERIA) return gReverseFaces[3][character & 1];
    static const u32 offsets[4][2] = {{0x50E0,0x6000},{0x32A0,0x41C0},{0xD900,0xE820},{0xBAC0,0xC9E0}};
    s32 pilot = VenomMission_EnemyPilot(character);
    return VenomMission_IsArena() && pilot >= 0 ? (u16*)(gVenomN64Common + offsets[pilot][character & 1]) : NULL;
}
''')
    native = native.replace(function(native, 'VenomMission_DrawEnemyLaser'), '''bool VenomMission_DrawEnemyLaser(PlayerShot* shot) {
    if (!VenomMission_IsArena() || !shot->unk_58 || shot->sourceId < NPC_SHOT_ID + AI360_WOLF ||
        shot->sourceId > NPC_SHOT_ID + AI360_ANDREW) return false;
    RCP_SetupDL_21();
    Matrix_Scale(gGfxMatrix, 2.0f, 2.0f, 10.0f, MTXF_APPLY);
    Matrix_RotateY(gGfxMatrix, M_PI, MTXF_APPLY);
    Matrix_SetGfxMtx(&gMasterDisp);
    gSPSegment(gMasterDisp++, 1, (u32)gVenomN64Common & 0x1FFFFFFF);
    gSPDisplayList(gMasterDisp++, (u32)(gVenomN64Common + 0x1AED0) & 0x1FFFFFFF);
    gSPSegment(gMasterDisp++, 1, gSegments[1] & 0x1FFFFFFF);
    return true;
}
''')
    native = native.replace('    gSPDisplayList(gMasterDisp++, sStarFoxArwingDL);', '''    gSPSegment(gMasterDisp++, 4, (u32)gVenomN64EnemyPlanet & 0x1FFFFFFF);
    gSPDisplayList(gMasterDisp++, (u32)(gVenomN64EnemyPlanet + 0x18A0) & 0x1FFFFFFF);
    gSPSegment(gMasterDisp++, 4, gSegments[4] & 0x1FFFFFFF);''')
    # Both departures use the same arena and equipment handoff. The city
    # uses the loaded Corneria segment, the temple uses its mirrored schedule.
    city_offset = int(manifest('ast_corneria')[1]['aCoOnRailsLevelObjects']['offset'], 16)
    native = native.replace('gLevelObjectInits[LEVEL_CORNERIA]', f'((ObjectInit*){city_offset:#x})')
    native = native.replace('gCurrentLevel == LEVEL_CORNERIA', 'gCurrentLevel == VENOM_ESCAPE_LEVEL')
    native = native.replace('gNextLevel = LEVEL_CORNERIA;', 'gNextLevel = VENOM_ESCAPE_LEVEL;')
    native = native.replace('void VenomMission_InitEscape(', 'static void VenomN64_InitCity(')
    native += '\n' + (root / 'tools/n64/reverse/venom_course.c').read_text()
    native = native.replace('HUD_ShieldGaugeBars_Draw(', 'VenomN64_ShieldBar(')

    cloud = '\n'.join(function(co, name) for name in ['Corneria_SetupClouds', 'Corneria_SpawnClouds', 'Corneria_CsTeamSetup', 'Cutscene_CloudOpening'])
    cloud = cloud.replace('    PRINTF("Enms[1].obj.mode %d\\n", gActors[1].obj.status);', '')
    arrays = co[co.index('f32 sCoLevelStartTeamXpos'):co.index('void Corneria_CsTeamSetup')]
    spawn = allrange[allrange.index('Vec3f sStarWolfSpawnPos'):allrange.index('s32 gAllRangeSpawnEvent')]
    spawn += function(allrange, 'ActorAllRange_SpawnStarWolf')
    team_status = function(hud, 'HUD_SetMissionTeamStatus').replace('HUD_SetMissionTeamStatus', 'VenomN64_SaveTeamStatus')
    prefix = '#include "venom_compat.h"\n'
    prefix += (root / 'include/venom_mission.h').read_text() + '\n'
    prefix += '\n'.join('#define gMsg_ID_%d ((u16*)(gVenomN64Radio + 0x%x))' % (ident, offset) for ident, offset in sorted(messages.items())) + '\n'
    prefix += 'extern u8 gVenomN64Common[], gVenomN64EnemyPlanet[], gVenomN64Radio[];\n'
    prefix += 's32 gAllRangeFrameCount;\nstatic s32 sVenomStarWolfKillTimer;\n'
    prefix += 'typedef struct { s32 id; u32 offset; } VenomN64Message;\nstatic const VenomN64Message sVenomN64Messages[] = {\n'
    prefix += '\n'.join('{%d,0x%x},' % pair for pair in sorted(messages.items())) + '\n};\n'
    prefix += '''u16* VenomN64_Message(s32 id) {
    for (s32 i = 0; i < ARRAY_COUNT(sVenomN64Messages); i++)
        if (sVenomN64Messages[i].id == id) return (u16*)(gVenomN64Radio + sVenomN64Messages[i].offset);
    return NULL;
}
s32 VenomN64_MessageId(u16* message) {
    for (s32 i = 0; i < ARRAY_COUNT(sVenomN64Messages); i++)
        if ((u8*)message == gVenomN64Radio + sVenomN64Messages[i].offset) return sVenomN64Messages[i].id;
    return -1;
}
'''
    shield = function(hud, 'TextureRect_CI8_2') + function(hud, 'HUD_ShieldGaugeBars_Draw')
    shield = shield.replace('TextureRect_CI8_2', 'VenomN64_TextureRectCI8')
    shield = shield.replace('HUD_ShieldGaugeBars_Draw', 'VenomN64_ShieldBar')
    shield = shield.replace('gSPWideTextureRectangle', 'gSPTextureRectangle')
    prefix += '#include "assets/ast_common.h"\n#define AVOID_UB\n' + shield + '\n#undef AVOID_UB\n'
    finish = '''static void VenomN64_FinishEscape(void) {
    VenomN64_SaveTeamStatus();
    gLifeCount[0] += ((gTotalHits % 100) + gHitCount) / 100;
    gTotalHits += gHitCount;
    gLeveLClearStatus[LEVEL_VENOM_1] = Play_CheckMedalStatus(200) + 1;
    gMissionStatus = MISSION_COMPLETE;
    gNextGameState = GSTATE_MAP;
    gLastGameState = GSTATE_PLAY;
    gNextLevelPhase = 0;
    gBgColor = 0;
    Audio_FadeOutAll(10);
    Audio_StopPlayerNoise(0);
    Audio_KillSfxBySource(gPlayer[0].sfxSource);
}
'''
    output = build / 'venom.c'
    ai_names = ['AllRange_PlayMessage', 'ActorAllRange_PlayMessage', 'ActorAllRange_StarWolfDefeatMesg',
                'AllRange_GetStarWolfHits', 'ActorAllRange_ChooseNewTarget',
                'ActorAllRange_CheckObjectNearbySpace', 'ActorAllRange_CheckObjectNearby',
                'ActorAllRange_CheckPlayerNearby', 'func_360_80031900',
                'ActorAllRange_ApplyDamage', 'ActorAllRange_Update']
    ai = '\n'.join(function(allrange, name) for name in ai_names)
    ai = re.sub(r'    PRINTF\([^;]*;', '', ai)
    ai = ai.replace('ActorAllRange_UpdateEvents(this);', 'VenomMission_ArenaEvents(this);')
    for name in ai_names:
        ai = re.sub(r'\b' + name + r'\b', 'VenomN64_' + name, ai)
    ai = ai.replace('ActorAllRange_UsesAdvancedRivalAI()', 'false')
    ai = ai.replace('sStarWolfKillTimer', 'sVenomStarWolfKillTimer')
    sparks = function(effects, 'Effect_Effect393_Setup') + function(effects, 'Effect_Effect393_Spawn')
    for name in ['Effect_Effect393_Setup', 'Effect_Effect393_Spawn']:
        sparks = sparks.replace(name, 'VenomN64_' + name)
        ai = ai.replace(name, 'VenomN64_' + name)
    sector_path = allrange[allrange.index('Vec3f sSectorZRetreatPath'):allrange.index('void ActorAllRange_Update(')]
    ai = '''#include "assets/ast_venom_2.h"
/* This specialization is dispatched only for the opening Venom arena. */
#define gCurrentLevel LEVEL_VENOM_2
#define gLevelMode LEVELMODE_ALL_RANGE
''' + sector_path + ai + '\n#undef gCurrentLevel\n#undef gLevelMode\n'
    # Stock Radio_PlayMessage sets layout; the native port moved it into its draw path.
    positions = function(radio_source, 'Radio_CalculatePositions')
    positions = positions.replace('Radio_CalculatePositions', 'VenomN64_RadioPositions')
    positions = positions.replace('CVarGetInteger("gRadioCommBox.expand", 0)', '0')
    positions = re.sub(r'OTRGetRectDimensionFromLeftEdgeOverride\(([^()]*)\)', r'\1', positions)
    radio_play = function(radio_source, 'Radio_PlayMessage').replace('void Radio_PlayMessage(', 'void VenomN64_RadioPlayMessage(')
    radio_play = radio_play.replace('AquasPhoto_ExchangeActive()', 'false').replace('VoiceBlips_IsActive()', 'false')
    radio_play = radio_play.replace('Message_RawId(msg)', 'Message_IdFromPtr(msg)')
    radio_play = (root / 'src/engine/reverse_radio.inc').read_text() + '\n' + radio_play
    radio_play = positions + radio_play.replace('    gRadioState = 100;',
                                                '    VenomN64_RadioPositions();\n    gRadioState = 100;')
    title = function(hud, 'HUD_TitleCard_Draw').replace('HUD_TitleCard_Draw', 'VenomN64_TitleCardDraw')
    title = title.replace('SETUPDL_76_OPTIONAL', 'SETUPDL_76')
    title = title.replace('    Lib_TextureRect_IA8(&gMasterDisp, sLevelTitleCard[levelIdx].titleCardTex, sLevelTitleCard[levelIdx].titleCardWidth,\n                        sLevelTitleCard[levelIdx].titleCardHeight, x2, y2, 1.0f, 1.0f);',
        '    for (i = 0; i < sLevelTitleCard[levelIdx].titleCardHeight; i++) {\n'
        '        u8* texture = VenomMission_IsArena() ? gVenomN64Title : sLevelTitleCard[levelIdx].titleCardTex;\n'
        '        Lib_TextureRect_IA8(&gMasterDisp, texture + sLevelTitleCard[levelIdx].titleCardWidth*i,\n'
        '            sLevelTitleCard[levelIdx].titleCardWidth, 1, x2, y2+i, 1.0f, 1.0f);\n    }')
    title_prefix = '#include "fox_hud.h"\nextern LevelTitleCard sLevelTitleCard[];\nextern u8 gVenomN64Title[];\n'
    title_prefix += 'extern s32 HUD_GetLevelIndex(void);\nextern void HUD_VenomTitleCard_Draw(void);\n'
    title_prefix += 'extern void HUD_TeammateStatus_Draw(void);\nextern void HUD_LivesCount1_Draw(f32,f32,s32);\n'
    title_prefix += '#define aTextMissionNo ((u8*)0x05000500)\n'
    title_prefix += ''.join('#define aLargeText_%d ((u8*)0x%08x)\n' % (i, 0x05009F60 + i*240) for i in range(8))
    output.write_text(prefix + arrays + spawn + cloud + team_status + finish + native + sparks + ai + radio_play + title_prefix + title +
                      '\n' + (root / 'tools/n64/reverse/venom_hooks.c').read_text())
    exports = ['VenomMission_' + name for name in ['IsArena', 'IsEscape', 'Intro', 'ArenaEvents',
               'Departure', 'UpdateActor', 'DrawEnemy', 'DrawEnemyLaser', 'DrawHUD', 'EscapeObjects',
               'InitEscape', 'UpdateEscape', 'RouteRadio', 'RadioName', 'RadioPortrait']]
    exports += ['VenomN64_' + name for name in ['PlayerSetup', 'SelectObjects', 'MessageId',
                'ActorAllRange_Update', 'ActorAllRange_ApplyDamage', 'Events', 'Intro', 'Departure', 'Backdrop', 'RadioPlayMessage']]
    hooks = []
    trampolines = ['.text', '.set noreorder', '.set noat']
    for name, address, words in [
        ('Events', 0x80196314, [0x27BDFFD8, 0xAFB10020]),
        ('Intro', 0x80196BF8, [0x27BDFFC0, 0xAFB00018]),
        ('Departure', 0x80196D88, [0x27BDFF60, 0xF7B40020]),
    ]:
        label = 'VenomN64_Stock' + name
        trampolines += ['.balign 4', '.globl ' + label, label + ':']
        trampolines += ['.word 0x%08x' % word for word in words]
        trampolines += ['j 0x%08x' % (address + 8), 'nop']
        hooks.append({'space': 0xE9F1D0, 'address': address, 'expected': words,
                      'target': 'VenomN64_' + name})
    overlay, _ = raw_segment(rom, 0xDF4260)
    for name, address in [('TempleEntrance', 0x801924A8), ('GolemechDying', 0x80198594),
                          ('CarrierInit', 0x8018BE7C), ('CarrierUpdate', 0x8018C19C)]:
        words = list(struct.unpack_from('>II', overlay, address - 0x80187520))
        assert all(word >> 26 not in (1, 2, 3, 4, 5, 6, 7) for word in words)
        label = 'VenomN64_Stock' + name
        trampolines += ['.balign 4', '.globl ' + label, label + ':']
        trampolines += ['.word 0x%08x' % word for word in words]
        trampolines += ['j 0x%08x' % (address + 8), 'nop']
        hooks.append(dict(space=0xDF4260, address=address, expected=words, target='VenomN64_' + name))
    # The stock level-list selector overwrites gLevelObjects, so override at
    # its join point. v1 is the only live caller-saved register there.
    trampolines += ['.balign 4', '.globl VenomN64_SelectObjectsHook',
        'VenomN64_SelectObjectsHook:', 'addiu $sp,$sp,-24', 'sw $ra,20($sp)',
        'sw $v1,16($sp)', 'jal VenomN64_SelectObjects', 'nop',
        'lw $v1,16($sp)', 'lw $ra,20($sp)', 'addiu $sp,$sp,24',
        '.word 0x3c0e8018', '.word 0x8dce812c', 'j 0x80062850', 'nop']
    exports.append('VenomN64_SelectObjectsHook')
    hooks.append({'space': 'engine', 'address': 0x80062848,
                  'expected': [0x3c0e8018, 0x8dce812c], 'target': 'VenomN64_SelectObjectsHook'})
    trampolines += ['.balign 4', '.globl VenomN64_StockBackdrop',
        'VenomN64_StockBackdrop:', '.word 0x27bdfec0', '.word 0xafbf0024',
        'j 0x8003e1f0', 'nop']
    hooks += [
        {'space': 'engine', 'address': 0x8003e1e8,
         'expected': [0x27bdfec0, 0xafbf0024], 'target': 'VenomN64_Backdrop'},
        {'space': 'engine', 'address': 0x800ba808,
         'expected': [0x27bdffd8, 0xafbf0014], 'target': 'VenomN64_RadioPlayMessage'},
    ]
    # Draw after original shake/fog setup, before selecting the ship display list.
    trampolines += ['.balign 4', '.globl VenomN64_DrawEnemyHook', 'VenomN64_DrawEnemyHook:',
        'addiu $sp,$sp,-24', 'sw $ra,20($sp)', 'sw $a0,16($sp)',
        'jal VenomMission_DrawEnemy', 'move $a0,$s1',
        'lw $a0,16($sp)', 'lw $ra,20($sp)', 'addiu $sp,$sp,24',
        'bnez $v0,1f', 'nop', '.word 0x862200e4', '.word 0x28410065',
        'j 0x80035618', 'nop', '1:', 'j 0x80035d18', 'nop']
    hooks.append({'space': 'engine', 'address': 0x80035610,
                  'expected': [0x862200e4, 0x28410065], 'target': 'VenomN64_DrawEnemyHook'})
    # The opening scene consumes START itself. Block only the stock restart
    # shortcut, after Play_Update has already delivered the button to the scene.
    trampolines += ['.balign 4', '.globl VenomN64_IntroSkipHook', 'VenomN64_IntroSkipHook:',
        'lui $t5,0x8018', 'lw $t5,-32204($t5)', 'li $t6,19',
        'bne $t5,$t6,2f', 'nop', 'lui $t5,0x8018', 'lw $t5,-32132($t5)',
        'bnez $t5,2f', 'nop', 'j 0x800b8b2c', 'nop', '2:',
        '.word 0x8e4d0000', '.word 0x24010002', 'j 0x800b8a28', 'nop']
    hooks.append({'space': 'engine', 'address': 0x800b8a20,
                  'expected': [0x8e4d0000, 0x24010002], 'target': 'VenomN64_IntroSkipHook'})
    exports += ['VenomN64_DrawEnemyHook', 'VenomN64_IntroSkipHook']
    trampolines += ['.balign 4', '.globl VenomN64_StockRadioName',
        'VenomN64_StockRadioName:', '.word 0x27bdffe0', '.word 0xafbf001c',
        'j 0x8008ad9c', 'nop']
    hooks.append({'space': 'engine', 'address': 0x8008ad94,
                  'expected': [0x27bdffe0, 0xafbf001c], 'target': 'VenomN64_RadioNameDraw'})
    exports.append('VenomN64_RadioNameDraw')
    hooks.append({'space': 'engine', 'address': 0x80086664,
                  'expected': [0x27bdff80, 0xafbf004c], 'target': 'VenomN64_TitleCardDraw'})
    exports.append('VenomN64_TitleCardDraw')
    trampoline_file = build / 'venom_trampolines.S'
    trampoline_file.write_text('\n'.join(trampolines) + '\n')
    return {'sources': [output, asm, trampoline_file], 'include_dirs': [root / 'tools/n64/reverse'],
            'exports': exports, 'symbols': {'HUD_TeamDownWrench_Draw': 0x80084B94, 'HUD_GetLevelIndex': 0x800863C8, 'HUD_VenomTitleCard_Draw': 0x80086444, 'HUD_TeammateStatus_Draw': 0x80087788, 'HUD_LivesCount1_Draw': 0x80084930, 'gTeamHelpActor': 0x800CA234, 'func_effect_8007D10C': 0x8007D10C}, 'hooks': hooks,
            'course': course, 'asset_bytes': sum(map(len, assets.values())), 'messages': len(messages)}


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument('--build-dir', required=True, type=Path)
    parser.add_argument('--base-rom', required=True, type=Path)
    args = parser.parse_args()
    print(prepare(args.root, args.build_dir, args.base_rom))
