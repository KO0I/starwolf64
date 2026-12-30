#!/usr/bin/env python3
"""Generate the native reverse-map functions against the unchanged N64 map ABI."""
from pathlib import Path
import argparse,json,re,subprocess,struct,sys
ROOT=Path(__file__).resolve().parents[3]
SOURCE='src/overlays/ovl_menu/fox_map.c'
SELECTED=('Map_Setup_Play','Map_Setup_Menu','Map_801A281C','Map_801A2EB8',
          'Map_PathChange_Update','Map_PathChange_Input','Map_RetryCourse','Map_ChangePath',
          'Map_PathChange_DrawOptions','Map_LevelStart_AudioSpecSetup','Map_LevelPlayedStatus_Check',
          'Map_CurrentLevel_Setup','Map_BriefingRadio_Setup','Map_BriefingRadio_Update',
          'Map_PathLinePos','Map_Idle_Update','Map_TitleCards_Draw','Map_801A9A8C','Map_CheckPlanetMedal')
HELPERS=('Map_GetRouteCount','Map_PathIsWarp','Map_HasRouteChoice','Map_NextRouteId',
         'Map_DefaultRouteId','Map_PreviewRoutes','Map_PlanetPathRadius')
def git(ref):return subprocess.check_output(['git','show',ref+':'+SOURCE],cwd=ROOT,text=True)
def functions(text):
    result={}
    for m in re.finditer(r'^(?:static )?(?:void|s32|bool|PlanetId|f32)\s+(\w+)\([^;]*?\)\s*\{',text,re.M):
        start=m.start();end=m.end();depth=1
        while depth:
            if text[end]=='{':depth+=1
            if text[end]=='}':depth-=1
            end+=1
        result[m[1]]=text[start:end]
    return result

def generate(build,base_rom=None):
    build.mkdir(parents=True,exist_ok=True)
    native=(ROOT/SOURCE).read_text();parts=functions(native)
    old=git('53363d66^');new=git('53363d66')
    oldfunc=functions(old);newfunc=functions(new)
    assert len(oldfunc)==len(newfunc)==104
    addresses={b:int(a[-8:],16) for a,b in zip(oldfunc,newfunc) if re.fullmatch(r'Map_[0-9A-F]{8}',a)}
    addresses['Map_GetPlanetId']=0x801A6480
    # The documentation commit only renamed state; pairing its declarations
    # recovers original addresses without changing their storage or layout.
    decl=r'^((?:u8|u16|s32|f32|bool|PlanetId|MissionStatus|Vec3f|Matrix|Planet|PlanetPath|TitleCard|ObjPosition)\s*\*?\s*)(\w+)((?:\[[^\]]*\])*)\s*(?:=|;)'
    oldvars=list(re.finditer(decl,old[:old.index('void Map_8019E800(void);')],re.M))
    newvars=list(re.finditer(decl,new[:new.index('void Map_8019E800(void);')],re.M))
    assert len(oldvars)==len(newvars),(len(oldvars),len(newvars))
    for a,b in zip(oldvars,newvars):
        match=re.search(r'([0-9A-F]{8})$',a[2])
        if match:addresses[b[2]]=int(match[1],16)
    addresses.update(sPlanets=0x801AF4A0,sPaths=0x801AFD18,
                     sPrevMissionStatus=0x801CD93C,sPrevPlanetId=0x801CD950,sNextPlanetId=0x801CD958,Map_GetPathId=0x801A655C)
    lines=['#include "global.h"','#include "fox_map.h"','#include "sf64save.h"',
           '#define SETUPDL_83_OPTIONAL SETUPDL_83',
           '#define sqrtf __builtin_sqrtf',
           '#define CVarGetInteger(name,fallback) (fallback)',
           'extern void Reverse_ResetCampaign(void);',
           '#define Campaign_IsReverse() true',
           '#define Finale_IsActive() false',
           '#define Finale_HardRoute() false',
           '#define Multilock_Reset Reverse_ResetCampaign',
           '_Static_assert(sizeof(Planet)==0x38,"stock N64 planet ABI");',
           '_Static_assert(sizeof(PlanetPath)==0x1c,"stock N64 path ABI");']
    for m in re.finditer(decl,native[:native.index('s32 D_menu_801AF420')],re.M):
        lines.append('extern '+m[1]+m[2]+m[3]+';')
    lines += ['extern Planet sPlanets[15];','extern PlanetPath sPaths[24];',
              'extern u16* sBriefingMsg[15][2];','extern s32 D_menu_801AF420[2];',
              'extern TitleCard sPlanetTitleCards[14];']
    for name,body in parts.items():
        if name not in HELPERS:
            lines.append(body[:body.index('{')].strip()+';')
    # Stock map textures remain in the currently loaded map segment.
    sys.path.insert(0,str(ROOT/'tools'))
    from build_wolfen import manifest
    from build_bolse_rom import raw_segment
    if base_rom is None:
        base_rom=(ROOT/'Star Fox 64 (U) (V1.1) [!].z64').read_bytes()
    vrom,venom=manifest('ast_venom_1')
    raw,_=raw_segment(base_rom,vrom)
    offset=int(venom['aVe1TitleCardTex']['offset'],16)&0xffffff
    title=raw[offset:offset+128*28]
    assert len(title)==128*28
    lines.append('static u8 gReverseVenomTitle[] __attribute__((aligned(8))) = {'+','.join(map(str,title))+'};')
    cards=re.search(r'TitleCard sPlanetNameCards\[15\] = \{.*?\n\};',native,re.S)[0]
    cards=cards.replace('sPlanetNameCards','sReverseNameCards').replace('aVe1TitleCardTex','gReverseVenomTitle')
    text='\n'.join(parts[n] for n in (*HELPERS,*SELECTED))+cards
    for segment in ('ast_map','ast_text'):
        _,assets=manifest(segment)
        for name,data in assets.items():
            if re.search(r'\b'+re.escape(name)+r'\b',text):
                lines.append('#define '+name+' ((u8*)'+data['offset']+')')
    lines.append('static '+cards)
    lines.append('static const s32 sPlanetCardIndices[15] = { 1,13,12,11,6,2,4,10,8,0,9,5,3,14,7 };')
    for name in (*HELPERS,*SELECTED):
        body=parts[name]
        # The optional temple course keeps the cartridge's manual route
        # choice. The city locks in the route earned at its boss.
        if name == 'Map_HasRouteChoice':
            body = body.replace('(sPrevPlanetId != PLANET_VENOM)', '(VENOM_TEMPLE || sPrevPlanetId != PLANET_VENOM)')
        if name == 'Map_DefaultRouteId':
            body = body.replace('PlanetId destination = status == MISSION_ACCOMPLISHED',
                                'PlanetId destination = (VENOM_TEMPLE || status == MISSION_ACCOMPLISHED)')
        if name == 'Map_CheckPlanetMedal':
            for field in ('expertMedal', 'normalMedal'):
                old = 'gSaveFile.save.data.planet[SAVE_SLOT_VENOM_2].' + field + ' & 1'
                body = body.replace(old, '(' + old + ') | (gSaveFile.save.data.planet[SAVE_SLOT_VENOM_1].' + field + ' & 1)')
        if name=='Map_Setup_Menu':
            body=body.replace('    s32 i;','    s32 i;\n    sMapCamAtX = 150.55215f;\n    D_menu_801CDA10 = 170.150001f;\n    D_menu_801CDA14 = 4500.0f;',1)
        if name in ('Map_TitleCards_Draw','Map_801A9A8C'):
            body=body.replace('sPlanetNameCards','sReverseNameCards')
            at=body.index('{')+1
            body=body[:at]+'\n    sReverseNameCards[14].texture = (u8*)((u32)gReverseVenomTitle & 0x1fffffff);'+body[at:]
        lines.append(body)
    (build/'map.c').write_text('\n\n'.join(lines)+'\n')
    (build/'map-symbols.ld').write_text('\n'.join('PROVIDE('+name+' = '+hex(addr)+');' for name,addr in sorted(addresses.items()))+'\n')
    manifest_data={'hooks':[{ 'name':name,'address':addresses[name]} for name in SELECTED],
                   'route_table':0x801AFD18,'route_count':24,'route_record_bytes':28,
                   'planet_record_bytes':56,'bootstrap':'Map_Setup_Menu',
                   'symbols':addresses,'native_source':SOURCE}
    (build/'map-hooks.json').write_text(json.dumps(manifest_data,indent=2)+'\n')
    return manifest_data
