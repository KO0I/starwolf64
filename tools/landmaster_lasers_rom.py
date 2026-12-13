"""Install the shared tank cannon and course pickups in the US Rev 1 retail tank draw case."""
from hashlib import sha256
from pathlib import Path
import struct

ROOT = Path(__file__).resolve().parents[1]
PAYLOAD = ROOT / 'tools/n64/landmaster_lasers.bin'
CASE = 0x8003A28C
END = 0x8003A698
BODY = CASE + 20
RAM_TO_ROM = 0x80000000 - 0xC00
STOCK_CASE = '7f71643ca1fdd41a42694bea9f9781bf5460db157b3b1ee1946be61b6147d66b'


def patch_landmaster_lasers(rom, report=None):
    """Patch resident retail code used by the standalone and co-op Main Game builds."""
    from comptool import calculate_crcs

    payload = PAYLOAD.read_bytes()
    draw, load, pickup = struct.unpack_from('>III', payload)
    body = payload[12:]
    if len(body) > END - BODY or any(not BODY <= addr < BODY + len(body) or addr % 4
                                      for addr in (draw, load, pickup)):
        raise ValueError('Invalid tank cannon payload')
    # The draw switch keeps shot in s1. Its standard epilogue expects the saved ra in a delay slot.
    code = struct.pack('>5I', 0x0C000000 | ((draw & 0xFFFFFFF) >> 2), 0x02202025,
                       0x0800EBDD, 0x8FBF002C, 0) + body
    code = code.ljust(END - CASE, b'\0')
    target = bytearray(rom)
    start = CASE - RAM_TO_ROM
    if target[start:start + len(code)] != code:
        if sha256(target[start:start + len(code)]).hexdigest() != STOCK_CASE:
            raise ValueError('Unexpected retail tank shot renderer')
        target[start:start + len(code)] = code

    # Point the course loader and laser ObjectInfo action at the shared implementations.
    # Enable retail per-player 10/12/15 damage for tanks as well as spacecraft.
    for offset, old, new in ((0x63010, 0x0C018619, 0x0C000000 | ((load & 0xFFFFFFF) >> 2)),
                             (0xCFA74, 0x80067F6C, pickup),
                             (0x3895C, 0x28410004, 0x2C410004), (0x3898C, 0x10F8000E, 0)):
        word, = struct.unpack_from('>I', target, offset)
        if word not in (old, new):
            raise ValueError(f'Unexpected tank cannon hook at {offset:#x}')
        struct.pack_into('>I', target, offset, new)
    struct.pack_into('>II', target, 0x10, *calculate_crcs(target))
    return target


def build_payload():
    import subprocess
    import tempfile
    from build_original_coop_rom import FLAGS, original_headers, original_symbols

    with tempfile.TemporaryDirectory(prefix='landmaster-lasers-') as temp:
        build = Path(temp)
        headers = original_headers(build)
        def run(tool, *args):
            return subprocess.check_output(['/opt/libdragon/bin/mips64-elf-' + tool, *args], cwd=build, text=True)
        run('gcc', *FLAGS, '-std=gnu17', '-Os', '-ffreestanding', '-fno-builtin', '-DNDEBUG', '-D_LANGUAGE_C',
            '-DF3DEX_GBI', '-DLANDMASTER_US_REV1', '-I' + str(headers), '-c',
            ROOT / 'src/engine/landmaster_lasers.c', '-o', 'lasers.o')
        symbols = original_symbols()
        symbols['D_landmaster_3006940'] = 0x03006940
        imports = [line.split()[-1] for line in run('nm', '-u', 'lasers.o').splitlines()]
        linker = [f'{name} = {symbols[name]:#x};' for name in imports]
        linker += ['SECTIONS {', f'. = {BODY:#x};', '.text : { *(.text*) }', '.rodata : { *(.rodata*) }',
                   '.data : { *(.data*) }', '/DISCARD/ : { *(.MIPS.abiflags) *(.reginfo) *(.pdr) }', '}']
        (build / 'laser.ld').write_text('\n'.join(linker))
        run('ld', '-m', 'elf32bsmip', '-T', 'laser.ld', 'lasers.o', '-o', 'lasers.elf')
        run('objcopy', '-O', 'binary', 'lasers.elf', 'lasers.bin')
        entries = {name: int(addr, 16) for line in run('nm', '--defined-only', 'lasers.elf').splitlines()
                   for addr, _, name in (line.split(),)}
        return struct.pack('>3I', *(entries['Landmaster_' + name] for name in
                                   ('DrawLaser', 'LoadCourseItem', 'UpdateLaserPickup'))) + (build / 'lasers.bin').read_bytes()


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write-payload', action='store_true', help='Regenerate the checked-in US Rev 1 cannon code')
    args = parser.parse_args()
    payload = build_payload()
    if args.write_payload:
        PAYLOAD.write_bytes(payload)
    elif PAYLOAD.read_bytes() != payload:
        raise SystemExit('Landmaster ROM cannon code differs from the shared C source')
    print(f'Verified {len(payload)} bytes of Landmaster cannon code')
