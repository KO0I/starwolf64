"""Paint the Aquas submarine and replace its sail crest in both game formats."""
import struct

from build_wolfen import TABLE, manifest
from comptool import calculate_crcs
from landmaster_assets import segment
from starwolf_insignia import starwolf_insignia

STEM = 'ast_blue_marine'
ARROW = 'D_blue_marine_3002180'
PLATES = ('D_blue_marine_3001980', ARROW, 'D_blue_marine_3002980')
INSTRUMENT = 'D_blue_marine_3001980'
UNDERSIDE = 'D_blue_marine_3003980'
SAIL = 'D_blue_marine_3004980'
SAIL_VERTICES = 'ast_blue_marine_seg3_vtx_1790'
SAIL_VERTEX_START = 0x1790
SAIL_VERTEX_COUNT = 11
NAVY = (2, 4, 13)
LIFE_TLUT = 'aBlueMarineLifeIconTLUT'
LIFE_TLUT_START = 0x80
LIFE_BLUE = 0x003F
LIFE_YELLOW = 0xFFC1


def livery(name, payload, *, pink_arrow=True):
    if name == SAIL:
        # The stock decal reaches the clamped right edge. Continue the clean
        # left edge across each row to retain the seam beneath the new crest.
        row_bytes = 64 * 2
        payload = b''.join(payload[row:row + 2] * 64 for row in range(0, len(payload), row_bytes))
    pixels = []
    for (pixel,) in struct.iter_unpack('>H', payload):
        r, g, b = pixel >> 11, (pixel >> 6) & 31, (pixel >> 1) & 31
        if name == INSTRUMENT:
            r, g, b = 31 - r, 31 - g, 31 - b
        elif name == UNDERSIDE:
            r, g, b = 2 * b, (3 * b + 1) // 2, r // 2
        elif name == ARROW and pink_arrow and g > max(r, b):
            # Preserve arrow shading while mapping every green shade to hot pink.
            luminance = (r + 2 * g + b + 2) // 4
            r, g, b = min(31, luminance + 9), max(0, luminance // 4), min(31, luminance + 12)
        elif r >= g >= b and r >= 14:
            # Keep paint off the dark fittings and blue inset.
            light = (r + 2 * g + 1) // 3
            r = min(31, (4 * light + 1) // 3)
            g = min(30, (11 * light + 5) // 10)
            b = max(0, (light - 17) // 2)
        pixels.append(r << 11 | g << 6 | b << 1 | (pixel & 1))
    painted = struct.pack(f'>{len(pixels)}H', *pixels)
    if name == SAIL:
        # The same texture is mapped onto both sides of the sail.
        return starwolf_insignia(painted, 64, (15, 2), (34, 28), color=NAVY)
    return painted


def enlarge_crest(vertices, endian):
    enlarged = bytearray(vertices)
    if len(enlarged) != SAIL_VERTEX_COUNT * 16:
        raise ValueError('Unexpected Aquas sail vertex count')
    # Slide the two UV axes 5/6 of the way from the crest's center to each
    # vertex. The same texture then covers 6/5 as much of the sail on both sides.
    for offset in range(8, len(enlarged), 16):
        u, v = struct.unpack_from(endian + 'hh', vertices, offset)
        u = 32 * 32 + round((u - 32 * 32) * 5 / 6)
        v = 16 * 32 + round((v - 16 * 32) * 5 / 6)
        struct.pack_into(endian + 'hh', enlarged, offset, u, v)
    return enlarged


def texture_ranges(fields):
    for name in (*PLATES, UNDERSIDE, SAIL):
        field = fields[name]
        offset = int(field['offset'], 16) & 0xFFFFFF
        size = 2 * int(field['width']) * int(field['height'])
        yield name, offset, offset + size


def yellow_life_tlut(payload):
    if len(payload) != 16:
        raise ValueError('Unexpected Blue Marine life icon palette size')
    colors = list(struct.unpack('>8H', payload))
    if colors[0] != 0xFFC0 or colors[4] not in (LIFE_BLUE, LIFE_YELLOW):
        raise ValueError('Unexpected Blue Marine life icon palette')
    colors[4] = LIFE_YELLOW
    return struct.pack('>8H', *colors)


def install(builder):
    from wolf_portraits import load_portrait_segment

    load_portrait_segment(builder, STEM)
    data = builder.segments[STEM]
    for name, start, end in texture_ranges(manifest(STEM)[1]):
        path = f'{STEM}/{name}'
        original = builder.base.read(path)
        if original[80:] != data[start:end]:
            raise ValueError(f'Unexpected base texture: {path}')
        painted = livery(name, original[80:])
        builder.resources[path] = original[:80] + painted
        data[start:end] = painted

    path = f'{STEM}/{LIFE_TLUT}'
    original = builder.base.read(path)
    first, last = LIFE_TLUT_START, LIFE_TLUT_START + 16
    if original[80:] != data[first:last]:
        raise ValueError(f'Unexpected base palette: {path}')
    painted = yellow_life_tlut(original[80:])
    builder.resources[path] = original[:80] + painted
    data[first:last] = painted

    path = f'{STEM}/{SAIL_VERTICES}'
    original = builder.base.read(path)
    if struct.unpack_from('<I', original, 64)[0] != SAIL_VERTEX_COUNT:
        raise ValueError(f'Unexpected base vertices: {path}')
    end = SAIL_VERTEX_START + SAIL_VERTEX_COUNT * 16
    builder.resources[path] = original[:68] + enlarge_crest(original[68:], '<')
    data[SAIL_VERTEX_START:end] = enlarge_crest(data[SAIL_VERTEX_START:end], '>')


def patch_rom(rom, source, *, limit=None):
    """Refresh the submarine in a cartridge built from an older asset ROM."""
    virtual, fields = manifest(STEM)
    _, _, _, stock = segment(source, virtual)
    entry, start, compressed, data = segment(rom, virtual)
    changed = False
    for name, first, last in texture_ranges(fields):
        original = stock[first:last]
        painted = livery(name, original)
        if data[first:last] == painted:
            continue
        old_arrow = name == ARROW and data[first:last] == livery(name, original, pink_arrow=False)
        if data[first:last] != original and not old_arrow:
            raise ValueError(f'Unexpected cartridge submarine texture: {name}')
        data[first:last] = painted
        changed = True
    first, last = LIFE_TLUT_START, LIFE_TLUT_START + 16
    original = stock[first:last]
    painted = yellow_life_tlut(original)
    if data[first:last] != painted:
        if data[first:last] != original:
            raise ValueError('Unexpected cartridge Blue Marine life icon palette')
        data[first:last] = painted
        changed = True
    end = SAIL_VERTEX_START + SAIL_VERTEX_COUNT * 16
    original = stock[SAIL_VERTEX_START:end]
    enlarged = enlarge_crest(original, '>')
    if data[SAIL_VERTEX_START:end] != enlarged:
        if data[SAIL_VERTEX_START:end] != original:
            raise ValueError('Unexpected cartridge Aquas sail vertices')
        data[SAIL_VERTEX_START:end] = enlarged
        changed = True
    if not changed:
        return rom
    target = bytearray(rom)
    if compressed:
        # Store the bank uncompressed so the browser ROM delta can rebuild it
        # from the retail ROM and apply only the changed texture pixels.
        limit = len(target) if limit is None else limit
        last_dma = max(row[2] for row in struct.iter_unpack('>4I', target[TABLE:TABLE + 64 * 16]))
        start = (max(last_dma, len(target[:limit].rstrip(b'\0'))) + 15) & ~15
        end = start + len(data)
        if end > limit:
            raise ValueError('No cartridge space for the Aquas submarine texture bank')
        struct.pack_into('>4I', target, entry, virtual, start, end, 0)
    target[start:start + len(data)] = data
    struct.pack_into('>II', target, 0x10, *calculate_crcs(target))
    return target
