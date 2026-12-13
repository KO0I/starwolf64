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
# Stop at the game DMA service and inspect the two transfers the loader issues.
execute(0x8002DB80, 0x800033E0)
def register(name):
    return int(gdb.parse_and_eval('$' + name)) & 0xffffffff

assert tuple(map(register, ('a0', 'a1', 'a2'))) == (0x1FE4000, 0x80718000, 0x8000)
execute(register('ra'), 0x800033E0, sp=register('sp'))
assert tuple(map(register, ('a0', 'a1', 'a2'))) == (0x1FEC000, 0x807AB000, 0x4000)
print('PASS both cartridge paint DMA ranges')
roots = []
paint_tables = []
for slot, address in enumerate((0x80718000, 0x8071C000, 0x807AB000)):
    start = 0x1FE4000 + slot * 0x4000
    cpu.write_memory(address, rom[start:start+64])
for slot in range(4):
    source, size = struct.unpack_from('>II', rom, len(rom) - 32 + 8 * slot)
    base = 0x807B0000 + slot * 0x14000
    assert 0 < size <= 0x14000 and source + size <= len(rom)
    payload = rom[source:source + size]
    # GDB writes in small packets. The draw probe needs only the bank pointers;
    # Ares executes the CPU dispatcher and emits the real ship display-list call.
    cpu.write_memory(base, payload[:24])
    paint_tables.append(word(base + 20))
    roots.append(word(base + 16))
    assert roots[-1] == struct.unpack_from('>I', rom, source + 16)[0]

write(0x8002E33C, 'I', 0xA07A0000)

# Run the post-DMA portion of the actual Original or Reverse loader. Retail's
# title table is Fox/Falco/Peppy/Slippy, while its faces are Fox/Falco/Slippy/Peppy.
loader = rom[0x2EE00:0x2EF10]
start = 0x8002E200 + loader.index(bytes.fromhex('0c000cf8')) + 8
end = 0x8002E200 + loader.index(bytes.fromhex('26730001'))
for slot, (title, face) in enumerate(((0, 0), (2, 3), (3, 2), (1, 1))):
    bank = 0x807B0000 + slot * 0x14000
    execute(start, end, s1=bank, s2=0x801ADA00, s3=slot, s4=0)
    assert bytes(cpu.read_memory(0x801ADA00 + title * 12, 12)) == bytes(cpu.read_memory(bank, 12))
    for table in (0x800CA26C, 0x800CA27C):
        assert word(table + face * 4) == word(bank + 12)
print('PASS title character animations and normal/expert face tables for all four story roles')


def check_draw(label, slot, entry, success, fallback, **args):
    write(0x80137E64, 'I', display)
    write(0x80137E5C, 'I', matrices)
    target = roots[slot]
    execute(entry, success if target else fallback, **args)
    assert bytes(cpu.read_memory(0x8002DC80, 60)) == bytes(cpu.read_memory(paint_tables[slot], 60)), label
    if target:
        end = word(0x80137E64)
        assert display < end < display + 128
        commands = list(struct.iter_unpack('>II', bytes(cpu.read_memory(display, end - display))))
        assert commands[-1] == (0x06000000, target), (label, commands, target)
    print(f'PASS {label}: slot {slot}, ship {target:#x}')


for slot in range(4):
    face = (1, 4, 3, 2)[slot]
    write(player + 0x1C4, 'I', slot)
    write(player + 0x49C + 0x2C, 'B', 0)
    check_draw('player with cockpit face hidden', slot, 0x80053658, 0x80053F6C, 0x80053660,
               a0=player + 0x49C, ra=0x80053F6C)
    execute(0x8005379C, 0x80053918, v0=0)
    execute(0x8005379C, 0x800537A4, v0=1)
    assert register('v0') == face
    write(player + 0x49C + 0x2C, 'B', face)
    check_draw('title fighter', slot, 0x80053658, stop, 0x80053660, a0=player + 0x49C)
    write(actor + 2, 'H', 195)
    write(actor + 0x88, 'I', face)
    check_draw('cutscene formation', slot, 0x8005B388, 0x8005B68C, 0x8005B390, a0=actor)
    write(actor + 0x88, 'I', 0)
    write(actor + 0x45, 'B', face)
    check_draw('cutscene formation with hidden face', slot, 0x8005B388, 0x8005B68C, 0x8005B390, a0=actor)
    write(actor + 0x45, 'B', 0)
    write(actor + 2, 'H', 198)
    write(actor + 0xE4, 'H', face - 1)
    check_draw('boss-fight wingman', slot, 0x8005B388, 0x8005B68C, 0x8005B390, a0=actor)
    write(actor + 2, 'H', 197)
    write(actor + 0xE4, 'H', face - 1)
    write(actor + 0x88, 'I', 0)
    check_draw('all-range fighter without face', slot, 0x8005B388, 0x8005B68C, 0x8005B390, a0=actor)
    if slot:
        write(actor + 2, 'H', 200)
        write(actor + 0x80, 'I', face - 1)
        check_draw('on-rails wingman', slot, 0x800755EC, 0x80075640, 0x800755F4, s1=actor)
    check_draw('versus player', slot, 0x80053E1C, 0x80053F6C, 0x80053E24, a3=player)


