"""Apply the Landmaster livery to its Story and Versus RGBA16 materials."""
import struct

from build_wolfen import TABLE, manifest, mio0
from comptool import calculate_crcs

# Only the hull, hatches and turret plates are painted. The two models have
# separate UV maps; the Versus fighter replacements no longer use these plates.
ARMOR = {
    'ast_landmaster': ('D_landmaster_3001680', 'D_landmaster_3001E80',
                       'D_landmaster_3003680', 'D_landmaster_3004CA8'),
    'ast_versus': ('D_versus_300DE80', 'D_versus_300E080'),
}
BLUE = {'ast_landmaster': 'D_landmaster_30054A8', 'ast_versus': 'D_versus_300E880'}


def paint(payload, blue):
    out = bytearray()
    for (pixel,) in struct.iter_unpack('>H', payload):
        r, g, b = pixel >> 11, (pixel >> 6) & 31, (pixel >> 1) & 31
        if blue:
            if b > r and b >= g:
                # Lift the red highlight to compensate for losing the blue panel's green midtones.
                r, g, b = min(31, b + (b - r + 1) // 2), (2 * r + g + 1) // 3, r
        elif not (g > r and b > r) and r - g <= 6 and g - b <= 10:
            # Bronze-grey armor uses a warm baked light. Keep the value shading,
            # with a muted violet cast. Leave the red emblem, lens and gold stripe intact.
            light = (3 * r + 6 * g + b + 5) // 10
            r, g, b = ((light * shade + 50) // 100 for shade in (73, 66, 79))
        out.extend(struct.pack('>H', (r << 11) | (g << 6) | (b << 1) | (pixel & 1)))
    return bytes(out)


def native_resources(read):
    assets = {}
    for stem, armor in ARMOR.items():
        for name in (*armor, BLUE[stem]):
            path = f'{stem}/{name}'
            original = read(path)
            assets[path] = original[:80] + paint(original[80:], name == BLUE[stem])
    return assets


def install(builder):
    from wolf_portraits import load_portrait_segment

    for path, asset in native_resources(builder.base.read).items():
        stem, name = path.split('/')
        load_portrait_segment(builder, stem)
        _, fields = manifest(stem)
        offset = int(fields[name]['offset'], 16) & 0xFFFFFF
        builder.segments[stem][offset:offset + len(asset) - 80] = asset[80:]
        builder.resources[path] = asset


def segment(rom, virtual):
    for entry in range(TABLE, TABLE + 64 * 16, 16):
        address, start, end, compressed = struct.unpack_from('>4I', rom, entry)
        if address == virtual:
            if not 0 <= start < end <= len(rom):
                raise ValueError('Invalid Landmaster DMA range')
            raw = rom[start:end]
            return entry, start, compressed, bytearray(mio0(raw) if compressed else raw)
    raise ValueError('Missing Landmaster DMA segment')


def patch_rom(rom, source):
    """Update cached campaign ROMs as well as freshly built ones, before adding the roster banks."""
    target = bytearray(rom)
    for stem, armor in ARMOR.items():
        virtual, fields = manifest(stem)
        _, _, _, stock = segment(source, virtual)
        entry, start, compressed, data = segment(target, virtual)
        changed = False
        for name in (*armor, BLUE[stem]):
            field = fields[name]
            offset = int(field['offset'], 16) & 0xFFFFFF
            end = offset + 2 * int(field['width']) * int(field['height'])
            original = stock[offset:end]
            updated = paint(original, name == BLUE[stem])
            if data[offset:end] == updated:
                continue
            if data[offset:end] != original:
                raise ValueError(f'Unexpected Landmaster texture at {stem}/{name}')
            data[offset:end] = updated
            changed = True
        if not changed:
            continue
        if compressed:
            # The original Story bank is MIO0. Reuse the exporter's uncompressed
            # DMA format so the public delta can reconstruct it from the player's ROM.
            last_dma = max(row[2] for row in struct.iter_unpack('>4I', target[TABLE:TABLE + 64 * 16]))
            start = (max(last_dma, len(target.rstrip(b'\0'))) + 15) & ~15
            end = start + len(data)
            if end > len(target):
                if end > 0x2000000:
                    raise ValueError('No room for the Landmaster texture segment')
                target.extend(bytes(0x2000000 - len(target)))
            struct.pack_into('>4I', target, entry, virtual, start, end, 0)
        target[start:start + len(data)] = data
    if target != rom:
        struct.pack_into('>II', target, 0x10, *calculate_crcs(target))
    return target
