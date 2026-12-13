"""MIDI routing, one-shot effects, and restoration of held game data."""

import binascii
from collections import namedtuple, OrderedDict
import time


Effect = namedtuple('Effect', 'description address size momentary encode demo')
Held = namedtuple('Held', 'original sent before_failure')


def hex_bytes(data):
    return binascii.hexlify(data).decode('ascii')


def binding_table(profile, bindings):
    if not isinstance(bindings, dict) or not bindings:
        raise ValueError('The map needs at least one binding')
    controls = {}
    for name, source in bindings.items():
        if name != 'reset' and name not in profile.EFFECTS:
            raise ValueError('Unknown effect {0} for {1}'.format(name, profile.GAME_ID))
        if not isinstance(source, dict) or set(source) != {'kind', 'number', 'channel'}:
            raise ValueError('{0} needs kind, channel and number'.format(name))
        kind, channel, number = source['kind'], source['channel'], source['number']
        if kind not in ('cc', 'note'):
            raise ValueError('Choose note or cc for {0}'.format(name))
        if type(channel) is not int or not 1 <= channel <= 16:
            raise ValueError('{0} needs a MIDI channel from 1 to 16'.format(name))
        if type(number) is not int or not 0 <= number <= 127:
            raise ValueError('{0} needs a MIDI number from 0 to 127'.format(name))
        if kind == 'cc' and number >= 120:
            raise ValueError('CC 120 through 127 are MIDI channel-mode messages')
        key = (kind, channel, number)
        if key in controls:
            raise ValueError('{0} and {1} use the same control'.format(controls[key], name))
        controls[key] = name
    return controls


class Preview:
    def __init__(self, profile):
        self.blocks = {effect.address: effect.demo for effect in profile.EFFECTS.values()}
        self.blocks.update(profile.CHECKS)

    def read(self, address, size):
        data = self.blocks[address]
        if len(data) != size:
            raise ValueError('Unexpected preview read size')
        return data

    def write(self, address, data):
        self.blocks[address] = data


class Performance:
    def __init__(self, profile, controls, device, cc_hz, log):
        self.profile = profile
        self.controls = controls
        self.channels = {channel for _, channel, _ in controls}
        self.device = device
        self.log = log
        self.held = {}
        self.pending = OrderedDict()
        self.switches_down = set()
        self.interval = 1.0 / cc_hz
        self.next_cc = 0.0

    def scene_ready(self):
        return all(self.device.read(address, len(expected)) == expected
                   for address, expected in self.profile.CHECKS)

    def send(self, name, level):
        effect = self.profile.EFFECTS[name]
        if not level and name not in self.held:
            return
        if not self.scene_ready():
            self.held.pop(name, None)
            self.log('Skipped {0}. Enter a playable level.'.format(name))
            return
        if not level:
            held = self.held[name]
            current = self.device.read(effect.address, effect.size)
            partial = held.before_failure is not None and all(
                byte in (old, new) for byte, old, new in zip(current, held.before_failure, held.sent))
            if current == held.sent or partial:
                self.held[name] = Held(held.original, held.original, current)
                self.device.write(effect.address, held.original)
                self.log('Restore {0} @ {1:08X}  {2}'.format(
                    name, effect.address, hex_bytes(held.original)))
            elif current != held.original:
                self.log('Released {0}. The game changed these bytes.'.format(name))
            del self.held[name]
            return
        original = None
        if effect.momentary:
            previous = self.device.read(effect.address, effect.size)
            held = self.held.get(name)
            if held and held.sent == previous:
                original = held.original
            else:
                self.held.pop(name, None)
                original = previous
        data = effect.encode(level, original)
        if effect.momentary:
            if data == previous:
                return
            self.held[name] = Held(original, data, previous)
        self.device.write(effect.address, data)
        if effect.momentary:
            self.held[name] = Held(original, data, None)
        self.log('{0} {1:3d} @ {2:08X}  {3}'.format(name, level, effect.address, hex_bytes(data)))

    def reset(self):
        self.pending.clear()
        self.switches_down.clear()
        errors = []
        for name in sorted(self.held):
            try:
                self.send(name, 0)
            except (OSError, RuntimeError, ValueError) as error:
                errors.append('{0}: {1}'.format(name, error))
        if errors:
            raise RuntimeError('Could not restore ' + ', '.join(errors))

    def event(self, event):
        if event.kind == 'stop':
            self.reset()
            return
        if event.kind == 'cc' and event.number in (120, 123):
            if event.channel in self.channels:
                self.reset()
            return
        kind = 'cc' if event.kind == 'cc' else 'note'
        name = self.controls.get((kind, event.channel, event.number))
        if name is None:
            return
        trigger = name == 'reset' or not self.profile.EFFECTS[name].momentary
        if kind == 'cc' and trigger:
            if event.value < 64:
                self.switches_down.discard(name)
                return
            if name in self.switches_down:
                return
            if name == 'reset':
                self.reset()
            else:
                self.send(name, event.value)
            self.switches_down.add(name)
            return
        if name == 'reset':
            if event.kind == 'note_on':
                self.reset()
        elif kind == 'cc' and event.value:
            self.pending[name] = event.value
        else:
            self.pending.pop(name, None)
            self.send(name, 0 if event.kind == 'note_off' else event.value)

    def wait_time(self):
        if self.pending:
            return max(0, self.next_cc - time.monotonic())
        return None

    def flush_cc(self):
        if self.pending:
            name, level = self.pending.popitem(last=False)
            self.send(name, level)
            self.next_cc = time.monotonic() + self.interval
