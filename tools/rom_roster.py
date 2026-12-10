"""Bake selectable crew portraits, name labels and badges into US 1.1 cartridge assets."""
import colorsys
from functools import lru_cache
import struct

from PIL import Image, ImageDraw, ImageFont

from build_wolfen import TABLE, commands, manifest
from comptool import calculate_crcs
from crew_hud import MARK_TABLE_OFFSET
from roster_portraits import PILOTS, SURFACES
from rom_roster_dialogue import install_dialogue
from wolf_dialogue import RADIO_BASE
from wolf_identity import CARDS

DEFAULT = ('wolf', 'krystal', 'kami', 'panther')
# The title, radio, and portrait arrays are ordered Fox, Falco, Peppy, Slippy.
SLOT_ROLES = ('fox', 'peppy', 'slippy', 'falco')
STORY_ROLE = (0, 2, 3, 1)
AUTHORED_CREW = ('wolf', 'panther', 'krystal', 'kami')
ART_PILOTS = tuple(AUTHORED_CREW[role] for role in STORY_ROLE)
COLORS = ((255, 30, 0), (255, 220, 0), (90, 90, 255), (0, 220, 160),
          (154, 185, 88), (204, 147, 233), (239, 155, 101), (101, 181, 121), (230, 143, 185), (231, 128, 208))
COMMON = (0x50E0, 0x32A0, 0xBAC0, 0xD900)
VERSUS = (0x8EE0, 0x70A0, 0xAD20, 0xCB60)
STATUS = (None, 0x32440, 0x32A60, 0x44180)
LABELS = (0x10CC, 0x10D4, 0x10DC, 0x617C)
FRAME = 44 * 44 * 2
MARK_SLOT = (0, 3, 2, 1)


