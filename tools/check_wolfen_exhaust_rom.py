"""Probe a running US 1.1 cartridge's live N64 exhaust renderer with Ares' GDB server.

Start Ares in interpreter mode with the cartridge and GDB server enabled. Once booted, run
STARWOLF_CHECK_ROM=game.z64 gdb -batch -ex 'set architecture mips:4300' \
    -ex 'set endian big' -ex 'target remote localhost:9123' -x tools/check_wolfen_exhaust_rom.py
Use a disposable emulator session. The probe overwrites scratch RAM and game state.
"""
import os
from pathlib import Path
import struct
import gdb

rom = Path(os.environ['STARWOLF_CHECK_ROM']).read_bytes()
inferior = gdb.selected_inferior()
display = 0x803E0000
stack = 0x803DF000
actor = 0x803DC000
master = 0x80137E64
pink = 0xFF50C0FF
green = 0x00FF00FF
blue = 0x0000FFFF


def reg(name, value):
    if 0x80000000 <= value <= 0xFFFFFFFF:
        value |= 0xFFFFFFFF00000000
    gdb.execute(f'set ${name} = {value:#x}')


def word(address, value):
    inferior.write_memory(address, struct.pack('>I', value))


def read(address, size):
    return bytes(inferior.read_memory(address, size))


def execute(start, stop):
    bp = gdb.Breakpoint(f'*{stop:#x}', gdb.BP_HARDWARE_BREAKPOINT, temporary=True, internal=True)
    reg('pc', start)
    gdb.execute('continue', to_string=True)
    assert int(gdb.parse_and_eval('$pc')) & 0xFFFFFFFF == stop and not bp.is_valid()


def fixture(space=0, expert=0, versus=0):
    reg('sp', stack)
    word(master, display)
    inferior.write_memory(0x80177C98, bytes([space]))
    inferior.write_memory(0x801779F8, bytes([expert]))
    word(0x801778E8, versus)


def color():
    end, = struct.unpack('>I', read(master, 4))
    assert 0 < end - display <= 64
    commands = list(struct.iter_unpack('>II', read(display, end - display)))
    return next(value for command, value in commands if command == 0xFB000000)


def check(label, actual, expected):
    assert actual == expected, f'{label}: got {actual!r}, expected {expected!r}'
    print(f'PASS {label}: {actual!r}')


def launch(phase, expected_color, expected_z, **mode):
    fixture(**mode)
    # The phasing branch reads the comparison value in at and the current phase in t1.
    reg('at', 1)
    reg('t1', phase)
    reg('t8', 0x80170000)
    reg('s0', actor)
    reg('s1', master)
    word(actor + 0x34, 1)
    word(actor + 0x44, 0x3F800000)
    word(0x801B7024, 0x3CA3D70A)
    word(0x801B7028, 0x3E4CCCCD)
    word(0x8014B3C0, actor + 0x1000)
    execute(0x8018D584, 0x8018D634)
    xyz = [struct.unpack('>f', struct.pack('>I', int(gdb.parse_and_eval(reg)) & 0xFFFFFFFF))[0]
           for reg in ('$a1', '$a2', '$a3')]
    check(f'launch phase {phase}', (hex(color()), *xyz), (hex(expected_color), 0., 0., expected_z))


def player(label, expected, form=0, num=0, **mode):
    fixture(**mode)
    word(stack + 40, actor)
    word(actor + 0x1CC, form)
    word(actor + 0x1C4, num)
    execute(0x800548EC, 0x800548F8)
    check(label, hex(color()), hex(expected))


def wingman(label, expected, caller, face=1, **mode):
    fixture(**mode)
    word(stack + 96, actor)
    word(stack + 36, caller)
    word(actor + 0x88, face)
    execute(0x8005AE68, 0x80005B00)
    z, = struct.unpack('>f', struct.pack('>I', int(gdb.parse_and_eval('$a3')) & 0xFFFFFFFF))
    check(label + ' Z', z, -72. if expected == blue else -60.)
    execute(0x8005AFAC, 0x8005AFB8)
    check(label, hex(color()), hex(expected))


