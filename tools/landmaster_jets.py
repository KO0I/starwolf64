"""Landmaster lift jet colors in the two US Rev 1 render paths."""
import struct

from wolfen_exhaust_rom import patch_player_glow

# Display_LandmasterThrusters sets one environment color for both Story jets.
STORY_JET_COLOR = 0x539F8
STORY_JET_WORDS = (0x3C19FF50, 0x3739C0C0)
VERSUS_SPRITE = 'D_versus_301B768'


def patch_jet_colors(rom):
    words = struct.unpack_from('>II', rom, STORY_JET_COLOR)
    if words not in ((0x3C19FF00, 0x373900C0), (0x3C1900FF, 0x373900C0), STORY_JET_WORDS):
        raise ValueError('Unexpected US Rev 1 Landmaster lift jet color instructions')
    patch_player_glow(rom)
    struct.pack_into('>II', rom, STORY_JET_COLOR, *STORY_JET_WORDS)


def legacy_green_sprite(data):
    # Older cartridge builds swapped red and green in the stock texture.
    return b''.join(struct.pack('>H', ((pixel >> 11) << 6) | (((pixel >> 6) & 31) << 11) | (pixel & 63))
                    for (pixel,) in struct.iter_unpack('>H', data))


def pink_sprite(data):
    # Versus bakes the tint into the jet texture. Preserve the white core.
    pixels = []
    for (pixel,) in struct.iter_unpack('>H', data):
        r, g, b = pixel >> 11, (pixel >> 6) & 31, (pixel >> 1) & 31
        if r > max(g, b):
            g, b = max(g, (r + 1) // 3), max(b, (3 * r + 2) // 4)
        pixels.append(r << 11 | g << 6 | b << 1 | (pixel & 1))
    return struct.pack(f'>{len(pixels)}H', *pixels)


def refresh_prepared_jets(rom, source):
    from build_wolfen import manifest
    from landmaster_assets import segment

    virtual, fields = manifest('ast_versus')
    field = fields[VERSUS_SPRITE]
    offset = int(field['offset'], 16) & 0xFFFFFF
    end = offset + 2 * int(field['width']) * int(field['height'])
    _, start, compressed, data = segment(rom, virtual)
    original = segment(source, virtual)[3][offset:end]
    painted = pink_sprite(original)
    if compressed or data[offset:end] not in (original, legacy_green_sprite(original), painted):
        raise ValueError('Unexpected lift jet texture in the prepared cartridge')
    patch_jet_colors(rom)
    rom[start + offset:start + end] = painted
