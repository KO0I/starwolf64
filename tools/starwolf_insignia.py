"""Bake the supplied Star Wolf mark into an RGBA16 vehicle texture."""
from pathlib import Path
import struct

from PIL import Image


MARK = Path(__file__).resolve().parents[1] / 'assets/landmaster/starwolf-mark.jpg'


def insignia_mask(size, turn=False):
    with Image.open(MARK) as source:
        mask = source.convert('L').point(lambda value: 255 if value >= 128 else 0)
    mask = mask.crop(mask.getbbox())
    if turn:
        mask = mask.transpose(Image.Transpose.ROTATE_180)
    return mask.resize(size, Image.Resampling.LANCZOS)


def starwolf_insignia(payload, width, position, size, turn=False, *, color=(29, 28, 30)):
    mask = insignia_mask(size, turn)
    pixels = list(struct.unpack(f'>{len(payload) // 2}H', payload))
    for i, opacity in enumerate(mask.getdata()):
        row, col = divmod(i, mask.width)
        index = (position[1] + row) * width + position[0] + col
        pixel = pixels[index]
        r, g, b = pixel >> 11, (pixel >> 6) & 31, (pixel >> 1) & 31
        r, g, b = ((value * (255 - opacity) + light * opacity + 127) // 255
                   for value, light in zip((r, g, b), color))
        pixels[index] = (r << 11) | (g << 6) | (b << 1) | (pixel & 1)
    return struct.pack(f'>{len(pixels)}H', *pixels)
