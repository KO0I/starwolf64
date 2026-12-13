"""Personalize the crew references in an already-encoded Story message."""
import re

from wolf_dialogue import ALPHABET


PILOT_NAMES = ('Wolf', 'Panther', 'Krystal', 'Kami', 'Leon', 'Andrew', 'Pigma', 'Bill', 'Katt', 'Vitzy')
# Match the ship and team first, even across an authored line break.
REFERENCES = re.compile(r"\b(?:(?:Star|Great)\s+Wolf|Wolf\s+O'Donnell|Wolf|Panther|Krystal|Kami)\b")
CONTROL = 0xE000
GLYPHS = {i + 24: c for i, c in enumerate(ALPHABET)} | {1: '\n', 12: ' ', 13: '\u2002', 14: '\u2003'}
ENCODE = {c: i for i, c in GLYPHS.items()}


def wrap_long_lines(text, width):
    """Keep authored breaks, moving a trailing word onto the next row when needed."""
    lines = text.split('\n')
    row = 0
    while row < len(lines):
        line = lines[row]
        display = 0
        split = None
        for i, char in enumerate(line):
            if char.isspace():
                split = i
            if ord(char) < CONTROL:
                display += 1
            if display > width and split:
                lines[row] = line[:split]
                overflow = line[split + 1:]
                if row + 1 < len(lines) and lines[row + 1] and ord(lines[row + 1][0]) < CONTROL:
                    lines[row + 1] = overflow + ' ' + lines[row + 1]
                else:
                    lines.insert(row + 1, overflow)
                break
        row += 1
    return '\n'.join(lines)


def message_variants(message_id, codes):
    """Return the crew slot and terminated per-pilot variants, or None for an unchanged message."""
    codes = tuple(codes)
    if not codes or codes[-1] != 0 or 0 in codes[:-1]:
        raise ValueError(f'Unterminated or truncated dialogue message {message_id}')
    text = ''.join(GLYPHS.get(code, chr(CONTROL + code)) for code in codes[:-1])
    names = [m for m in REFERENCES.finditer(text) if m[0].split()[0] not in ('Star', 'Great')]
    if not names:
        return None
    slots = {PILOT_NAMES.index(m[0].split()[0]) for m in names}
    if len(slots) != 1:
        raise ValueError(f'Message {message_id} references multiple crew slots')
    slot, = slots
    variants = []
    for pilot in PILOT_NAMES:
        if pilot == PILOT_NAMES[slot]:
            variants.append(codes)
            continue
        parts = []
        start = 0
        for match in names:
            parts.extend((text[start:match.start()], pilot))
            start = match.end()
        changed = wrap_long_lines(''.join(parts) + text[start:], 36 if message_id == 1 else 20)
        variants.append(tuple(ENCODE.get(c, ord(c) - CONTROL) for c in changed) + (0,))
    return slot, variants
