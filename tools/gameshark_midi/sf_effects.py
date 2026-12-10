"""Stock Star Fox 64 USA revision 1 effects.

The screen shade uses the game's current fade color and can be superseded by
level fades. Camera shake decays only while gameplay updates are running.

https://github.com/sonicdcer/sf64/blob/main/linker_scripts/us/rev1/symbol_addrs_engine.txt
https://github.com/sonicdcer/sf64/blob/main/src/engine/fox_game.c
https://github.com/sonicdcer/sf64/blob/main/src/engine/fox_play.c
"""

import struct
from performance import Effect


TITLE = 'Star Fox 64 (USA) revision 1'
GAME_ID = 'starfox64-us-rev1'
ROM_CRC = bytes.fromhex('BA780BA00F21DB34')
REGION_REVISION = b'\x45\x01'
CHECKS = ()


def _screen_shade(level, original):
    # Leave the game's own transition alone if a fade is already active.
    if original != b'\x00\x00\x00\x00':
        return original
    return struct.pack('>i', (level * 96 + 126) // 127)


def _camera_shake(level, original):
    return struct.pack('>i', (level * 25 + 126) // 127)


EFFECTS = {
    'screen-shade': Effect(
        'Shade the screen with the current fade color',
        0x80178340, 4, True, _screen_shade, b'\x00\x00\x00\x00'),
    'camera-shake': Effect(
        'Shake the camera during gameplay',
        0x80178480, 4, False, _camera_shake, b'\x00\x00\x00\x00'),
}

DEFAULT_BINDINGS = {
    'screen-shade': {'kind': 'cc', 'channel': 1, 'number': 1},
    'camera-shake': {'kind': 'note', 'channel': 1, 'number': 36},
    'reset': {'kind': 'note', 'channel': 1, 'number': 48},
}
