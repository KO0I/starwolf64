"""Install selectable identities in the published US 1.1 Reverse co-op cartridge."""
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import struct

from build_wolfen import TABLE, commands, manifest
from crew_hud import MARK_TABLE_OFFSET
from reverse_roster_ships import PILOTS, DEFAULT
from rom_roster import COMMON, VERSUS, STATUS, LABELS, FRAME, STORY_ROLE, badge, color_for, install_namecards
from roster_portraits import SURFACES
from wolf_dialogue import RADIO_BASE


# Co-op's controller order is Wolf, Krystal, Kami, Panther. Campaign radio and
# status resources are indexed by the retail roles Fox, Falco, Peppy, Slippy.
ROLE = STORY_ROLE
MARK = (0, 3, 2, 1)
APPLY = 0x8072F7A4


def expand_descriptor(descriptor):
    if descriptor['pilot_count'] != 4 or descriptor['default_pilot_ids'] != list(range(4)):
        raise ValueError('Unexpected Reverse co-op preset layout')
    return {**descriptor,
            'pilots': [dict(id=i, name=name.title(), rgb=list(color_for(name, 0))) for i, name in enumerate(PILOTS)],
            'scope': 'Reverse campaign co-op pilots, ships, portraits, labels, HUD, weapons, reticles, charges and teammate badges.'}