def rival(call, base_color, space, expected):
    fixture(space)
    reg('s1', actor)
    reg('a0', actor)
    reg('a1', base_color)
    execute(call, 0x8005B1E8)
    check(f'rival {call:#x} in {"space" if space else "atmosphere"}', int(gdb.parse_and_eval('$a1')), expected)


def flight(scale, expected_z, num=0, **mode):
    fixture(**mode)
    reg('s0', actor)
    word(actor + 0x1c4, num)
    inferior.write_memory(actor + 0x194, struct.pack('>f', scale))
    execute(0x80055C8C, 0x80006970)
    coordinates = struct.unpack('>3f', read(int(gdb.parse_and_eval('$a1')) & 0xFFFFFFFF, 12))
    check(f'flight boost {scale}', coordinates, (0., -14., expected_z))


# Menu overlays are not always resident when attaching. Load the actual target
# cartridge's title instructions at their normal address, without substituting code.
menu = next(start for virtual, start, end, compressed in
            struct.iter_unpack('>4I', rom[0xDE480:0xDE880])
            if virtual == 0xEBFBE0 and not compressed and end - start == 0x30680)
inferior.write_memory(0x8018D584, rom[menu + 0x6064:menu + 0x611C])
assert read(0x8005465C, 304) == rom[0x5525C:0x5538C], 'Loaded ROM differs from STARWOLF_CHECK_ROM'
# Disable interrupts during the draw calls and enable the floating-point unit.
for i, instruction in enumerate((0x40186000, 0x2419FFFE, 0x0319C024, 0x3C192000,
                                 0x0319C025, 0x40986000, 0, 0, 0)):
    word(0x803DE000 + 4 * i, instruction)
execute(0x803DE000, 0x803DE020)

word(0x8002E33C, 0)  # No selectable roster loaded.
launch(1, 0xFF80D8FF, -30.)
launch(0, pink, -65.)
launch(1, blue, -36., expert=1)
launch(0, blue, -78., expert=1)
player('player planet', green)
player('player space', pink, space=1)
player('Expert pilot', blue, expert=1)
player('Expert versus', green, expert=1, versus=1)
player('other Expert pilot', green, expert=1, num=1)
player('Landmaster on planet', pink, form=1)
player('Landmaster in space', pink, space=1, form=1)
player('Blue Marine in space', green, space=1, form=2)
wingman('team planet', green, 0x8005B694)
wingman('team space', pink, 0x8005B694, space=1)
wingman('Expert team leader', blue, 0x8005B694, expert=1)
wingman('Expert team wingman', green, 0x8005B694, expert=1, face=2)
wingman('event teammate in space', pink, 0x80075648, space=1)
wingman('James on planet', blue, 0x8004FF90)
wingman('unrelated actor in space', green, 0x80035818, space=1)
for address, base in ((0x80035708, 2), (0x80035750, 2), (0x800357D0, 3), (0x800357E0, 2)):
    rival(address, base, 0, base)
    rival(address, base, 1, 4)
flight(0., -60.)
flight(1.5, -90.)
flight(0., -72., expert=1)
flight(1.5, -102., expert=1)

# A personalized download contains the selected model DMA descriptors in the
# last 32 bytes. Install their actual hull commands to exercise co-op ownership.
if len(rom) == 0x2000000 and rom[0x54258:0x5425C] == bytes.fromhex('0800b770'):
    word(0x8002E33C, 4)
    for slot in range(4):
        start, size = struct.unpack_from('>II', rom, len(rom) - 32 + slot * 8)
        base = 0x7B0000 + slot * 0x14000
        hull, = struct.unpack_from('>I', rom, start + 16)
        word(0x80000000 + base + 16, hull)
        vitzy = False
        if hull:
            assert base <= hull < base + size
            command, = struct.unpack_from('>I', rom, start + hull - base)
            word(0x80000000 + hull, command)
            vitzy = command == 0x06000000
        word(0x8002DCBC, slot + 1)
        player(f'selected pilot {slot}', blue if vitzy else pink, num=slot, space=1)
        flight(0.5, -87. if vitzy else -75., num=slot)
        wingman(f'selected wingman {slot}', blue if vitzy else green, 0x8005B694)
        launch(0, blue if vitzy else pink, -78. if vitzy else -65.)
