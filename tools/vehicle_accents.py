"""Build duplicate crew paint from the shipped fighter and tank materials."""
import struct

import numpy as np
from PIL import Image

from build_wolfen import crc64
from crew_portraits import decode_rgba16, encode_rgba16
from roster_portraits import hue_pixels


# These UV plates carry the base paint. Some also contain neutral metal,
# trim, or lights. Ranges are in Pillow's 0..255 HSV hue units.
RED = (240, 20)
GREEN = (90, 120)
PINK = (210, 244)
PAINT = {
    'ast_star_wolf/D_STAR_WOLF_F012700': RED,
    'ast_landmaster/D_landmaster_30054A8': RED,
    'ast_versus/D_versus_300E880': RED,
    'ast_allies/D_D00C670': GREEN,
    'ast_allies/D_D00A3B8': RED,
    'ast_allies/D_D00AFB8': RED,
    'ships/vitzy_fighter/textures/ast_allies_D_D00C470': PINK,
    'ships/vitzy_fighter/textures/ast_allies_D_D00C670': PINK,
    'ships/vitzy_fighter/textures/ast_arwing_D_arwing_3010448': PINK,
}

PAINT.update({'wolfen_player/detail/' + path: colors for path, colors in list(PAINT.items())})

# Draw lists are ordered with children before parents. The intact Wolfen
# wings share vertices preloaded by the body while their hinges animate.
DRAW_LISTS = (
    'ast_arwing/aAwBodyDL', 'wolfen_player/right_attached_wing', 'wolfen_player/left_attached_wing',
    'ast_arwing/aAwRightWingDL', 'ast_arwing/aAwLeftWingDL',
    'ast_arwing/aAwRightWingBrokenDL', 'ast_arwing/aAwLeftWingBrokenDL',
    'ast_enmy_planet/D_ENMY_PLANET_40018A0', 'ast_enmy_space/D_ENMY_SPACE_4003BD0',
    'ast_enmy_space/D_ENMY_SPACE_4007870', 'ast_versus/D_versus_300EE80',
    'ast_versus/D_versus_3010A90', 'ast_versus/D_versus_3011470', 'ast_versus/D_versus_300D550',
    'ast_map/aMapArwingDL', 'ast_allies/aBillShipDL', 'ast_allies/aKattShipDL',
    'ships/vitzy_fighter/HullDL', 'ships/vitzy_fighter/BodyDL',
    'ships/vitzy_fighter/RightWingDL', 'ships/vitzy_fighter/LeftWingDL',
    'ships/vitzy_fighter/RightWingBrokenDL', 'ships/vitzy_fighter/LeftWingBrokenDL',
    'ast_landmaster/aLandmasterModelDL', 'ast_landmaster/aLandmasterCanonDL',
    'ast_versus/aVsLandmasterModelDL',
)


def tint_texture(path: str, payload: bytes, hue: int) -> bytes:
    """Rotate only the painted, visible RGBA5551 texels of this material."""
    if not hue or path not in PAINT:
        return payload
    pixels = decode_rgba16(payload, len(payload) // 2, 1)
    colors = np.asarray(pixels)
    hsv = np.asarray(pixels.convert('RGB').convert('HSV'))
    h, s = hsv[:, :, 0], hsv[:, :, 1]
    low, high = PAINT[path]
    painted = (h >= low) | (h <= high) if low > high else (h >= low) & (h <= high)
    painted &= (s > 40) & (colors[:, :, 3] != 0)
    shifted = np.where(painted[:, :, None], hue_pixels(colors, hue / 4), colors)
    return encode_rgba16(Image.fromarray(shifted))


def tint_vertices(path: str, payload: bytes, hue: int) -> bytes:
    """Distant Wolfen models use baked red vertex colors in either byte order."""
    if not hue or not path.startswith(('wolfen_player/lod_vtx_', 'wolfen_player/map_lod_vtx_')):
        return payload
    vertices = np.frombuffer(payload, dtype=np.uint8).reshape(-1, 16).copy()
    colors = vertices[:, 12:16]
    red = colors[:, 0] > colors[:, 1]
    colors[red] = hue_pixels(colors[None, :, :], hue / 4)[0, red, :]
    return vertices.tobytes()


def relink_display_list(resource, path, replacements):
    """Retain the original commands and swap their hash-linked paint sources."""
    linked = bytearray(resource)
    offset = 88
    while offset < len(linked):
        command, = struct.unpack_from('<I', linked, offset)
        offset += 8
        if command >> 24 not in (0x20, 0x31, 0x32):  # texture, display list, vertices
            continue
        hi, lo = struct.unpack_from('<II', linked, offset)
        new = replacements.get(hi << 32 | lo)
        if new is not None:
            struct.pack_into('<II', linked, offset, new >> 32, new & 0xFFFFFFFF)
        offset += 8
    if linked == resource:
        raise ValueError(f'No accent material reachable from {path}')
    marker = crc64(path)
    struct.pack_into('<II', linked, 80, marker >> 32, marker & 0xFFFFFFFF)
    return bytes(linked)


def install(builder):
    """Emit immutable per-hue draw lists, sharing all untinted game resources."""
    def read(path):
        return builder.resources[path] if path in builder.resources else builder.base.read(path)

    vertices = [p for p in builder.resources if p.startswith(('wolfen_player/lod_vtx_', 'wolfen_player/map_lod_vtx_'))]
    for hue in (1, 2, 3):
        prefix = f'vehicles/v{hue}/'
        replacements = {}
        for paths, header, tint in ((PAINT, 80, tint_texture), (vertices, 68, tint_vertices)):
            for path in paths:
                if path.startswith('wolfen_player/detail/') and path not in builder.resources:
                    continue
                source = read(path)
                payload = tint(path, source[header:], hue)
                if payload != source[header:]:
                    builder.resources[prefix + path] = source[:header] + payload
                    replacements[crc64(path)] = crc64(prefix + path)
        for path in DRAW_LISTS:
            builder.resources[prefix + path] = relink_display_list(read(path), prefix + path, replacements)
            replacements[crc64(path)] = crc64(prefix + path)
