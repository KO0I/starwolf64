"""Build the website-selected pilot's radio, map, group and invoice portrait textures."""
from pathlib import Path
import struct

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

from allied_roster import ALLIES, RADIO, vitzy_frames
from crew_portraits import decode_rgba16, encode_rgba16, load_frames


PILOTS = ('wolf', 'panther', 'krystal', 'kami', 'leon', 'andrew', 'pigma') + ALLIES
# Each pair is the original normal encounter, then its talking frame in fox_radio.c.
STAR_WOLF_PORTRAITS = {
    'wolf': ('D_STAR_WOLF_F00B580', 'D_STAR_WOLF_F00C4A0'),
    'pigma': ('D_STAR_WOLF_F003C80', 'D_STAR_WOLF_F004BA0'),
    'leon': ('D_STAR_WOLF_F007900', 'D_STAR_WOLF_F008820'),
    'andrew': ('D_STAR_WOLF_F000000', 'D_STAR_WOLF_F000F20'),
}
PORTRAIT_FRAMES = (('closed', 'portrait'), ('talking', 'portrait-open'))
SURFACES = {
    'portrait': (44, 44), 'portrait-open': (44, 44), 'status': (28, 28),
    'briefing': (92, 51), 'briefing-mouth': (32, 34), 'prologue': (24, 52),
    'expert': (79, 160), 'invoice': (16, 16), 'signature': (150, 22),
}
PACK = Path(__file__).resolve().parents[1] / 'assets/extended_portraits/native'


def hue_pixels(pixels, amount):
    image = Image.fromarray(np.asarray(pixels, dtype=np.uint8), 'RGBA')
    hsv = np.array(image.convert('RGB').convert('HSV'))
    hsv[:, :, 0] = (hsv[:, :, 0].astype(int) + round(amount * 256)) % 256
    shifted = np.array(Image.fromarray(hsv, 'HSV').convert('RGB'))
    return np.dstack([shifted, np.asarray(image)[:, :, 3]])


def tint_portrait(resource, variant):
    if variant == 0:
        return resource
    face = decode_rgba16(resource[80:], 44, 44)
    tinted = Image.fromarray(hue_pixels(face, variant / 4), 'RGBA')
    return resource[:80] + encode_rgba16(tinted)


def scene_portrait(backdrop, face, side, y):
    card = backdrop.copy()
    x = (card.width - side) // 2
    ImageDraw.Draw(card).rectangle((x-1, y-1, x+side, y+side), outline='#a5aebe')
    card.paste(face.resize((side, side), Image.Resampling.LANCZOS), (x, y))
    return card


def portrait_resources(base):
    """Return the portrait resources only, independent of character model compilation."""
    resources = {}
    header = base.read('ast_common/aPeppyPortraitTex')[:80]
    supplied = load_frames()
    # Use the actual cockpit, evening sky, and space scene behind the crew.
    cockpit = decode_rgba16(base.read('ast_map/D_MAP_6044820')[80:], 92, 51)
    cockpit.paste(ImageOps.mirror(cockpit.crop((1, 1, 40, 50))).resize((51, 49)), (40, 1))
    wolf_closed = Image.open(PACK / 'wolf_briefing_closed.png').convert('RGBA')
    wolf_mouth = Image.open(PACK / 'wolf_briefing_mouth.png').convert('RGBA')
    original_group = decode_rgba16(base.read('ast_map/aMapPrologue7Tex')[80:], 96, 52)
    # A continuous sky tone across the four columns lets arbitrary pilots be
    # reordered without introducing seams in what is drawn as one picture.
    prologue = original_group.crop((80, 3, 94, 12)).resize((1, 52), Image.Resampling.BOX).resize(SURFACES['prologue'])
    original_award = decode_rgba16(base.read('ast_ending_expert/ending_expert_reward')[80:], 316, 240)
    expert = original_award.crop((0, 2, 28, 78)).resize((1, 160), Image.Resampling.BILINEAR).resize(SURFACES['expert'])
    invoice = Image.open(PACK / 'invoice_team.png').convert('RGBA')
    try:
        font = ImageFont.truetype('NotoSerif-Italic.ttf', 18)
    except OSError:
        font = ImageFont.load_default(size=18)
    for pilot in PILOTS:
        if pilot in STAR_WOLF_PORTRAITS:
            frames = [base.read('ast_star_wolf/' + path) for path in STAR_WOLF_PORTRAITS[pilot]]
        elif pilot in RADIO:
            frames = [base.read('ast_allies/' + path) for path in RADIO[pilot]]
        elif pilot == 'vitzy':
            frames = vitzy_frames(header)
        else:
            frames = [header + supplied[pilot, frame] for frame, _ in PORTRAIT_FRAMES]
        signature = invoice.crop((10, 31, 160, 53))
        if pilot != 'wolf':
            signature.paste('white', (0, 0, *signature.size))
            ImageDraw.Draw(signature).text((2, 0), pilot.title(), font=font, fill='#202020')
        for variant in range(4):
            prefix = f'roster/{pilot}/v{variant}/'
            closed, talking = [tint_portrait(resource, variant) for resource in frames]
            resources[prefix + 'portrait'] = closed
            resources[prefix + 'portrait-open'] = talking
            face = decode_rgba16(closed[80:], 44, 44)
            mouth = decode_rgba16(talking[80:], 44, 44)
            if pilot == 'wolf' and variant == 0:
                briefing, overlay = wolf_closed, wolf_mouth
            else:
                # The cartridge can animate only this 32x34 tile at (47, 0).
                # Fit the full face in the tile so every changed talking pixel draws.
                briefing = cockpit.copy()
                ImageDraw.Draw(briefing).rectangle((46, 0, 79, 33), outline='#a5aebe')
                briefing.paste(face.resize((32, 32), Image.Resampling.LANCZOS), (47, 1))
                overlay = briefing.crop((47, 0, 79, 34))
                overlay.paste(mouth.resize((32, 32), Image.Resampling.LANCZOS), (0, 1))
            panels = {
                'status': face.resize(SURFACES['status'], Image.Resampling.LANCZOS),
                'briefing': briefing, 'briefing-mouth': overlay,
                'prologue': scene_portrait(prologue, face, 22, 15),
                'expert': scene_portrait(expert, face, 75, 37),
                'invoice': face.resize(SURFACES['invoice'], Image.Resampling.LANCZOS),
                'signature': signature,
            }
            for kind, image in panels.items():
                data = encode_rgba16(image)
                resources[prefix + kind] = header[:64] + struct.pack('<4I', 2, *image.size, len(data)) + data
    return resources
