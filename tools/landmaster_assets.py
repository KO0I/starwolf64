"""Apply the Landmaster livery to its Story and Versus RGBA16 materials."""
import struct

from build_wolfen import TABLE, manifest, mio0
from comptool import calculate_crcs
from landmaster_jets import VERSUS_SPRITE, legacy_green_sprite, patch_jet_colors, pink_sprite
from starwolf_insignia import starwolf_insignia

# Only the hull, hatches and turret plates are painted. The two models have
# separate UV maps; the Versus fighter replacements no longer use these plates.
ARMOR = {
    'ast_landmaster': ('D_landmaster_3001680', 'D_landmaster_3001E80',
                       'D_landmaster_3003680', 'D_landmaster_3004CA8'),
    'ast_versus': ('D_versus_300DE80', 'D_versus_300E080'),
}
BLUE = {'ast_landmaster': 'D_landmaster_30054A8', 'ast_versus': 'D_versus_300E880'}
INSIGNIA_PANEL = 'D_landmaster_3003680'
VERSUS_INSIGNIA_PANEL = 'D_versus_300E080'
VERSUS_INSIGNIA_UVS = {
    'ast_versus/ast_versus_seg3_vtx_10180': (0x10180, (512, 512, -1019), (496, 496, 0)),
    'ast_versus/ast_versus_seg3_vtx_1F208': (0x1F208, (511, 231, 505, 251, 511, -95, 251),
                                          (105, 52, 105, 57, 105, 18, 57)),
}
LIFE_PALETTE = 'aLandmasterLifeIconTLUT'


def remove_insignia(payload):
    # Extend the surrounding plate through the decal and its antialiased outline.
    # The two horizontal seam rows cross beneath it and continue at the left edge.
    width, height = 64, 32
    pixels = list(struct.unpack(f'>{width * height}H', payload))
    decal = [(i % width, i // width) for i, pixel in enumerate(pixels)
             if (pixel >> 11) - ((pixel >> 6) & 31) > 6]
    for y in range(height):
        xs = [x for x, row in decal if abs(y - row) <= 2]
        if xs:
            left, right = min(xs) - 2, max(xs) + 3
            surface = pixels[0]
            if y in (23, 24):
                left, right, surface = 16, 45, pixels[y * width + 6]
            for x in range(max(0, left), min(width, right)):
                i = y * width + x
                pixels[i] = (surface & 0xFFFE) | (pixels[i] & 1)
    return struct.pack(f'>{len(pixels)}H', *pixels)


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
            # with a muted violet cast. Keep the lens and gold stripe intact.
            light = (3 * r + 6 * g + b + 5) // 10
            r, g, b = ((light * shade + 50) // 100 for shade in (73, 66, 79))
        out.extend(struct.pack('>H', (r << 11) | (g << 6) | (b << 1) | (pixel & 1)))
    return bytes(out)


def plate_livery(name, original, blue):
    pixels = remove_insignia(original) if name == INSIGNIA_PANEL else original
    painted = paint(pixels, blue)
    if name == INSIGNIA_PANEL:
        return starwolf_insignia(painted, 64, (15, 1), (33, 22))
    if name == VERSUS_INSIGNIA_PANEL:
        # Reserve the first four rows of the shared plate for the cannon.
        upper = b''.join(painted[row * 32:(row + 1) * 32] for row in range(0, 16, 5))
        return starwolf_insignia(upper + painted[len(upper):], 16, (2, 5), (12, 10), turn=True)
    return painted


def fit_versus_insignia_uvs(data, offset, original, updated, endian):
    changed = False
    for i, (before, after) in enumerate(zip(original, updated, strict=True)):
        uv = offset + 16 * i + 10
        current, = struct.unpack_from(endian + 'h', data, uv)
        if current == after:
            continue
        if current != before:
            raise ValueError(f'Unexpected Versus Landmaster vertex at {uv:#x}')
        struct.pack_into(endian + 'h', data, uv, after)
        changed = True
    return changed


def red_life_palette(data):
    palette = list(struct.unpack('>8H', data))
    for i, pixel in enumerate(palette):
        red, green, blue = pixel >> 11, (pixel >> 6) & 31, (pixel >> 1) & 31
        if blue > max(red, green):
            palette[i] = (blue << 11) | (green << 6) | (red << 1) | (pixel & 1)
    return struct.pack('>8H', *palette)


def native_resources(read):
    assets = {}
    for stem, armor in ARMOR.items():
        for name in (*armor, BLUE[stem]):
            path = f'{stem}/{name}'
            original = read(path)
            assets[path] = original[:80] + plate_livery(name, original[80:], name == BLUE[stem])
    for path, (_, before, after) in VERSUS_INSIGNIA_UVS.items():
        vertices = bytearray(read(path))
        fit_versus_insignia_uvs(vertices, 68, before, after, '<')
        assets[path] = bytes(vertices)
    for path, recolor in ((f'ast_landmaster/{LIFE_PALETTE}', red_life_palette),
                          (f'ast_versus/{VERSUS_SPRITE}', pink_sprite)):
        original = read(path)
        assets[path] = original[:80] + recolor(original[80:])
    return assets


def install(builder):
    from wolf_portraits import load_portrait_segment

    for path, asset in native_resources(builder.base.read).items():
        stem, name = path.split('/')
        load_portrait_segment(builder, stem)
        if path in VERSUS_INSIGNIA_UVS:
            offset, before, after = VERSUS_INSIGNIA_UVS[path]
            fit_versus_insignia_uvs(builder.segments[stem], offset, before, after, '>')
        else:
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


def patch_rom(rom, source, *, hull_only=False):
    """Update cached campaign ROMs as well as freshly built ones, before adding the roster banks."""
    target = bytearray(rom)
    if not hull_only:
        patch_jet_colors(target)
    for stem, armor in ARMOR.items():
        virtual, fields = manifest(stem)
        _, _, _, stock = segment(source, virtual)
        entry, start, compressed, data = segment(target, virtual)
        changed = False
        if stem == 'ast_versus':
            for offset, before, after in VERSUS_INSIGNIA_UVS.values():
                changed |= fit_versus_insignia_uvs(data, offset, before, after, '>')
        for name in (*armor, BLUE[stem]):
            field = fields[name]
            offset = int(field['offset'], 16) & 0xFFFFFF
            end = offset + 2 * int(field['width']) * int(field['height'])
            original = stock[offset:end]
            current = data[offset:end]
            updated = plate_livery(name, original, name == BLUE[stem])
            if current == updated:
                continue
            allowed = (original, paint(original, name == BLUE[stem]))
            if name == INSIGNIA_PANEL:
                allowed += (paint(remove_insignia(original), False),)
            if current not in allowed:
                raise ValueError(f'Unexpected Landmaster texture at {stem}/{name}')
            data[offset:end] = updated
            changed = True
        if not hull_only:
            if stem == 'ast_landmaster':
                name, recolor = LIFE_PALETTE, red_life_palette
                size = 2 * int(fields[name]['colors'])
            else:
                name, recolor = VERSUS_SPRITE, pink_sprite
                size = 2 * int(fields[name]['width']) * int(fields[name]['height'])
            offset = int(fields[name]['offset'], 16) & 0xFFFFFF
            end = offset + size
            original = stock[offset:end]
            updated = recolor(original)
            if data[offset:end] != updated:
                allowed = (original, legacy_green_sprite(original)) if name == VERSUS_SPRITE else (original,)
                if data[offset:end] not in allowed:
                    raise ValueError(f'Unexpected Landmaster asset at {stem}/{name}')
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
