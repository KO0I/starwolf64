"""Read MIDI 1 note and controller events printed by ALSA aseqdump."""

from collections import namedtuple
import re


MidiEvent = namedtuple('MidiEvent', 'kind channel number value')
_NOTE = re.compile(r'\s*\d+:\d+\s+Note (on|off)\s+(\d{1,2}), note (\d{1,3})'
                   r'(?:, velocity (\d{1,3}))?\s*\Z')
_CC = re.compile(r'\s*\d+:\d+\s+Control change\s+(\d{1,2}), '
                 r'controller (\d{1,3}), value (\d{1,3})\s*\Z')
_STOP = re.compile(r'\s*\d+:\d+\s+(?:Stop|Reset|Port unsubscribed\s+\d+:\d+ -> \d+:\d+)\s*\Z')


def parse_line(line):
    match = _NOTE.match(line)
    if match:
        direction, channel, number, value = match.groups()
        if direction == 'on' and value is None:
            return None
        value = int(value or 0)
        kind = 'note_on' if direction == 'on' and value else 'note_off'
    else:
        match = _CC.match(line)
        if not match:
            return MidiEvent('stop', 0, 0, 0) if _STOP.match(line) else None
        channel, number, value = match.groups()
        kind = 'cc'
    channel, number, value = int(channel), int(number), int(value)
    if channel < 16 and number < 128 and value < 128:
        return MidiEvent(kind, channel + 1, number, value)
    return None
