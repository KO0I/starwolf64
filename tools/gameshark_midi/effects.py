"""Data-only visual effects for the original US release of Super Mario 64.

Model: https://github.com/n64decomp/sm64/blob/master/actors/mario/model.inc.c
Camera: https://github.com/SM64-TAS-ABC/STROOP/blob/dev/STROOP/Config/CameraData.xml
Pulse: https://github.com/n64decomp/sm64/blob/master/src/game/camera.c
Music player: https://github.com/aglab2/hacktice/blob/master/src/binary.h
Tempo: https://github.com/n64decomp/sm64/blob/master/src/audio/seqplayer.c
"""

import colorsys
import struct
from performance import Effect


GAME_ID = 'sm64-us'
ROM_CRC = bytes.fromhex('635A2BFF8B022326')
REGION_REVISION = b'E\x00'
SEGMENT_SLOT = 0x8033B410
MODEL_BASE = 0x0007EC20
TITLE = 'Super Mario 64 (USA)'
CHECKS = [(SEGMENT_SLOT, struct.pack('>I', MODEL_BASE))]


def _light_color(level, original):
    """Replace only the ambient and diffuse RGB, preserving the padding."""
    if level == 0:
        return original
    red, green, blue = colorsys.hsv_to_rgb(level / 160.0, 1.0, 1.0)
    diffuse = [int(round(channel * 255)) for channel in (red, green, blue)]
    ambient = [channel // 2 for channel in diffuse]
    result = bytearray(original)
    for offset in (0, 4):
        result[offset:offset + 3] = bytes(ambient)
    for offset in (8, 12):
        result[offset:offset + 3] = bytes(diffuse)
    return bytes(result)


def _cap_stripe(level, original):
    """XOR a row of RGBA16 pixels without changing their alpha bits."""
    bits = (level * 15 + 126) // 127
    mask = ((1 << bits) - 1) << 1
    result = bytearray(original)
    for offset in range(0, len(result), 2):
        pixel = (result[offset] << 8) | result[offset + 1]
        pixel ^= mask
        result[offset] = pixel >> 8
        result[offset + 1] = pixel & 0xff
    return bytes(result)


def _fov_kick(level, original):
    return struct.pack('>fhhh', level * 256.0 / 127, 0, -32768, 48)


def _music_tempo(level, original):
    """Scale the captured tempo between half and double speed."""
    tempo = struct.unpack('>H', original)[0]
    if tempo == 0 or tempo > 14360:
        return original
    if level <= 64:
        multiplier = 0.5 + (level - 1) / 126.0
    else:
        multiplier = 1.0 + (level - 64) / 63.0
    return struct.pack('>H', min(14360, max(1, int(round(tempo * multiplier)))))


EFFECTS = {
    'cap-color': Effect(
        'Cycle Mario\'s cap and shirt color', 0x8007EC38, 16, True, _light_color,
        bytes.fromhex('7f0000007f000000ff000000ff000000')),
    'overalls-color': Effect(
        'Cycle Mario\'s overalls color', 0x8007EC20, 16, True, _light_color,
        bytes.fromhex('00007f0000007f000000ff000000ff00')),
    'cap-stripe': Effect(
        'Flash a stripe across Mario\'s cap emblem', 0x800808C0, 32, True,
        _cap_stripe, bytes.fromhex('ffff' * 16)),
    'fov-kick': Effect(
        'Pulse the camera field of view', 0x8033C5B0, 10, False, _fov_kick,
        struct.pack('>fhhh', 0.0, 0, -32768, 48)),
    'music-tempo': Effect(
        'Change level music tempo (game sequences can replace it)',
        0x80222622, 2, True, _music_tempo, struct.pack('>H', 120 * 48)),
}

DEFAULT_BINDINGS = {
    'cap-color': {'kind': 'cc', 'channel': 1, 'number': 1},
    'overalls-color': {'kind': 'cc', 'channel': 1, 'number': 2},
    'music-tempo': {'kind': 'cc', 'channel': 1, 'number': 3},
    'cap-stripe': {'kind': 'note', 'channel': 1, 'number': 38},
    'fov-kick': {'kind': 'note', 'channel': 1, 'number': 36},
    'reset': {'kind': 'note', 'channel': 1, 'number': 48},
}