def texture_text(name, width, height, colors=None):
    font = ImageFont.load_default(size=max(6, height - 2))
    mask = Image.new('L', (width, height))
    draw = ImageDraw.Draw(mask)
    while True:
        l, t, r, b = draw.textbbox((0, 0), name, font=font)
        if r - l <= width - 2 or font.size <= 6:
            break
        font = ImageFont.load_default(size=font.size - 1)
    draw.text(((width - r - l) // 2, (height - b - t) // 2), name, font=font, fill=255)
    if colors is None:
        return bytes(0xF0 | (v >> 4) if v else 0 for v in mask.tobytes())
    return bytes(colors[v >= 128] for v in mask.tobytes())


def badge(name):
    # CI4 badges use a colored background with the same white letter and shadow
    # palette entries as the original crew artwork.
    ink = texture_text(name[0].upper(), 16, 12, (0, 2))
    pixels = bytearray(256)
    for i, value in enumerate(ink):
        if value:
            pos = i + 32
            pixels[pos + 17] = 3
            pixels[pos] = 2
    return bytes(a << 4 | b for a, b in zip(pixels[::2], pixels[1::2]))


def color_for(pilot, hue):
    rgb = COLORS[PILOTS.index(pilot)]
    h, s, v = colorsys.rgb_to_hsv(*(value / 255 for value in rgb))
    return bytes(round(255 * value) for value in colorsys.hsv_to_rgb((h + hue / 4) % 1, s, v))


def install_namecards(rom, defaults, segment, record):
    """Personalize the bitmap labels used by mission status, title and Versus."""
    for stem, offset, width, height, fmt, (caption,) in CARDS:
        name = caption.split()[0].lower()
        if name not in defaults:
            continue
        colors = None
        if fmt == 'CI8':
            _, entries = manifest(stem)
            field = next(entry for entry in entries.values() if
                         int(entry.get('offset', '0'), 16) & 0xffffff == offset)
            palette_at = segment(stem) + (int(field['tlut'], 16) & 0xffffff)
            palette = struct.unpack_from('>18H', rom, palette_at)
            opaque = [i for i, color in enumerate(palette) if color & 1]
            colors = (next(i for i, color in enumerate(palette) if not color & 1),
                      max(opaque, key=lambda i: sum((palette[i] >> s) & 31 for s in (11, 6, 1))))
        record(defaults.index(name), segment(stem) + offset, width * height,
               lambda pilot, hue: texture_text(pilot.upper(), width, height, colors))


def prepare_identity(rom, resources, report=None):
    """Return the base image and per-slot ROM-to-ROM copy ranges for personalization.

    Source banks are immutable across selections, including in a re-opened download.
    All selectable destinations are outside the CIC checksum range.
    """
    target = bytearray(rom)
    rows = list(struct.iter_unpack('>4I', rom[TABLE:TABLE + 64 * 16]))
    segments = {}
    for stem in ('ast_common', 'ast_vs_menu', 'ast_map', 'ast_title', 'ast_text', 'ast_radio',
                 'ast_ending_expert', 'ast_option'):
        virtual, entries = manifest(stem)
        (start, end, compressed), = [row[1:] for row in rows if row[0] == virtual]
        if compressed or not 0x101000 <= start < end <= len(rom):
            raise ValueError('Expected uncompressed cartridge roster segment ' + stem)
        segments[stem] = (start, end, {int(f['offset'], 16) & 0xFFFFFF: f for f in entries.values() if 'offset' in f})

    cursor = (max(max(row[2] for row in rows), len(rom.rstrip(b'\0'))) + 15) & ~15
    written = {}

    def store(data):
        nonlocal cursor
        if data not in written:
            end = cursor + len(data)
            if end > len(target):
                if end > 0x2000000:
                    raise ValueError('Cartridge roster exceeds 32 MiB')
                target.extend(bytes(0x2000000 - len(target)))
            target[cursor:end] = data
            written[data] = cursor
            cursor = end
        return written[data]

    def at(stem, offset, size):
        start, end, _ = segments[stem]
        if offset < 0 or start + offset + size > end:
            raise ValueError(f'Roster destination exceeds {stem} at {offset:#x}')
        return start + offset

    slots = [[], [], [], []]

    def record(slot, address, size, payload):
        if not 0x101000 <= address <= len(rom) - size:
            raise ValueError(f'Invalid mutable cartridge roster range {address:#x}')
        sources = {}
        for name in PILOTS:
            variants = []
            for hue in range(4):
                data = payload(name, hue)
                if len(data) != size:
                    raise ValueError(f'Invalid {name} payload length for {address:#x}')
                variants.append(store(data))
                if name == DEFAULT[slot] and hue == 0:
                    target[address:address + size] = data
            sources[name] = variants
        slots[slot].append(dict(offset=address, size=size, sources=sources))

    @lru_cache(None)
    def portrait(name, hue, kind):
        resource = resources[f'roster/{name}/v{hue}/{kind}']
        width, height = SURFACES[kind]
        size = width * height * 2
        if len(resource) != 80 + size or struct.unpack_from('<4I', resource, 64) != (2, width, height, size):
            raise ValueError(f'Invalid {kind} texture for {name}')
        pixels = resource[80:]
        if hue == 0 and kind in ('portrait', 'portrait-open') and name in ('wolf', 'pigma', 'leon', 'andrew'):
            # Keep stock frames as immutable copies from the player's own cartridge.
            source = rom.find(pixels, 0x101000, 0xC00000)
            if source < 0:
                raise ValueError(f'Expected original {name} radio frame in cartridge')
            written[pixels] = source
        return pixels

    def group_portrait(slot, kind, segment, texture, image_width, x, y):
        width, height = SURFACES[kind]
        row_bytes, stride = width * 2, image_width * 2
        if not 0 <= x <= image_width - width or y < 0:
            raise ValueError(f'Invalid {kind} portrait coordinates')
        offset = at(segment, texture + y * stride + x * 2, (height - 1) * stride + row_bytes)
        # Retain the composed art for the exact lineup it depicts.
        original = b''.join(rom[row:row + row_bytes] for row in range(offset, offset + height * stride, stride))
        sources = {name: [store(portrait(name, hue, kind)) for hue in range(4)] for name in PILOTS}
        slots[slot].append(dict(offset=offset, size=row_bytes * height, rowBytes=row_bytes, stride=stride,
                                sources=sources, defaultSource=store(original), defaultSourcePilots=ART_PILOTS))

    radio = segments['ast_radio'][0]
    if (rom[radio + 0x10CC:radio + 0x10D9] != b'WOLF\0PANTHER\0'
            or rom[radio + 0x616A:radio + 0x6184] != bytes.fromhex('0000 0036 0032 0045 000c 0023 0036 0040 003f 004c 0001 0000 0000')
            or struct.unpack_from('>I', rom, radio + 0xCDF0)[0] != RADIO_BASE):
        raise ValueError('Unexpected US 1.1 radio label and retired message layout')

    # Retail's four speaker branches and versus score table address these names
    # separately. Point both at 8-byte cells in two already retired message tails.
    for slot, (instruction, register, old, table_index) in enumerate((
            (0x8BA68, 11, RADIO_BASE + 0x10CC, 0), (0x8BA98, 12, RADIO_BASE + 0x10D1, 3),
            (0x8BAF8, 14, 0x800D7744, 1), (0x8BAC8, 13, 0x800D773C, 2))):
        address = RADIO_BASE + LABELS[slot]
        def load_pair(value):
            return (0x3C000000 | register << 16 | ((value + 0x8000) >> 16),
                    0x24000000 | register << 21 | register << 16 | (value & 0xFFFF))
        if struct.unpack_from('>II', target, instruction) != load_pair(old):
            raise ValueError('Unexpected cartridge speaker label instructions')
        table = 0xD5880 + table_index * 4
        old_table = (old if slot < 2 else (0x800D9264 if slot == 2 else 0x800D926C))
        if struct.unpack_from('>I', target, table)[0] != old_table:
            raise ValueError('Unexpected versus label table')
        struct.pack_into('>II', target, instruction, *load_pair(address))
        struct.pack_into('>I', target, table, address)
        record(STORY_ROLE.index(slot), radio + LABELS[slot], 8, lambda name, hue: name.upper().encode().ljust(8, b'\0'))

    for slot, role in enumerate(STORY_ROLE):
        for stem, offset in [('ast_common', COMMON[role]), ('ast_vs_menu', VERSUS[role])] + (
                [('ast_common', 0x6F20)] if slot == 0 else []):
            for index, kind in enumerate(('portrait', 'portrait-open')):
                record(slot, at(stem, offset + index * FRAME, FRAME), FRAME,
                       lambda name, hue: portrait(name, hue, kind))
        if slot:
            record(slot, at('ast_map', STATUS[role], 1568), 1568,
                   lambda name, hue: portrait(name, hue, 'status'))
        else:
            for kind, offset in (('briefing', 0x44820), ('briefing-mouth', 0x46CD0)):
                w, h = SURFACES[kind]
                record(slot, at('ast_map', offset, w * h * 2), w * h * 2,
                       lambda name, hue: portrait(name, hue, kind))

        group_portrait(slot, 'prologue', 'ast_map', 0x3CC80, 96, role * 24, 0)
        group_portrait(slot, 'expert', 'ast_ending_expert', 0, 316, role * 79, 80)
        group_portrait(slot, 'invoice', 'ast_option', 0xE170, 188, (0, 16, 128, 144)[role], 13)
        if slot == 0:
            group_portrait(slot, 'signature', 'ast_option', 0xE170, 188, 10, 31)

    install_namecards(rom, ART_PILOTS, lambda stem: segments[stem][0], record)

    for slot, entry in enumerate(MARK_SLOT):
        pointer, = struct.unpack_from('>I', rom, MARK_TABLE_OFFSET + entry * 4)
        stream = commands(rom, at('ast_common', pointer & 0xFFFFFF, 8))
        textures = {op: addr & 0xFFFFFF for op, addr in stream if op in (0xFD100000, 0xFD500000)}
        tex, pal = textures[0xFD500000], textures[0xFD100000]
        record(slot, at('ast_common', tex, 128), 128, lambda name, hue: badge(name))
        def badge_color(name, hue):
            r, g, b = color_for(name, hue)
            return struct.pack('>H', (r >> 3) << 11 | (g >> 3) << 6 | (b >> 3) << 1 | 1)
        record(slot, at('ast_common', pal, 2), 2, badge_color)

    symbols = (report or {}).get('campaign_symbols', {})
    if 'Coop_ApplyPilotPreset' in symbols:
        def module_offset(key):
            address = symbols[key] - report['campaign_ram']
            if not 0 <= address < report['campaign_image_bytes']:
                raise ValueError('Invalid cartridge co-op symbol ' + key)
            return report['campaign_rom'] + address
        apply = module_offset('Coop_ApplyPilotPreset')
        ids = module_offset('gCoopPilotIds')
        colors = module_offset('gCoopPilotColors')
        preset = module_offset('gCoopPilotPreset')
        # In the v1 ABI this routine rebuilds the colors and badge indices from
        # four fixed pilots. Customized images load the baked arrays with the
        # resident module itself. The menu/mission hooks can reuse them directly.
        if (rom[preset:preset + 8] != b'CPIL\0\0\0\1' or rom[ids:ids + 4] != bytes(range(4))
                or rom[colors:colors + 12] != bytes.fromhex('ff1e005a5aff00dca0ffdc00')
                or struct.unpack_from('>I', rom, apply + 4)[0] != 0x3c024350):
            raise ValueError('Unexpected cartridge co-op pilot ABI')
        if rom[preset+8:preset+12] != bytes(report['pilot_preset']['ids']):
            raise ValueError('Co-op ROM and preset defaults disagree')
        target[preset+8:preset+12] = bytes(range(4))
        struct.pack_into('>II', target, apply, 0x03E00008, 0)
        # The cached co-op module looks up the glyph by pilot ID. Personalized
        # cartridges install their own glyph at each physical player's entry.
        marker_table = module_offset('crewSlot.0')
        symbol = symbols['crewSlot.0']
        marker = struct.pack('>5I', 0x005E1021, 0x90420000, 0x3C030000 | (symbol + 0x8000) >> 16,
                             0x24630000 | (symbol & 0xFFFF), 0x00021080)
        pos = rom.find(marker, report['campaign_rom'], marker_table)
        if (pos < 0 or rom.find(marker, pos + len(marker), marker_table) != -1
                or struct.unpack_from('>4I', rom, marker_table) != (0, 3, 2, 1)):
            raise ValueError('Unexpected co-op teammate marker lookup')
        struct.pack_into('>I', target, pos + 4, 0x03C01025)  # move v0,s8 (physical slot)
        struct.pack_into('>4I', target, marker_table, *MARK_SLOT)
        for slot in range(4):
            record(slot, ids + slot, 1, lambda name, hue: bytes([DEFAULT.index(name) if name in DEFAULT else PILOTS.index(name)]))
            record(slot, colors + slot * 3, 3, color_for)

    # The message parser returns the role of the name in the authored script.
    role_slots = [STORY_ROLE.index(role) for role in range(4)]
    install_dialogue(target, radio, [slots[s] for s in role_slots], store, [DEFAULT[s] for s in role_slots])
    struct.pack_into('>II', target, 0x10, *calculate_crcs(target))
    return target, slots
