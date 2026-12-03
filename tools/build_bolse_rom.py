#!/usr/bin/env python3
"""Build the experimental custom Bolse cartridge module for an 8 MiB N64."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
from build_wolfen import manifest, mio0, TABLE
from comptool import calculate_crcs

ROOT=Path(__file__).resolve().parents[1]
HEADERS="0a8c61789e5a04811a6efcd5c6af91637c5d8e57"
SYMBOLS="9df4bbab71f3a4fac9437259f7906a7223d9aec9"
AUDITED_INPUT="023a3a5487f1631f905aec9b98233d447699f2219766a98fa750425432502db9"
RAM=0x80400000
ASSET_RAM=0x80600000
FLAGS=["-march=vr4300","-mtune=vr4300","-mabi=32","-mfp32","-mno-abicalls","-fno-pic","-G0"]
ASSETS=("ast_corneria","ast_andross","ast_venom_2","ast_enmy_planet","ast_star_wolf","ast_arwing","ast_common","ast_radio")
ABI={
    "ActorAllRange_Update":0x800319AC,"ActorAllRange_SpawnTeam":0x8002F180,
    "Actor_SpawnPlayerLaser":0x8006EEFC,"Effect_EnemyLaser":0x8007F11C,
    "Effect_Effect341_Spawn":0x8007D1E0,"Effect_Effect384_Spawn":0x8007B344,
    "Boss_SpawnDebris":0x800430DC,"ActorMissileSeek_ModeCheck":0x8008AC54,
    "HUD_Bolse_Area6_SaveData":0x80088564,"gSavedGoldRingCount":0x80161A94,
    "gPrevPlanetTeamShields":0x80177C38,"gBolseDynamicGround":0x800C9C34,
    "gAllRangeCheckpoint":0x8015F924,"gAllRangeSpawnEvent":0x800C9B4C,
    "gAllRangeEventTimer":0x8015F928,"gStarWolfMsgTimer":0x8015F908,
}

def git(*args):
    return subprocess.check_output(["git",*args],cwd=ROOT)

def original_headers(build):
    dest=build/"original"
    if not (dest/"include/PR/gbi.h").is_file():
        for name in git("ls-tree","-r","--name-only",HEADERS,"include").decode().splitlines():
            path=dest/name
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(git("show",HEADERS+":"+name))
    player=dest/"include/sf64player.h"
    player.write_text(player.read_text().replace("state_1C8", "state").replace("PLAYERSTATE_1C8_", "PLAYERSTATE_"))
    return dest/"include"

def raw_segment(rom,virtual):
    for i in range(64):
        v,start,end,compressed=struct.unpack_from(">4I",rom,TABLE+i*16)
        if v==virtual:
            raw=rom[start:end]
            return bytearray(mio0(raw) if compressed else raw),i
    raise ValueError(f"Missing DMA segment {virtual:#x}")

def patch_word(data,offset,expected,replacement):
    actual=struct.unpack_from(">I",data,offset)[0]
    if actual!=expected:
        raise ValueError(f"Unexpected hook word at {offset:#x}: {actual:08x} != {expected:08x}")
    struct.pack_into(">I",data,offset,replacement)

def jump(address,link=False):
    return (0x0C000000 if link else 0x08000000)|((address&0x0fffffff)>>2)

def asset_headers_and_data(rom,inc,build):
    declarations=[]
    symbols=[]
    packed=bytearray()
    report=[]
    for stem in ASSETS:
        virtual,entries=manifest(stem)
        raw,index=raw_segment(rom,virtual)
        if stem=="ast_star_wolf":
            # Pinkerton uses Pigma, independent of the cartridge's Peppy rival swap.
            raw,_=raw_segment((ROOT/"Star Fox 64 (U) (V1.1) [!].z64").read_bytes(),virtual)
        header=["#pragma once"]
        base=(ASSET_RAM+len(packed)+15)&~15
        packed.extend(bytes(base-ASSET_RAM-len(packed)))
        segment=int(re.search(r"- \[0x([0-9a-fA-F]+),",(ROOT/f"assets/yaml/us/rev1/{stem}.yaml").read_text())[1],16)
        # CPU and RSP both accept absolute addresses through segment zero.
        # Skip vertex/texture payloads and Gfx command words. Relocate pointers
        # only in display-list arguments and typed skeleton/animation data.
        relocated=set()
        def ptr(at,gpu=False):
            value=struct.unpack_from(">I",raw,at)[0]
            if value>>24==segment and value&0xffffff<len(raw):
                struct.pack_into(">I",raw,at,(base+(value&0xffffff))&(0x1fffffff if gpu else 0xffffffff))
                relocated.add(at)
        display_lists=set()
        def display_list(offset):
            if offset in display_lists:return
            display_lists.add(offset)
            for at in range(offset,len(raw)-7,8):
                w0,w1=struct.unpack_from(">II",raw,at)
                opcode=w0>>24
                if opcode in (0x04,0x06,0xFD,0x01):ptr(at+4,True)
                if opcode==0x06 and w1>>24==segment and w1&0xffffff<len(raw):
                    display_list(w1&0xffffff)
                if opcode==0xB8 or opcode==0x06 and (w0>>16)&0xff:return
            raise ValueError(f"Unterminated {stem} display list at {offset:#x}")
        for name,f in entries.items():
            if "offset" not in f: continue
            offset=int(f["offset"],16)&0xffffff
            kind=f["type"]
            if kind=="GFX":
                display_list(offset)
            elif kind=="SF64:ANIM":
                ptr(offset+4);ptr(offset+8)
            elif kind=="SF64:SKELETON":
                at=offset
                visited=set()
                def limb(address):
                    off=address&0xffffff
                    if off in visited:return
                    visited.add(off)
                    for j in (0,24,28):
                        value=struct.unpack_from(">I",raw,off+j)[0]
                        if j==0 and value and value>>24==segment:
                            display_list(value&0xffffff)
                        ptr(off+j,j==0)
                        if j and value:limb(value)
                while at+4<=len(raw):
                    value=struct.unpack_from(">I",raw,at)[0]
                    if not value:break
                    if value>>24!=segment:break
                    limb(value);ptr(at);at+=4
            if kind=="GFX":decl=f"extern Gfx {name}[];"
            elif kind=="SF64:ANIM":decl=f"extern Animation {name};"
            elif kind=="SF64:SKELETON":decl=f"extern Limb* {name}[];"
            elif kind=="SF64:ENVIRONMENT":decl=f"extern Environment {name};"
            elif kind=="SF64:OBJECT_INIT":decl=f"extern ObjectInit {name}[];"
            elif kind in ("BLOB","ARRAY"):decl=f"extern {f.get('ctype','u8')} {name}[];"
            else:decl=f"extern {f.get('ctype','u8')} {name}[];"
            header.append(decl)
            symbols.append(f"{name} = {base+offset:#x};")
        (inc/"assets").mkdir(exist_ok=True)
        (inc/"assets"/(stem+".h")).write_text("\n".join(header)+"\n")
        packed.extend(raw)
        report.append(dict(name=stem,ram=base,size=len(raw),relocations=len(relocated)))
    allies,_=raw_segment((ROOT/"Star Fox 64 (U) (V1.1) [!].z64").read_bytes(),manifest("ast_allies")[0])
    for name,offset in (("sRuckerPepperClosed",0x7A70),("sRuckerPepperTalking",0x8990)):
        symbols.append(f"{name} = {ASSET_RAM+len(packed):#x};")
        packed.extend(allies[offset:offset+0xF20])
    if ASSET_RAM+len(packed)>0x80800000:raise ValueError("Extra assets exceed Expansion Pak")
    (build/"assets.bin").write_bytes(packed)
    return symbols,report

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-rom",type=Path,default=ROOT/"build/rom/starwolf64-6dof.z64")
    parser.add_argument("--output",type=Path,default=ROOT/"build/bolse/starwolf64-bolse-experimental.z64")
    parser.add_argument("--build-dir",type=Path,default=ROOT/"build/bolse")
    parser.add_argument("--toolchain",type=Path,default=Path("/opt/libdragon/bin"))
    parser.add_argument("--compile-only",action="store_true")
    parser.add_argument("--geometry-only",action="store_true")
    parser.add_argument("--reverse-campaign",action="store_true")
    args=parser.parse_args()
    build=args.build_dir.resolve();build.mkdir(parents=True,exist_ok=True)
    build_lock=(build/"build.lock").open("a")
    fcntl.flock(build_lock,fcntl.LOCK_EX)
    (build/"tmp").mkdir(exist_ok=True)
    env=dict(os.environ,TMPDIR=str(build/"tmp"))
    def run(tool,*a):
        command=[str(args.toolchain/("mips64-elf-"+tool)),*map(str,a)]
        result=subprocess.run(command,cwd=ROOT,env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        if result.returncode:
            print(result.stdout,file=sys.stderr)
            raise subprocess.CalledProcessError(result.returncode,command)
        return result.stdout
    rom=bytearray(args.input_rom.read_bytes())
    if hashlib.sha256(rom).hexdigest()!=AUDITED_INPUT:
        raise ValueError("Expected the audited US 1.1 6DOF cartridge. Run make rom-6dof.")
    if args.output.resolve() in {args.input_rom.resolve(),(ROOT/"Star Fox 64 (U) (V1.1) [!].z64").resolve()}:
        raise ValueError("Output must differ from the input ROMs")
    for name,virtual in (("ovl_i4",0xE51970),("ovl_menu",0xEBFBE0)):
        (build/(name+".bin")).write_bytes(raw_segment(rom,virtual)[0])
    inc=original_headers(build)
    asset_symbols,assets=asset_headers_and_data(rom,inc,build)
    symbol_text=""
    for name in git("ls-tree","-r","--name-only",SYMBOLS,"linker_scripts/us/rev1").decode().splitlines():
        if "symbol_addrs" in name:symbol_text+=git("show",SYMBOLS+":"+name).decode()+"\n"
    symbols=dict(re.findall(r"^([\w]+)\s*=\s*(0x[\da-fA-F]+)\s*;",symbol_text,re.M))
    symbols.update({name:hex(address) for name,address in ABI.items()})
    (build/"symbols.ld").write_text("\n".join(f"PROVIDE({name} = {address});" for name,address in symbols.items())+"\n"+"\n".join(asset_symbols)+"\n")
    source=ROOT/"tools/n64/bolse"
    cflags=[*FLAGS,"-std=gnu17","-Os","-ffreestanding","-fno-builtin","-fno-stack-protector","-ffunction-sections","-fdata-sections","-fno-math-errno","-DNDEBUG","-D_LANGUAGE_C","-DF3DEX_GBI","-I"+str(inc),"-I"+str(source),"-include",str(source/"compat.h")]
    objects=[]
    if args.geometry_only:cflags.append("-DBOLSE_GEOMETRY_ONLY")
    if args.reverse_campaign:cflags.append("-DREVERSE_CAMPAIGN")
    for name in ("mission","granga"):
        unit=source/(name+".c")
        if name=="granga":
            text=unit.read_text()
            # Stock Corneria dialogue is never requested by the Bolse bosses.
            text=re.sub(r"(?:Radio_PlayMessage|AllRange_PlayMessage)\(gMsg_ID_\d+,\s*\w+\);", "(void)0;",text)
            unit=build/"granga.c"
            unit.write_text(text)
        run("gcc",*cflags,"-c",unit,"-o",build/(name+".o"))
        objects.append(build/(name+".o"))
    run("gcc",*FLAGS,"-c",source/"hooks.S","-o",build/"hooks.o")
    objects.append(build/"hooks.o")
    linker=f"""OUTPUT_ARCH(mips)
