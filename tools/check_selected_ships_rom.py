"""Verify a personalized US 1.1 ROM's actual fighter draws in the Ares GDB server.

Set STARWOLF_CHECK_ROM to the tested cartridge. The probe uses disposable game
state and reads the four selected model banks directly from the cartridge.
"""
import os
from pathlib import Path
import struct

import gdb

rom = Path(os.environ['STARWOLF_CHECK_ROM']).read_bytes()
cpu = gdb.selected_inferior()
display, matrices, transform = 0x803E0000, 0x803E1000, 0x803E2000
stack, actor, player, stop = 0x803DF000, 0x803D2000, 0x803D3000, 0x803DE020


def write(address, fmt, *values):
    cpu.write_memory(address, struct.pack('>' + fmt, *values))


def word(address):
    return struct.unpack('>I', bytes(cpu.read_memory(address, 4)))[0]


def execute(start, end, **registers):
    for name, value in ({'sp': stack, 'ra': stop} | registers).items():
        if value >= 0x80000000:
            value |= 0xFFFFFFFF00000000
        gdb.execute(f'set ${name} = {value:#x}')
    bp = gdb.Breakpoint(f'*{end:#x}', gdb.BP_HARDWARE_BREAKPOINT, temporary=True, internal=True)
    gdb.execute(f'set $pc = {start | 0xFFFFFFFF00000000:#x}')
    gdb.execute('continue', to_string=True)
    assert not bp.is_valid() and (int(gdb.parse_and_eval('$pc')) & 0xffffffff) == end


for offset in (0x2E9C0, 0x54258, 0x5BF88, 0x761EC, 0x54A1C):
    assert bytes(cpu.read_memory(offset + 0x7FFFF400, 8)) == rom[offset:offset + 8]
write(stop - 32, '9I', 0x40186000, 0x2419FFFE, 0x0319C024, 0x3C192000, 0x0319C025, 0x40986000, 0, 0, 0)
execute(stop - 32, stop)
cpu.write_memory(player, bytes(0x600))
cpu.write_memory(actor, bytes(0x300))
write(0x8013B3C0, 'I', transform)
write(transform, '16f', *(int(i % 5 == 0) for i in range(16)))
roots = []
for slot in range(4):
    source, size = struct.unpack_from('>II', rom, len(rom) - 32 + 8 * slot)
    base = 0x807B0000 + slot * 0x14000
    assert 0 < size <= 0x14000 and source + size <= len(rom)
    payload = rom[source:source + size]
    # GDB writes in small packets. The draw probe needs only the bank pointers;
    # Ares executes the CPU dispatcher and emits the real ship display-list call.
    cpu.write_memory(base, payload[:20])
    roots.append(word(base + 16))
    assert roots[-1] == struct.unpack_from('>I', rom, source + 16)[0]

write(0x8002E33C, 'I', 0xA07A0000)


def check_draw(label, slot, entry, success, fallback, **args):
    write(0x80137E64, 'I', display)
    write(0x80137E5C, 'I', matrices)
    target = roots[slot]
    execute(entry, success if target else fallback, **args)
    if target:
        end = word(0x80137E64)
        assert display < end < display + 128
        commands = list(struct.iter_unpack('>II', bytes(cpu.read_memory(display, end - display))))
        assert commands[-1] == (0x06000000, target), (label, commands, target)
    print(f'PASS {label}: slot {slot}, ship {target:#x}')


for slot in range(4):
    face = (slot if slot < 2 else slot ^ 1) + 1
    write(player + 0x1C4, 'I', slot)
    write(player + 0x49C + 0x2C, 'B', 0)
    check_draw('player with cockpit face hidden', slot, 0x80053658, 0x80053F6C, 0x80053660,
               a0=player + 0x49C, ra=0x80053F6C)
    write(player + 0x49C + 0x2C, 'B', face)
    check_draw('title fighter', slot, 0x80053658, stop, 0x80053660, a0=player + 0x49C)
    write(actor + 2, 'H', 195)
    write(actor + 0x88, 'I', face)
    check_draw('cutscene formation', slot, 0x8005B388, 0x8005B68C, 0x8005B390, a0=actor)
    write(actor + 2, 'H', 197)
    write(actor + 0xE4, 'H', face - 1)
    write(actor + 0x88, 'I', 0)
    check_draw('all-range fighter without face', slot, 0x8005B388, 0x8005B68C, 0x8005B390, a0=actor)
    if slot:
        write(actor + 2, 'H', 200)
        write(actor + 0x80, 'I', face - 1)
        check_draw('on-rails wingman', slot, 0x800755EC, 0x80075640, 0x800755F4, s1=actor)
    check_draw('versus player', slot, 0x80053E1C, 0x80053F6C, 0x80053E24, a3=player)
