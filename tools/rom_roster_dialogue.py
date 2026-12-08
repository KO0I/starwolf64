"""Install Story radio text selected by the four cartridge crew slots."""
from pathlib import Path
import struct

from roster_dialogue import message_variants, PILOT_NAMES
from wolf_dialogue import RADIO_BASE


TEXT_ROM = 0x1FF0000
TEXT_RAM = 0x807A0000
TEXT_BYTES = 0x8000
TABLE_OFFSET = 0x100
LOOKUP_OFFSET = 0xCCAC


def install_dialogue(target, radio, slots, store):
    """Write fitting text in place; index longer variants in resident Expansion RAM."""
    if len(target) < TEXT_ROM + TEXT_BYTES:
        target.extend(bytes(0x2000000 - len(target)))
    if any(target[TEXT_ROM:TEXT_ROM + TEXT_BYTES]):
        raise ValueError('Selected crew dialogue bank is occupied')

    messages = []
    for pos in range(radio + LOOKUP_OFFSET, radio + LOOKUP_OFFSET + 0x2000, 8):
        message_id, address = struct.unpack_from('>iI', target, pos)
        if message_id == -1:
            break
        offset = address - RADIO_BASE
        if not 0 <= offset < LOOKUP_OFFSET or offset & 1:
            raise ValueError(f'Unexpected address for Story message {message_id}')
        start = radio + offset
        codes = []
        for i in range(start, radio + LOOKUP_OFFSET, 2):
            code, = struct.unpack_from('>H', target, i)
            codes.append(code)
            if code == 0:
                break
        result = message_variants(message_id, codes)
        if result:
            slot, variants = result
            payloads = [struct.pack(f'>{len(v)}H', *v) for v in variants]
            messages.append((start, address, slot, payloads))
    else:
        raise ValueError('Missing Story radio table terminator')

    def relocated(slot, payloads):
        return max(map(len, payloads)) > len(payloads[slot])

    count = sum(relocated(slot, payloads) for _, _, slot, payloads in messages)
    pair = TEXT_ROM + TABLE_OFFSET
    cursor = (pair + (count + 1) * 8 + 7) & ~7
    for start, address, slot, payloads in messages:
        size = max(map(len, payloads))
        if relocated(slot, payloads):
            # A zero header leaves the original text and message pointer untouched.
            # Each selected caption carries its original key for repeated voice lookups.
            payloads = [bytes(size + 4) if pilot == slot else struct.pack('>I', address) + data
                        for pilot, data in enumerate(payloads)]
            size += 4
            start = cursor
            struct.pack_into('>II', target, pair, address, TEXT_RAM + start - TEXT_ROM + 4)
            pair += 8
            # The radio paging code reads 60 glyphs ahead, including past END.
            cursor = (cursor + size + 120 + 7) & ~7
            if cursor > TEXT_ROM + TEXT_BYTES:
                raise ValueError('Selected crew dialogue exceeds its Expansion RAM allocation')
        sources = {}
        for name, payload in zip(PILOT_NAMES, payloads, strict=True):
            source = store(payload.ljust(size, b'\0'))
            sources[name.lower()] = [source] * 4
        source = sources[PILOT_NAMES[slot].lower()][0]
        target[start:start + size] = target[source:source + size]
        slots[slot].append(dict(offset=start, size=size, sources=sources))

    resolver = Path(__file__).with_name('n64').joinpath('roster_dialogue.bin').read_bytes()
    if not 0 < len(resolver) <= TABLE_OFFSET:
        raise ValueError('Invalid cartridge dialogue resolver size')
    target[TEXT_ROM:TEXT_ROM + len(resolver)] = resolver