ENTRY(BolseN64_Load)
INCLUDE {build/'symbols.ld'}
SECTIONS {{
 . = {RAM:#x};
 .bolse_state : {{ KEEP(*(.bolse_state)) }}
 .text : {{ *(.text*) }}
 .rodata : {{ *(.rodata*) }}
 .data : {{ *(.data*) *(.sdata*) }}
 .bss (NOLOAD) : {{ Bolse_BssStart = .; *(.bss*) *(.sbss*) *(COMMON) Bolse_BssEnd = .; }}
 Bolse_End = .;
 ASSERT(Bolse_End <= {ASSET_RAM:#x}, "Bolse module exceeds code/geometry region")
 /DISCARD/ : {{ *(.MIPS.abiflags) *(.reginfo) *(.comment) *(.pdr) *(.eh_frame*) *(.gnu.attributes) }}
}}
PROVIDE(sinf = 0x80023090);
PROVIDE(cosf = 0x80023250);
PROVIDE(floorf = 0x8001FE60);
PROVIDE(ceilf = 0x8001FE98);
"""
    (build/"bolse.ld").write_text(linker)
    exports=("BolseN64_Constrain","BolseN64_Draw","BolseN64_Hud","Bolse_StationStart","Bolse_StationComplete","Bolse_StationBombImpact")
    if args.reverse_campaign:exports+=("BolseN64_DrawLaser",)
    run("ld","-m","elf32bsmip","--gc-sections",*["--undefined="+name for name in exports],"-T",build/"bolse.ld","-Map",build/"bolse.map","-o",build/"bolse.elf",*objects)
    run("objcopy","-O","binary",build/"bolse.elf",build/"bolse.bin")
    module_bytes=bytearray((build/"bolse.bin").read_bytes())
    static_lists={"sBlueLaserMesh","sBolseRobotEyeSocket","sBolseRobotEyeIris","sBolseRobotEyeRim"}
    for line in run("nm","-S",build/"bolse.elf").splitlines():
        col=line.split()
        if len(col)==4 and col[3] in static_lists:
            start,size=int(col[0],16)-RAM,int(col[1],16)
            for at in range(start,start+size,8):
                w0,w1=struct.unpack_from(">II",module_bytes,at)
                if w0>>24 in (0x04,0x06,0xFD,0x01):struct.pack_into(">I",module_bytes,at+4,w1&0x1fffffff)
    (build/"bolse.bin").write_bytes(module_bytes)
    names={}
    for line in run("nm","-n",build/"bolse.elf").splitlines():
        cols=line.split()
        if len(cols)==3:names[cols[2]]=int(cols[0],16)
    (build/"compile.json").write_text(json.dumps(dict(symbols=names,assets=assets),indent=2)+"\n")
    print(f"Compiled Bolse module: {len((build/'bolse.bin').read_bytes())} bytes code/data, {names['Bolse_End']-RAM} bytes resident, {sum(a['size'] for a in assets)} bytes assets")
    if args.compile_only:return
    # Rebuild the existing 4 KiB flight module, adding the Bolse HUD only
    # after the normal HUD has established its orthographic render state.
    flight_text=(ROOT/"tools/n64/flight.c").read_text()
    flight_text=flight_text.replace('#include "../../src/port/Flight6DOF.h"', '#include "'+str(ROOT/"src/port/Flight6DOF.h")+'"')
    initial_state="{0x36444F46, 0, 0, 0}"
    if flight_text.count(initial_state)!=1:
        raise ValueError("Expected the audited disabled 6DOF initializer before enabling it")
    flight_text=flight_text.replace(initial_state,"{0x36444F46, 1, 0, 0}")
    flight_text=flight_text.replace("void Flight_DrawAttitude(void) {",f"void Flight_DrawAttitude(void) {{\n    if (*(int32_t*)0x80178234 == 17) ((void(*)(void)){names['BolseN64_Hud']:#x})();")
    if args.reverse_campaign:
        flight_text=flight_text.replace('PI(p,P_NUM)==0 && PI(p,P_FORM)==0',
            '(PI(p,P_NUM)==0 || (*(volatile uint32_t*)0x80720000==0x52565253 && *(volatile uint32_t*)0x80720010>=2)) && PI(p,P_FORM)==0')
        flight_text=flight_text.replace('if(kind<2)toggle();','if(kind<2 && PI(p,P_NUM)==0)toggle();')
    (build/"flight.c").write_text(flight_text)
    flight_flags=[*FLAGS,"-std=gnu17","-Os","-ffreestanding","-fno-builtin","-fno-math-errno","-fno-stack-protector","-fno-asynchronous-unwind-tables","-I"+str(ROOT/"tools/n64")]
    run("gcc",*flight_flags,"-c",build/"flight.c","-o",build/"flight.o")
    run("gcc",*FLAGS,"-c",ROOT/"tools/n64/flight_hooks.S","-o",build/"flight_hooks.o")
    run("ld","-m","elf32bsmip","-T",ROOT/"tools/n64/flight.ld","-o",build/"flight.elf",build/"flight_hooks.o",build/"flight.o")
    run("objcopy","-O","binary",build/"flight.elf",build/"flight.bin")
    flight_names={}
    for line in run("nm","-n",build/"flight.elf").splitlines():
        col=line.split()
        if len(col)==3:flight_names[col[2]]=int(col[0],16)
    def append(payload):
        rom.extend(bytes(-len(rom)%16))
        offset=len(rom);rom.extend(payload);rom.extend(bytes(-len(rom)%16))
        return offset
    flight_image=(build/"flight.bin").read_bytes()
    if len(flight_image)>4096:raise ValueError("Expanded flight module exceeds its original 4 KiB allocation")
    flight_image+=bytes(-len(flight_image)%16)
    flight_rom=append(flight_image)
    run("gcc",*FLAGS,f"-DFLIGHT_ROM_ADDRESS={0xB0000000+flight_rom:#x}",f"-DFLIGHT_MODULE_BYTES={len(flight_image)}",f"-DFLIGHT_ENTRY={flight_names['Flight_Entry']:#x}","-c",ROOT/"tools/n64/flight_loader.S","-o",build/"flight_loader.o")
    run("ld","-m","elf32bsmip","-Ttext","0x8017a040","-e","Flight_Loader","-o",build/"flight_loader.elf",build/"flight_loader.o")
    run("objcopy","-j",".text","-O","binary",build/"flight_loader.elf",build/"flight_loader.bin")
    radio,index=raw_segment(rom,0xDE5D50)
    flight_loader=(build/"flight_loader.bin").read_bytes()
    if len(flight_loader)>156:raise ValueError("Flight loader exceeds retired voice-filter allocation")
    radio[0x1030:0x1030+len(flight_loader)]=flight_loader
    def replace_dma(index,virtual,payload):
        start=append(payload)
        struct.pack_into(">4I",rom,TABLE+index*16,virtual,start,start+len(payload),0)
    replace_dma(index,0xDE5D50,radio)
    module=(build/"bolse.bin").read_bytes()
    image=module+bytes(ASSET_RAM-RAM-len(module))+(build/"assets.bin").read_bytes()
    image+=bytes(-len(image)%16)
    module_rom=append(image)
    run("gcc",*FLAGS,f"-DBOLSE_ROM_ADDRESS={0xB0000000+module_rom:#x}",f"-DBOLSE_IMAGE_END={RAM+len(image):#x}",f"-DBOLSE_LOAD_ENTRY={names['BolseN64_Load']:#x}","-c",source/"loader.S","-o",build/"loader.o")
    run("ld","-m","elf32bsmip","-Ttext","0x80191ed8","-e","Bolse_Loader","-o",build/"loader.elf",build/"loader.o")
    run("objcopy","-j",".text","-O","binary",build/"loader.elf",build/"loader.bin")
    overlay,index=raw_segment(rom,0xE51970)
    loader=(build/"loader.bin").read_bytes()
    if len(loader)>256:raise ValueError("Bolse loader exceeds retired object-spawn code")
    patch_word(overlay,0x80191ED8-0x80187520,0x27BDFFB8,struct.unpack_from(">I",loader)[0])
    overlay[0x80191ED8-0x80187520:0x80191ED8-0x80187520+len(loader)]=loader
    for ram,original,target in ((0x8018EF6C,0x27BDFF98,"Bolse_StationStart"),(0x8018F94C,0x27BDFF70,"Bolse_StationComplete"),(0x80192264,0x27BDFF18,"BolseN64_Draw")):
        at=ram-0x80187520
        patch_word(overlay,at,original,jump(names[target]))
        struct.pack_into(">I",overlay,at+4,0)
    replace_dma(index,0xE51970,overlay)
    # The original Bolse bounds branch is a leaf tail-call. Other levels
    # retain their original path, including before this module is loaded.
    patch_word(rom,0xAF014,0x1000000E,jump(names["BolseN64_Constrain"]))
    patch_word(rom,0xAF018,0xC422869C,0)
    # The stock intro defers object loading until cutscene frame 127.
    # The habitat starts in active flight, so load during Play_Init instead.
    patch_word(rom,0xACDDC,0x17200026,0)
    patch_word(rom,0xACDEC,0x0C00BC60,0)
    for at,old,new in ((0x4190C,0x24010013,0x34410002),(0x41910,0x3C038018,0x24030013),(0x41914,0x1041000C,0x1023000C),(0x41918,0x24638280,0x3C038018),(0x4191C,0x8C6E0000,0x8C6E8280)):
        patch_word(rom,at,old,new)
    # These are installed in RAM only once the Expansion Pak module is ready.
    for at,expected in ((0x3E55C,0x0C00F553),(0x3912C,0x3C188017),(0x39130,0x8F187880),(0x39E10,0x27BDFF80),(0x39E14,0xAFBF0024),(0xB38B8,0x0C05E824),(0xB329C,0x0C05E824)):
        if struct.unpack_from(">I",rom,at)[0]!=expected:raise ValueError(f"Unexpected runtime hook at {at:#x}")
    menu,index=raw_segment(rom,0xEBFBE0)
    for at,old,new in ((0x18204,0x24070009,0x24070002),(0x1829C,0xAC20D944,0xAC27D944),(0x18300,0xAD640000,0),(0x18308,0xADA40000,0)):
        patch_word(menu,at,old,new)
    replace_dma(index,0xEBFBE0,menu)
    patch_word(rom,0xA3998,0x8DEF7C94,0x240F0004)
    if len(rom)>32*1024*1024:raise ValueError("Bolse cartridge exceeds 32 MiB")
    rom.extend(bytes(32*1024*1024-len(rom)))
    from intro_cards_rom import patch as patch_intro_cards
    patch_intro_cards(rom, reserved_end=module_rom+len(image))
    struct.pack_into(">II",rom,0x10,*calculate_crcs(rom))
    args.output.parent.mkdir(parents=True,exist_ok=True)
    staging=args.output.with_suffix(".z64.tmp")
    staging.write_bytes(rom)
    staging.replace(args.output)
    report=dict(format="starwolf64-bolse-n64-v1",flight_mode="6dof",flight_starts_enabled=True,requires_expansion_pak=True,ram_bytes=0x800000,rom_sha256=hashlib.sha256(rom).hexdigest(),input_sha256=hashlib.sha256(args.input_rom.read_bytes()).hexdigest(),module_ram=RAM,module_rom=module_rom,module_image_bytes=len(image),code_data_bytes=len(module),resident_bytes=names['Bolse_End']-RAM,flight_module_bytes=len(flight_image),symbols=names,assets=assets)
    args.output.with_suffix(".json").write_text(json.dumps(report,indent=2)+"\n")
    print("ROM:",args.output)

if __name__=="__main__":main()
