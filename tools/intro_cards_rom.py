#!/usr/bin/env python3
"""Append shared opening cards to the US 1.1 logo scene; preserve stock boot/save handling."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
from comptool import calculate_crcs
from n64_scenes import resize_asset, scene_memory

ROOT = Path(__file__).resolve().parents[1]
TABLE = 0xDE480
LOGO = 0xD25100
HOOK = 0xA37F8
ORIGINAL = bytes.fromhex('240f0001accf00003c018017ac2074f83c018017')


def compile_payload(build=None):
    build = build or ROOT / 'build/intro-cards/rom'
    build.mkdir(parents=True, exist_ok=True)
    tc = Path('/opt/libdragon/bin')
    def run(tool, *args):
        return subprocess.check_output([str(tc / ('mips64-elf-' + tool)), *map(str, args)], text=True,
                                       stderr=subprocess.STDOUT)
    run('gcc', '-march=vr4300', '-mabi=32', '-mfp32', '-mno-abicalls', '-fno-pic', '-G0',
        '-Os', '-ffreestanding', '-fno-builtin', '-fno-stack-protector', '-I', ROOT/'include',
        '-c', ROOT/'tools/n64/intro_cards.c', '-o', build/'cards.o')
    run('ld', '-m', 'elf32bsmip', '-T', ROOT/'tools/n64/intro_cards.ld', '-o', build/'cards.elf', build/'cards.o')
    symbols = {p[2]: int(p[0],16) for line in run('nm', '-n', build/'cards.elf').splitlines()
               if len(p := line.split()) == 3}
    run('objcopy', '-O', 'binary', build/'cards.elf', build/'cards.bin')
    payload = (build/'cards.bin').read_bytes()
    size = symbols['IntroCards_End'] - 0xA0189A20
    payload = payload.ljust(size, b'\0')
    entry = symbols['IntroCards_Start']
    (ROOT / 'assets/intro/rom-payload.bin').write_bytes(payload)
    (ROOT / 'assets/intro/rom-payload.json').write_text(json.dumps(dict(
        entry=entry, frame_address=symbols['sIntroFrame'] & 0x1fffffff,
        sha256=hashlib.sha256(payload).hexdigest(),
        sources={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in SOURCES}), indent=2)+'\n')


SOURCES = ('tools/n64/intro_cards.c', 'tools/n64/intro_cards.ld', 'src/engine/intro_cards.inc',
           'include/intro_cards.h', 'include/intro_card_textures.h',
           'src/engine/intro_audio.inc', 'include/intro_audio_data.h')


def patch(rom, reserved_end=0):
    if rom[0x1ECB0:0x1ECB8] != bytes.fromhex('0c00942800022880'):
        raise ValueError('Unexpected US 1.1 audio submission call')
    payload = (ROOT / 'assets/intro/rom-payload.bin').read_bytes()
    metadata = json.loads((ROOT / 'assets/intro/rom-payload.json').read_text())
    if hashlib.sha256(payload).hexdigest() != metadata['sha256'] or any(
            hashlib.sha256((ROOT/name).read_bytes()).hexdigest() != metadata['sources'][name] for name in SOURCES):
        raise ValueError('Stale intro payload; run python3 tools/intro_cards_rom.py --compile')
    entry = metadata['entry']
    # Preserve s4/s0 setup and the branch to Game_Update's common tail.
    hook = struct.pack('>5I', 0x3C190000 | entry >> 16, 0x37390000 | entry & 65535,
                       0x0320F809, 0, 0x3C018017)
    index = next(i for i in range(64) if struct.unpack_from('>I', rom, TABLE+i*16)[0] == LOGO)
    virtual, start, end, compressed = struct.unpack_from('>4I', rom, TABLE+index*16)
    if rom[HOOK:HOOK+20] == hook:
        if rom[start+0x2500:end] != payload:
            raise ValueError('Existing intro cards differ; rebuild from an unpatched input')
        return rom
    if rom[HOOK:HOOK+20] != ORIGINAL or compressed or end-start != 0x2500:
        raise ValueError('Unsupported US 1.1 startup instructions or logo segment')
    data = rom[start:end] + payload
    # Append past every existing DMA asset and injected gameplay payload.
    occupied = max(reserved_end, len(rom.rstrip(b'\0')), *(struct.unpack_from('>I', rom, TABLE+i*16+8)[0] for i in range(64)))
    destination = (occupied+15)&~15
    if destination + len(data) > len(rom):
        raise ValueError('No trailing cartridge space for the intro cards')
    rom[destination:destination+len(data)] = data
    struct.pack_into('>4I', rom, TABLE+index*16, virtual, destination, destination+len(data), 0)
    resize_asset(rom, LOGO, LOGO+0x2500, LOGO+len(data))
    rom[HOOK:HOOK+20] = hook
    scene_memory(rom)
    struct.pack_into('>II', rom, 0x10, *calculate_crcs(rom))
    return rom


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compile', action='store_true', help='Recompile the checked-in payload with libdragon')
    parser.add_argument('--reserved-end', type=lambda value: int(value, 0), default=0,
                        help='End of injected modules, including their zero-filled data')
    parser.add_argument('--input', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if args.compile:
        compile_payload()
        return
    if not args.input or not args.output:
        parser.error('--input and --output are required when not compiling')
    if args.input.resolve() == args.output.resolve():
        parser.error('Keep the input ROM; choose a separate output')
    rom = patch(bytearray(args.input.read_bytes()), reserved_end=args.reserved_end)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(rom)
    print(f'Opening cards installed: {args.output} ({hashlib.sha256(rom).hexdigest()})')


if __name__ == '__main__':
    main()
