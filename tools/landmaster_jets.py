"""Landmaster lift jet colors in the two US Rev 1 render paths."""
import struct

from wolfen_exhaust_rom import patch_player_glow

# Display_LandmasterThrusters sets one environment color for both Story jets.
STORY_JET_COLOR = 0x539F8
RED, GREEN = 0x3C19FF00, 0x3C1900FF
VERSUS_SPRITE = 'D_versus_301B768'


def patch_jet_colors(rom):
    patch_player_glow(rom)
    color, alpha = struct.unpack_from('>II', rom, STORY_JET_COLOR)
    if color not in (RED, GREEN) or alpha != 0x373900C0:
        raise ValueError('Unexpected US Rev 1 Landmaster lift jet color instruction')
    struct.pack_into('>I', rom, STORY_JET_COLOR, GREEN)


def green_sprite(data):
    # Versus uses its own RGBA16 texture with red baked into the exhaust.
    # Swap red and green, preserving blue, the white core and the alpha mask.
    return b''.join(struct.pack('>H', ((pixel >> 11) << 6) | (((pixel >> 6) & 31) << 11) | (pixel & 63))
                    for (pixel,) in struct.iter_unpack('>H', data))
