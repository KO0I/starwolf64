"""Run under Ares' GDB server with a disposable, booted US Rev 1 Main Game cartridge.

Set STARWOLF_CHECK_ROM to the cartridge used by Ares, then source this file in GDB.
The check executes the resident draw, item load, pickup and actor damage paths in scratch RAM.
"""
import os
from pathlib import Path
import struct
import gdb

rom = Path(os.environ['STARWOLF_CHECK_ROM']).read_bytes()
inferior = gdb.selected_inferior()
display, matrices, transform = 0x803E0000, 0x803E1000, 0x803E2000
stack, player, shot, actor, record, stop = 0x803DF000, 0x803D1000, 0x803D3000, 0x803D4000, 0x803D5000, 0x803DE020
items, strength = 0x801737E0, 0x80161AA8


def write(address, fmt, *values):
    inferior.write_memory(address, struct.pack('>' + fmt, *values))


def read(address, fmt):
    return struct.unpack('>' + fmt, bytes(inferior.read_memory(address, struct.calcsize('>' + fmt))))


def word(address):
    return read(address, 'I')[0]


def reg(name, value):
    if 0x80000000 <= value <= 0xFFFFFFFF:
        value |= 0xFFFFFFFF00000000
    gdb.execute(f'set ${name} = {value:#x}')


def execute(start, end=stop, **registers):
    for name, value in dict(sp=stack, ra=stop, **registers).items():
        reg(name, value)
    bp = gdb.Breakpoint(f'*{end:#x}', gdb.BP_HARDWARE_BREAKPOINT, temporary=True, internal=True)
    reg('pc', start)
    gdb.execute('continue', to_string=True)
    assert not bp.is_valid() and int(gdb.parse_and_eval('$pc')) & 0xFFFFFFFF == end


assert bytes(inferior.read_memory(0x8003A28C, 0x40C)) == rom[0x3AE8C:0x3B298]
# Enable floating-point instructions and mask interrupts while using disposable scratch state.
write(stop - 32, '9I', 0x40186000, 0x2419FFFE, 0x0319C024, 0x3C192000, 0x0319C025, 0x40986000, 0, 0, 0)
execute(stop - 32)
inferior.write_memory(player, bytes(0x500))
inferior.write_memory(shot, bytes(0x70))
inferior.write_memory(actor, bytes(0x2F4))
write(0x80178280, 'I', player)
write(player + 0x1C8, '2I', 3, 1)   # active Landmaster
write(0x801778E8, 'I', 0)            # story
write(0x801778A8, 'I', 1)
write(0x80177DB0, 'I', 1)
write(shot + 2, 'H', 5)
write(shot + 0x68, 'I', 0)
write(0x8013B3C0, 'I', transform)
write(transform, '16f', *(int(i % 5 == 0) for i in range(16)))

# The stock course loader calls the wrapper with an available item and a real stage record.
load = 0x80000000 | ((word(0x80062410) & 0x3FFFFFF) << 2)
pickup = word(0x800CEE74)
for level, z, z2, x, y in [(12, 4320., -1500, -100, 50), (11, 39754.8984375, 1000, -305, 700)]:
    write(0x80178234, 'I', level)
    write(strength, 'I', 0)
    for tier, count, color, damage in [(0, 1, 0xFF201800, 10), (1, 2, 0xFF201800, 12), (2, 2, 0x2060FF00, 15)]:
        assert word(strength) == tier
        write(0x80137E64, 'I', display)
        write(0x80137E5C, 'I', matrices)
        # Enter at the stock renderer's tank case, then stop at its common epilogue.
        execute(0x8003A28C, 0x8003AF74, s1=shot)
        length = word(0x80137E64) - display
        assert 0 < length < 0x400
        commands = list(struct.iter_unpack('>II', bytes(inferior.read_memory(display, length))))
        draws = [arg for op, arg in commands if op == 0x06000000]
        assert draws.count(0x03006940) == count, commands
        palettes = [arg for arg in draws if 0x3A28C < arg < 0x3A698]
        assert len(palettes) == 1
        assert read(0x80000000 | palettes[0], '6I') == (0xFA000000, 0xFFFFFFFF, 0xFB000000, color, 0xB8000000, 0)
        assert (read(matrices + 24, 'h')[0] == 0 if count == 1 else
                [read(matrices + i * 64 + 24, 'h')[0] for i in range(count)] == [-30, 30])
        execute(0x80037CF4, 0x80037E40, a0=shot, a1=actor, a2=1)
        assert read(actor + 0xD6, 'h')[0] == damage
        inferior.write_memory(items, bytes(20 * 0x6C))
        write(record, 'f7h2x', z, z2, x, y, 0, 0, 0, 336)
        execute(load, a0=items, a1=record)
        assert read(items + 2, 'H')[0] == 336
        laser = items + 0x6C
        if tier < 2:
            assert read(laser + 2, 'H')[0] == 322 and word(laser + 0x24) == pickup
            assert read(laser + 12, 'f')[0] == read(items + 12, 'f')[0] + 300
            write(laser + 0x4C, 'B', 1)  # Collision has marked this real pickup as collected.
            execute(pickup, a0=laser)
            assert read(laser + 0x46, 'B')[0] == 1 and word(strength) == tier + 1
        else:
            assert read(laser, 'B')[0] == 0
        print(f'PASS level {level}, tier {tier}, {count} bolts, env {color:08x}, actor damage {damage}')

# Execute each retail effect at its draw entry. Check the actual RDP commands, jet count,
# draw destinations and transformed side positions. The Versus jet has color baked into its sprite.
write(0x801778A0, 'I', 0)  # camera owner
write(0x80161418, '16f', *(int(i % 5 == 0) for i in range(16)))
def effect_commands(entry):
    write(0x80137E64, 'I', display)
    write(0x80137E5C, 'I', matrices)
    execute(entry, a0=player)
    size = word(0x80137E64) - display
    assert 0 < size <= 0x400
    return list(struct.iter_unpack('>II', bytes(inferior.read_memory(display, size))))

for versus in (0, 1):
    write(0x801778E8, 'I', versus)
    write(player + 0x194, 'f', 4.0)  # maximum boost glow on ignition
    boost = effect_commands(0x8005478C)
    assert (0xFB000000, 0xFF50C0FF) in boost and (0x06000000, 0x01024AC0) in boost, boost
    jets = 0x0301B6E0 if versus else 0x030066B0
    for right, left in ((0, 1), (1, 0), (1, 1)):
        write(player + 0x16C, '2f', right, left)
        commands = effect_commands(0x80052D48)
        assert commands.count((0x06000000, jets)) == right + left
        assert [read(matrices + i * 64 + 24, 'h')[0] for i in range(right + left)] == (
            ([20] if right else []) + ([-20] if left else []))
        if not versus:
            assert (0xFB000000, 0x00FF00C0) in commands
        else:
            assert (0xFA000000, 0xFFFFFF96) in commands
    print(f'PASS {"Versus" if versus else "Story"} pink boost, individual green left and right lift jets and both together')