def prepare(root,build,base_rom):
    global ROOT
    ROOT=Path(root)
    build=Path(build)
    info=generate(build,base_rom)
    sys.path.insert(0,str(ROOT/'tools'))
    from build_bolse_rom import raw_segment
    menu,_=raw_segment(base_rom,0xEBFBE0)
    def words(address,count):
        return list(struct.unpack_from('>'+str(count)+'I',menu,address-0x80187520))
    hooks=[dict(space=0xEBFBE0,address=h['address'],expected=words(h['address'],2),target=h['name'])
           for h in info['hooks']]
    # The map source checker has already established that this graph is the
    # exact reversal. Derive the cartridge rows from that same source table.
    from check_reverse_routes import verify
    routes=verify()['connections']
    planets={'METEO':0,'AREA_6':1,'BOLSE':2,'SECTOR_Z':3,'SECTOR_X':4,'SECTOR_Y':5,
             'KATINA':6,'MACBETH':7,'ZONESS':8,'CORNERIA':9,'TITANIA':10,'AQUAS':11,
             'FORTUNA':12,'VENOM':13,'SOLAR':14}
    colors={'PL_PATH_BLU':0,'PL_PATH_YLW':1,'PL_PATH_RED':2,'PL_WARP_YLW':3,'PL_WARP_RED':4}
    replacement=[]
    for r in routes:
        replacement.extend([colors[r['kind']],planets[r['start'].removeprefix('PLANET_')],
                            planets[r['end'].removeprefix('PLANET_')],r['length'],0,0,0])
    patches=[dict(space=0xEBFBE0,address=info['route_table'],expected=words(info['route_table'],168),
                  replacement=replacement)]
    return dict(sources=[build/'map.c'],include_dirs=[],exports=list(SELECTED),
                symbols=info['symbols'],hooks=hooks,patches=patches)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--build-dir',type=Path,required=True)
    generate(p.parse_args().build_dir)
