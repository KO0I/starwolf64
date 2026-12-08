"""Install the selectable crew in the Expansion Pak build of Reverse co-op."""
import struct

from build_wolfen import TABLE
from rom_roster_dialogue import TEXT_ROM
from rom_roster_models import install_models, model_banks

PILOTS = ('wolf', 'krystal', 'kami', 'panther', 'bill', 'katt', 'vitzy')
DEFAULT = PILOTS[:4]


def prepare_reverse_roster(rom, source, resources, report):
    from reverse_roster_identity import install_identity

    target = bytearray(rom)
    if len(target) != 0x2000000:
        raise ValueError('Reverse co-op crew assets require the 32 MiB cartridge build')
    table = struct.iter_unpack('>4I', rom[TABLE:TABLE + 64 * 16])
    cursor = (max(len(rom.rstrip(b'\0')), max(end for _, _, end, _ in table)) + 15) & ~15
    written = {}

    def store(payload):
        nonlocal cursor
        data = bytes(payload)
        if data not in written:
            end = cursor + len(data)
            if end > TEXT_ROM:
                raise ValueError('Reverse co-op crew assets exceed cartridge storage')
            target[cursor:end] = data
            written[data] = cursor
            cursor = (end + 15) & ~15
        return written[data]

    slots = [[], [], [], []]
    install_identity(target, source, resources, report, slots, store)
    banks = model_banks(resources, source, PILOTS)
    install_models(target, slots, banks, report, pilots=PILOTS, defaults=DEFAULT, reverse=True)
    return target, slots
