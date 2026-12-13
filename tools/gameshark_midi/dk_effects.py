"""Single-frame viewport pulses for the original US Donkey Kong 64.

The vanilla renderer reads these bytes as inward pixel offsets, then clears
them and restores the viewport on the following frame. They affect viewport
zero and can overlap the game's own letterbox or transition effects.
Hardware and emulator playback have not yet been verified.

https://github.com/Unstripped/decomp_dk64/blob/e4e5d28ee4bc35e151a9dff85b943915ab148146/symbol_addrs.us.txt
https://github.com/Unstripped/decomp_dk64/blob/e4e5d28ee4bc35e151a9dff85b943915ab148146/src/global/450_main_loop.c
"""

from performance import Effect


TITLE = 'Donkey Kong 64 (USA)'
GAME_ID = 'dk64-us'
ROM_CRC = bytes.fromhex('EC58EABFAD7C7169')
REGION_REVISION = b'E\x00'
CHECKS = ()


def _shutter(level, original):
    return bytes([(level * 32 + 126) // 127])


EFFECTS = {
    'shutter-top': Effect(
        'Flash a black border at the top of player one\'s view',
        0x80744484, 1, False, _shutter, b'\x00'),
    'shutter-bottom': Effect(
        'Flash a black border at the bottom of player one\'s view',
        0x80744488, 1, False, _shutter, b'\x00'),
}

DEFAULT_BINDINGS = {
    'shutter-top': {'kind': 'note', 'channel': 1, 'number': 36},
    'shutter-bottom': {'kind': 'note', 'channel': 1, 'number': 38},
    'reset': {'kind': 'note', 'channel': 1, 'number': 48},
}
