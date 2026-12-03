#!/usr/bin/env python3
"""Check the eye-bearing head texture and UV detail actually emitted for Kami."""
import argparse
from pathlib import Path
import struct
import zipfile

import numpy as np
from PIL import Image

from build_wolfen import Builder, ROOT, ROM_NAME, crc64
from site_characters import SiteCharacters


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'browser/runtime/kami-eyes')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ROOT / 'sf64.o2r') as base:
        builder = Builder((ROOT / ROM_NAME).read_bytes(), base)
        builder.build()
        reviewed = SiteCharacters(builder)
        reviewed.build()
        hashes = {crc64(path): path for path in builder.resources}
        heads = [('title', 'characters/kami/title/limb_19'),
                 ('on_foot', 'characters/kami/on_foot/limb_16'),
                 ('pilot', reviewed.heads['kami']['path'])]
        for variant, path in heads:
            data = builder.resources[path]
            position, texture, texture_path, palette, filtering, groups = 88, None, None, None, None, {}
            while position < len(data):
                command, argument = struct.unpack_from('<II', data, position)
                position += 8
                if command == 0xBA000C02:
                    filtering = argument
                if command >> 24 == 0xF0:
                    palette = texture
                if command >> 24 in (0x31, 0x36):
                    position += 8
                if command >> 24 in (0x20, 0x32):
                    hi, lo = struct.unpack_from('<II', data, position)
                    position += 8
                    resource = builder.resources[hashes[hi << 32 | lo]]
                    if command >> 24 == 0x20:
                        texture = resource
                        texture_path = hashes[hi << 32 | lo]
                    else:
                        count = struct.unpack_from('<I', resource, 64)[0]
                        points = [struct.unpack_from('<hh', resource, 68 + index * 16 + 8)
                                  for index in range(count)]
                        group = groups.setdefault(texture_path, {'texture': texture, 'coordinates': [],
                                                                 'palette': palette, 'filtering': filtering})
                        group['coordinates'].extend(points)
            assert texture is not None and groups, f'{variant}: head texture is absent'
            assert len(groups) >= 2, f'{variant}: eyes still share the low-detail whole-head texture'
            focused = [group for group in groups.values()
                       if struct.unpack_from('<III', group['texture'], 64) == (3, 64, 64)]
            assert len(focused) == 1, f'{variant}: focused face texture is ambiguous'
            horns = [group for group in groups.values()
                     if struct.unpack_from('<III', group['texture'], 64) == (3, 32, 128)]
            assert len(horns) == 2, f'{variant}: baked horn textures are missing'
            for horn_index, horn in enumerate(horns):
                kind, width, height, size = struct.unpack_from('<4I', horn['texture'], 64)
                assert size == 2048 and width * height == 4096, 'Horn texture exceeds CI4 texture memory'
                assert horn['palette'] is not None
                palette_colors = np.frombuffer(horn['palette'][80:112], '>u2').astype(np.uint16)
                packed_horn = np.frombuffer(horn['texture'][80:80 + size], np.uint8)
                horn_ids = np.stack([packed_horn >> 4, packed_horn & 15], axis=-1).reshape(height, width)
                horn_pixels = palette_colors[horn_ids]
                horn_rgb = np.stack([((horn_pixels >> shift) & 31) * 255 // 31 for shift in (11, 6, 1)], axis=-1)
                pink = ((horn_rgb[:, :, 0] > 180) & (horn_rgb[:, :, 1] < 140) &
                        (horn_rgb[:, :, 2] > 80) & (horn_rgb[:, :, 2] < horn_rgb[:, :, 0]))
                assert int(pink.sum()) >= 16, f'{variant}: baked pink horn band disappeared'
                Image.fromarray(horn_rgb.astype(np.uint8)).save(
                    args.output / f'{variant}-horn-{horn_index}-runtime.png')
                print(f'{variant}: horn {horn_index} retains {int(pink.sum())} pink texels in {width}x{height} CI4', flush=True)
            face = focused[0]
            texture, coordinates = face['texture'], face['coordinates']
            kind, width, height, size = struct.unpack_from('<4I', texture, 64)
            if kind == 3:
                assert face['palette'] is not None, f'{variant}: face palette was not loaded'
                assert size <= 2048, 'CI4 face exceeds the lower half of N64 texture memory'
                colors = np.frombuffer(face['palette'][80:112], '>u2').astype(np.uint16)
                packed = np.frombuffer(texture[80:80 + size], np.uint8)
                indices = np.stack([packed >> 4, packed & 15], axis=-1).reshape(height, width)
                pixels = colors[indices]
            else:
                assert kind == 2 and size <= 4096, 'Invalid RGBA16 face texture'
                pixels = np.frombuffer(texture[80:80 + size], '>u2').reshape(height, width).astype(np.uint16)
            rgba = np.stack([((pixels >> shift) & 31) * 255 // 31 for shift in (11, 6, 1)] +
                            [(pixels & 1) * 255], axis=-1).astype(np.uint8)
            Image.fromarray(rgba).save(args.output / f'{variant}-runtime-head.png')
            extent = np.ptp(np.array(coordinates), axis=0) / 32
            print(f'{variant}: face samples {extent[0]:.2f} x {extent[1]:.2f} texels in {width}x{height}', flush=True)
            assert extent[0] >= 56 and extent[1] >= 56, f'{variant}: eye detail is still reduced below 56 texels per axis'
            assert face['filtering'] == 0, f'{variant}: small eye features are blurred by texture filtering'
            # Keep the upper lashes outside these pupil windows.
            for name, low, high in [('left', .23, .27), ('right', .69, .73)]:
                pupil = rgba[round(.53 * height):round(.56 * height), round(low * width):round(high * width), :3]
                white = rgba[round(.58 * height):round(.62 * height), round(low * width):round(high * width), :3]
                pupil_light = np.median(pupil @ np.array([.2126, .7152, .0722]))
                white_light = np.median(white @ np.array([.2126, .7152, .0722]))
                print(f'{variant}: {name} pupil/white luminance {pupil_light:.1f}/{white_light:.1f}', flush=True)
                assert pupil_light < 155 and white_light > 185 and white_light - pupil_light > 55, (
                    f'{variant}: {name} pupil lost contrast against its eye white')
            for name, low, high in [('left', .09, .40), ('right', .57, .90)]:
                under_eye = rgba[round(.67 * height):round(.73 * height),
                                 round(low * width):round(high * width), :3]
                black_pixels = np.count_nonzero(under_eye.max(axis=2) < 40)
                assert black_pixels <= 4, f'{variant}: {name} lower lashes form a dark under-eye smear'
            for name, low, high in [('left', .35, .40), ('right', .57, .62)]:
                fang = rgba[round(.79 * height):round(.84 * height),
                            round(low * width):round(high * width), :3]
                assert np.any(fang.min(axis=2) > 170), f'{variant}: {name} fang disappeared'
            print(f'{variant}: light lower lashes and both white fangs survive texture quantization', flush=True)
    print('PASS: all three Kami heads retain their rounded-eye, light-lash and fanged-mouth texture detail within N64 texture memory')


if __name__ == '__main__':
    main()
