"""Install the shared reverse Crusher fight in the US 1.1 Meteo overlay."""
from pathlib import Path
import struct

from build_bolse_rom import raw_segment
from build_wolfen import manifest


def prepare(root: Path, build: Path, base_rom: bytes):
    build.mkdir(parents=True, exist_ok=True)
    # Keep the original segment-relative texture and vertex pointers. Segment
    # six is rebound for the turret display list only, then restored to Meteo.
    virtual, entries = manifest('ast_sector_y')
    sector_y, _ = raw_segment(base_rom, virtual)
    first = int(entries['aSyLaserTurretDL']['offset'], 16) & 0xffffff
    assert first == 0x205d0 and sector_y[0x206f8] == 0xb8
    data = build / 'turret.bin'
    data.write_bytes(sector_y[0x5be0:0x209f0])
    asm = ['.section .rodata.turret,"a",@progbits', '.balign 16',
           '.globl gTurretData', 'gTurretData:', f'.incbin "{data.resolve()}"',
           '.text', '.set noreorder', '.set noat']
    overlay, _ = raw_segment(base_rom, 0xe08400)
    hooks = []
    for name, address, word0, word1 in (
        ('Init', 0x80188a40, 0x27bdffd0, 0xafb00020),
        ('Update', 0x8018978c, 0x27bdff80, 0xafb00030),
        ('Draw', 0x8018bacc, 0x27bdff20, 0xafb10054),
    ):
        if struct.unpack_from('>II', overlay, address - 0x80187520) != (word0, word1):
            raise ValueError('Unexpected US 1.1 Crusher entry ' + name)
        label = 'Crusher_Original' + name
        asm += [f'.globl {label}', label + ':', f'.word {word0:#x}, {word1:#x}',
                f'j {address + 8:#x}', 'nop']
        hooks.append(dict(space=0xe08400, address=address, expected=[word0, word1],
                          target='Crusher_' + name))
    hooks_file = build / 'meteo_hooks.S'
    hooks_file.write_text('\n'.join(asm) + '\n')
    return dict(sources=[root / 'tools/n64/reverse/meteo.c', hooks_file],
                hooks=hooks, exports=[hook['target'] for hook in hooks])
