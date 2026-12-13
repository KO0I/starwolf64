"""Run in GDB connected to a disposable, booted US 1.1 ROM in Ares.

Set STARWOLF_CHECK_ROM to the ROM under test. This probes the retail draw
decisions and overwrites scratch RAM and game state in the emulator.
"""
import os
from pathlib import Path
import struct

import gdb


rom = Path(os.environ['STARWOLF_CHECK_ROM']).read_bytes()
cpu = gdb.selected_inferior()
stack = 0x803DF000
player = 0x803DC000


def register(name, value):
    gdb.execute(f'set ${name} = {value | 0xFFFFFFFF00000000:#x}')


def store(address, value, fmt='I'):
    cpu.write_memory(address, struct.pack('>' + fmt, value))


def route(label, start, destinations, expected):
    breakpoints = [gdb.Breakpoint(f'*{pc:#x}', gdb.BP_HARDWARE_BREAKPOINT, internal=True)
                   for pc in destinations]
    register('pc', start)
    gdb.execute('continue', to_string=True)
    pc = int(gdb.parse_and_eval('$pc')) & 0xFFFFFFFF
    for bp in breakpoints:
        bp.delete()
    assert pc == expected, f'{label}: took {pc:#x}, expected {expected:#x}'
    print('PASS', label)


for offset in (0x5BFEC, 0x5C004, 0x54A14):
    assert bytes(cpu.read_memory(0x7FFFF400 + offset, 8)) == rom[offset:offset + 8]

register('sp', stack)
store(0x80178280, player)

# Enter the real decision immediately after the actor's camera-space transform.
def crew(label, x, z, full, boss=0, level=0, state=4):
    store(stack + 0x30, x, 'f')
    store(stack + 0x38, z, 'f')
    store(0x80178284, boss)
    store(0x80178234, level)
    store(player + 0x1C8, state)
    detailed, fallback = 0x8005B468, 0x8005B5E4
    route(label, 0x8005B3CC, (detailed, fallback), detailed if full else fallback)


crew('near wingman', 20, -25, True)
crew('wingman 3500 units forward', 0, -3500, True)
crew('wingman 3500 units to the side', 3500, -20, True)
crew('boss encounter', 20, -25, False, boss=1)
crew('Venom 2 boss', 3500, -3500, True, boss=1, level=19)
crew('completed mission', 3500, -3500, True, boss=1, state=7)
crew('Macbeth', 20, -25, False, level=11)
crew('Titania', 20, -25, False, level=12)

# The player tests campaign vs. competitive Versus separately from camera count.
for label, cameras, versus in (('solo player', 1, 0), ('co-op player', 4, 0),
                               ('competitive Versus player', 4, 1)):
    register('t9', 0x80170000)
    register('a3', player)
    store(0x801778A8, cameras)
    store(0x801778E8, versus)
    skeleton_call, versus_wings = 0x80053F64, 0x80053E1C
    route(label, 0x80053E08, (skeleton_call, versus_wings), versus_wings if versus else skeleton_call)