def install_identity(target, source, resources, report, slots, store):
    symbols = report['campaign_symbols']
    campaign = report['campaign_rom'] - report['campaign_ram']
    resident = report['module_rom'] - report['module_ram']
    preset = symbols['gCoopPilotPreset']
    location = campaign + APPLY
    routine = Path(__file__).with_name('n64').joinpath('reverse_roster_preset.bin').read_bytes()
    if (report['campaign_ram'] != 0x80720000 or symbols['Coop_ApplyPilotPreset'] != APPLY
            or symbols['Coop_Enabled'] - APPLY != 268 or preset != 0x807A8FC0
            or symbols['gCoopPilotIds'] != preset - 4 or symbols['gCoopPilotColors'] != preset - 16
            or target[campaign + preset:campaign + preset + 12] != b'CPIL\0\0\0\1\0\1\2\3'
            or sha256(target[location:location + 268]).hexdigest() !=
               'df325f95901fad748d14bd0f1191e67a38671686f2cf37a9429a1a1a012a7821'
            or len(routine) != 265 or routine[-21:] != b''.join(color_for(p, 0) for p in PILOTS)):
        raise ValueError('Unexpected Reverse co-op pilot code or data')
    target[location:location + 268] = routine.ljust(268, b'\0')

    def patch_word(address, before, after):
        if struct.unpack_from('>I', target, address)[0] != before:
            raise ValueError(f'Unexpected Reverse co-op instruction or pointer at {address:#x}')
        struct.pack_into('>I', target, address, after)

    marker_lookup = campaign + symbols['crewSlot.0']
    if struct.unpack_from('>4I', target, marker_lookup) != MARK:
        raise ValueError('Unexpected Reverse co-op marker order')
    # The four personalized display lists correspond to physical controller slots.
    # A seven-pilot ID cannot index this old four-entry table directly.
    patch_word(campaign + 0x807317DC, 0x90420000, 0x03C01025)

    segments = {v: (start, end, zipped) for v, start, end, zipped in
                struct.iter_unpack('>4I', target[TABLE:TABLE + 64 * 16])}

    @lru_cache(None)
    def segment(stem):
        virtual, _ = manifest(stem)
        start, end, compressed = segments[virtual]
        if compressed or not 0x101000 <= start < end <= len(target):
            raise ValueError('Unexpected Reverse roster segment ' + stem)
        return start

    def record(slot, address, size, payload):
        if not 0x101000 <= address <= len(target) - size:
            raise ValueError(f'Invalid Reverse roster destination {address:#x}')
        sources = {}
        for name in PILOTS:
            variants = []
            for hue in range(slot + 1):
                data = payload(name, hue)
                if len(data) != size:
                    raise ValueError(f'Invalid {name} payload at {address:#x}')
                variants.append(store(data))
                if name == DEFAULT[slot] and hue == 0:
                    target[address:address + size] = data
            sources[name] = variants
        slots[slot].append(dict(offset=address, size=size, sources=sources))

    def portrait(slot, address, kind):
        width, height = SURFACES[kind]
        size = width * height * 2

        def pixels(name, hue):
            data = resources[f'roster/{name}/v{hue}/{kind}']
            if struct.unpack_from('<4I', data, 64) != (2, width, height, size):
                raise ValueError(f'Invalid {name} {kind} portrait')
            return data[80:]

        record(slot, address, size, pixels)

    common = segment('ast_common')
    radio = segment('ast_radio')
    resident_common = resident + symbols['aFoxPortraitTex'] - COMMON[0]
    if (target[radio + 0x10CC:radio + 0x10D9] != b'WOLF\0PANTHER\0'
            or target[radio + 0x616A:radio + 0x6184] !=
               bytes.fromhex('0000 0036 0032 0045 000c 0023 0036 0040 003f 004c 0001 0000 0000')
            or struct.unpack_from('>I', target, radio + 0xCDF0)[0] != RADIO_BASE):
        raise ValueError('Unexpected Reverse co-op radio name storage')

    # Retail radio and Versus share eight-byte per-role labels. Titania's
    # custom dialogue points at the same name cells further below.
    speakers = ((0x8BA68, 11, RADIO_BASE + 0x10CC, 0, RADIO_BASE + 0x10CC),
                (0x8BA98, 12, RADIO_BASE + 0x10D1, 3, RADIO_BASE + 0x10D1),
                (0x8BAF8, 14, 0x800D7744, 1, 0x800D9264),
                (0x8BAC8, 13, 0x800D773C, 2, 0x800D926C))
    for slot, role in enumerate(ROLE):
        instruction, reg, old, table, old_table = speakers[role]
        addr = RADIO_BASE + LABELS[role]

        def addr_words(value):
            return (0x3C000000 | reg << 16 | (value + 0x8000) >> 16,
                    0x24000000 | reg << 21 | reg << 16 | (value & 0xffff))

        for index, (before, after) in enumerate(zip(addr_words(old), addr_words(addr))):
            patch_word(instruction + index * 4, before, after)
        patch_word(0xD5880 + table * 4, old_table, addr)
        record(slot, radio + LABELS[role], 8, lambda name, hue: name.upper().encode().ljust(8, b'\0'))

        for off in (COMMON[role], 0x6F20) if role == 0 else (COMMON[role],):
            # The resident radio renderer addresses its own copy of ast_common.
            # Venom's Star Fox opponents use a separate gVenomN64Common bank.
            for start in (common + off, resident_common + off):
                for index, kind in enumerate(('portrait', 'portrait-open')):
                    portrait(slot, start + index * FRAME, kind)
        for index, kind in enumerate(('portrait', 'portrait-open')):
            portrait(slot, segment('ast_vs_menu') + VERSUS[role] + index * FRAME, kind)
        if role:
            portrait(slot, segment('ast_map') + STATUS[role], 'status')
        else:
            for off, kind in ((0x44820, 'briefing'), (0x46CD0, 'briefing-mouth')):
                portrait(slot, segment('ast_map') + off, kind)

    install_namecards(target, DEFAULT, segment, record)

    # Titania's reunion has three team speakers and independent enemy portraits.
    # Give the two custom radio cues stable IDs so changing their names cannot
    # accidentally reroute the portrait when a new name starts with K.
    for ram, before, after in ((0x8072E298, 0x8e020000, 0x8e020008),
                               (0x8072E29C, 0x2403004b, 0x10000004),
                               (0x8072E2A0, 0x80440000, 0),
                               (0x8072E2B0, 0x24030061, 0x2403fffe),
                               (0x8072E2B8, 0x24030072, 0x2403fffd)):
        patch_word(campaign + ram, before, after)
    for slot, rows, old_name, old_id, new_id in (
            (0, (8, 10, 12, 15), 0x8073484C, 200, 200),
            (1, (11,), 0x807348D8, 0xffffffff, 0xfffffffd),
            (2, (3,), 0x80734774, 0xffffffff, 0xfffffffe)):
        name = DEFAULT[slot].title()
        if target[campaign + old_name:campaign + old_name + len(name) + 1] != name.encode() + b'\0':
            raise ValueError('Unexpected Titania reunion speaker ' + name)
        portrait(slot, campaign + symbols[f'TitaniaN64_{name}Portrait'], 'portrait')
        for row in rows:
            entry = campaign + 0x80782EA0 + row * 16
            patch_word(entry, old_name, RADIO_BASE + LABELS[ROLE[slot]])
            patch_word(entry + 8, old_id, new_id)

    # Snapshot all four original glyphs before any slot is personalized.
    textures = []
    for entry in MARK:
        pointer = struct.unpack_from('>I', target, MARK_TABLE_OFFSET + entry * 4)[0]
        addresses = dict(commands(target, common + (pointer & 0xffffff)))
        textures.append(common + (addresses[0xFD500000] & 0xffffff))
    originals = {name: bytes(target[addr:addr + 128]) for name, addr in zip(DEFAULT, textures)}
    for slot, address in enumerate(textures):
        record(slot, address, 128, lambda name, hue: originals[name] if name in originals else badge(name))