# The animated skeleton owns the intact wing pointers. Detached debris has
# different display lists with its own hinge vertices. Read the same limb
# pointers that Animation_DrawSkeleton passes to the game's override.
_, arwing_start, arwing_end, compressed = struct.unpack_from('>4I', rom, 0xDE480 + 9 * 16)
assert not compressed
arwing = rom[arwing_start:arwing_end]


def limb_draw(index):
    limb, = struct.unpack_from('>I', arwing, 0x16610 + 4 * index)
    assert limb >> 24 == 3
    return struct.unpack_from('>I', arwing, limb & 0xFFFFFF)[0]


wing_draws = (limb_draw(17), limb_draw(12), limb_draw(13), 0x03014BF0, 0x03015120)

for slot, table in enumerate(paint_tables):
    write(player + 0x1C4, 'I', slot)
    execute(0x80052884, 0x8005288C, a0=player)
    assert bytes(cpu.read_memory(0x8002DC80, 60)) == bytes(cpu.read_memory(table, 60))
    for begin, end, index in ((0x80052908, 0x80052924, 13), (0x80052938, 0x80052954, 12),
                              (0x80052AF8, 0x80052B14, 14)):
        write(display, '2I', 0, 0)
        execute(begin, end, v0=display, s0=0x80137E64)
        assert word(display) == 0x06000000 and word(display+4) == word(table+4*index)
    # Run the game's limb override epilogue with the chosen healthy/broken limb,
    # an absent wing, and an unrelated cockpit display list.
    for index in (*range(5), -1, -2):
        source = wing_draws[index] if index >= 0 else (0 if index == -1 else 0x03003960)
        write(actor, 'I', source)
        write(stack + 68, 'I', actor)
        execute(0x80053644, 0x8005364C)
        expected = word(table + index*4) if index >= 0 and table != 0x8002DCC0 else source
        assert word(actor) == expected, f'Slot {slot+1} limb {source:#x} drew {word(actor):#x}, expected {expected:#x}'
    print(f'PASS animated Wolfen wings, damaged wings, Story hull/turret, Versus tank for slot {slot}')
execute(0x8002DC00, stop)
assert int(gdb.parse_and_eval('$t0')) & 0xffffffff == (roots[2] or word(paint_tables[2] + 20))
print('PASS Titania captive fighter')


for where, argument, roles in (
        (0x8002D940, 0x34, (2, 3, 4, 0)), (0x8002D950, 0x2C, (2, 3, 4, 0)),
        (0x8002D960, 0x54, (2, 3, 4, 0)), (0x8002D970, None, (2, 3, 4, 0)),
        (0x8002D980, None, (4, 3, 2, 0)), (0x8002D9A0, 0x34, (3, 2, 4, 0)),
        (0x8002D9C0, 0x2C, (1, 2, 3, 4)), (0x8002DA00, 0x6C, (2, 3, 4, 0)),
        (0x8002DA10, 0x2C, (4, 3, 2, 0)), (0x8002DA20, 0x2C, (2, 4, 0, 0)),
        (0x8002DA40, 0x3C, (3, 2, 4, 0)), (0x8002DA50, 0x3C, (3, 4, 2, 0)),
        (0x8002DA80, None, (1,))):
    for role, expected in enumerate(roles):
        write(actor + 0x45, 'B', 0)
        if argument is not None:
            write(stack + argument, 'I', role)
        execute(where, 0x800612B8, a0=actor+0x1C, s2=role)
        assert bytes(cpu.read_memory(actor+0x45, 1))[0] == expected
print('PASS retail formation setup role tags and non-crew actors')
