#!/usr/bin/env python3
"""Map an ALSA MIDI source to Nintendo 64 visual effects."""

import argparse
import contextlib
import fcntl
import json
import math
import os
import select
import signal
import subprocess
import sys
import tempfile
import time

import dk_effects
import effects
import sf_effects
from midi_input import MidiEvent, parse_line
from performance import Performance, Preview, binding_table, hex_bytes
from shark import GameShark


PROFILES = {p.GAME_ID: p for p in (effects, dk_effects, sf_effects)}


def say(message):
    print(message, flush=True)


def load_map(path, game, create=False):
    use_file = path and (not create or os.path.exists(path))
    if use_file:
        with open(path, encoding='utf-8') as handle:
            document = json.load(handle)
        if not isinstance(document, dict) or set(document) != {'game', 'bindings'}:
            raise ValueError('A map must have a game ID and a bindings object')
        if game and game != document['game']:
            raise ValueError('The map is for a different game than --game')
        game, bindings = document['game'], document['bindings']
    else:
        game = game or effects.GAME_ID
    if not isinstance(game, str) or game not in PROFILES:
        raise ValueError('Unknown game profile: {0}'.format(game))
    profile = PROFILES[game]
    return profile, bindings if use_file else dict(profile.DEFAULT_BINDINGS)


def describe(source):
    return 'ch {channel:2d}  {kind:4s} {number:3d}'.format(**source)


def show_map(profile, bindings):
    say(profile.TITLE)
    for name in sorted(set(profile.EFFECTS) | {'reset'}):
        source = describe(bindings[name]) if name in bindings else 'unassigned     '
        description = ('Restore held effects and discard queued knob changes'
                       if name == 'reset' else profile.EFFECTS[name].description)
        say('{0:15s}  {1:15s}  {2}'.format(source, name, description))


@contextlib.contextmanager
def midi_stream(args):
    if args.stdin:
        yield sys.stdin.buffer
        return
    command = ['aseqdump']
    if args.input:
        command += ['-p', args.input]
    else:
        print('Connect your sequencer to the ALSA destination aseqdump:0.', file=sys.stderr)
    process = subprocess.Popen(command, stdout=subprocess.PIPE, env=dict(os.environ, LC_ALL='C'))
    try:
        yield process.stdout
        if args.command == 'run' and process.wait() != 0:
            raise RuntimeError('aseqdump exited with status {0}'.format(process.returncode))
    finally:
        process.stdout.close()
        if process.poll() is None:
            process.terminate()
        process.wait()


def batches(stream, wait_time):
    # select() cannot see bytes prefetched by a Python buffered readline().
    pending = b''
    while True:
        if not select.select([stream], [], [], wait_time())[0]:
            yield ()
            continue
        data = os.read(stream.fileno(), 8192)
        lines = (pending + data).split(b'\n')
        pending = lines.pop() if data else b''
        yield [event for event in (parse_line(line.decode('ascii', 'replace'))
                                   for line in lines) if event is not None]
        if not data:
            return


def learn(args, profile):
    if args.effect != 'reset' and args.effect not in profile.EFFECTS:
        raise ValueError('Unknown effect. Use list to see the names for this game.')
    trigger = args.effect == 'reset' or not profile.EFFECTS[args.effect].momentary
    gesture = 'press a pad or a CC switch' if trigger else 'press a pad or turn a knob'
    say('For {0}, {1}.'.format(args.effect, gesture))
    with midi_stream(args) as stream:
        for batch in batches(stream, lambda: None):
            for event in batch:
                cc = event.kind == 'cc' and event.number < 120 and (not trigger or event.value >= 64)
                if event.kind == 'note_on' or cc:
                    source = dict(kind='cc' if event.kind == 'cc' else 'note',
                                  channel=event.channel, number=event.number)
                    save_control(args.map, profile, args.effect, source)
                    return
    raise ValueError('MIDI input ended before a matching control arrived')


def save_control(path, profile, name, source):
    directory = os.path.dirname(os.path.abspath(path))
    directory_fd = os.open(directory, os.O_RDONLY)
    temporary = None
    try:
        fcntl.flock(directory_fd, fcntl.LOCK_EX)
        _, bindings = load_map(path, profile.GAME_ID, create=True)
        binding_table(profile, bindings)
        old = bindings.get(name)
        displaced = next((key for key, value in bindings.items() if key != name and value == source), None)
        if displaced:
            if old is None:
                raise ValueError('That control already drives ' + displaced)
            bindings[displaced] = old
        bindings[name] = source
        binding_table(profile, bindings)
        with tempfile.NamedTemporaryFile(mode='w', dir=directory, delete=False) as handle:
            temporary = handle.name
            json.dump({'game': profile.GAME_ID, 'bindings': bindings}, handle, indent=2, sort_keys=True)
            handle.write('\n')
        os.replace(temporary, path)
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)
        os.close(directory_fd)
    say('Saved {0} on {1} to {2}'.format(name, describe(source), path))
    if displaced:
        say('Moved {0} to {1}'.format(displaced, describe(old)))


@contextlib.contextmanager
def output_device(args, profile):
    if args.output == 'preview':
        say('Preview using sample memory for ' + profile.TITLE)
        yield Preview(profile)
        return
    if args.output == 'ares':
        from ares_link import AresLink
        device = AresLink(args.ares_port, profile)
    else:
        device = GameShark(args.n64rd, args.port)
    try:
        header = device.read_header()
        if header[16:24] != profile.ROM_CRC or header[62:64] != profile.REGION_REVISION:
            raise ValueError('Cartridge CRC {0} or region/revision {1} does not match {2}'.format(
                hex_bytes(header[16:24]), hex_bytes(header[62:64]), profile.TITLE))
        say('Connected to ' + profile.TITLE)
        yield device
    finally:
        if args.output == 'ares':
            device.close()


def demo(profile, bindings):
    player = Performance(profile, binding_table(profile, bindings), Preview(profile), 8, say)
    say('Preview using sample memory for ' + profile.TITLE)
    for name in sorted(bindings):
        if name == 'reset':
            continue
        source = bindings[name]
        note = source['kind'] == 'note'
        for level in (96, 0):
            kind = ('note_on' if level else 'note_off') if note else 'cc'
            player.event(MidiEvent(kind, source['channel'], source['number'], level))
            player.flush_cc()
    player.reset()


def run(args, profile, controls):
    if not math.isfinite(args.cc_hz) or not 1 <= args.cc_hz <= 60:
        raise ValueError('--cc-hz must be from 1 to 60')
    with output_device(args, profile) as device:
        player = Performance(profile, controls, device, args.cc_hz, say)
        if not player.scene_ready():
            raise ValueError('The expected scene data is absent. Enter a playable level, then run again.')
        with midi_stream(args) as stream:
            try:
                for batch in batches(stream, player.wait_time):
                    for event in batch:
                        player.event(event)
                    if player.wait_time() == 0:
                        player.flush_cc()
                if args.stdin:
                    while player.pending:
                        time.sleep(player.wait_time())
                        player.flush_cc()
            finally:
                player.reset()


def options():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command')
    commands.add_parser('ports', help='list ALSA MIDI sources')
    probe = commands.add_parser('probe', help='identify the cartridge firmware at the GameShark menu')
    parsers = {}
    for name, help_text in [('list', 'list effects and MIDI assignments'),
                            ('demo', 'rehearse the bindings with sample MIDI and memory'),
                            ('learn', 'save the next pad or knob as an effect binding'),
                            ('run', 'receive MIDI from a controller or sequencer')]:
        sub = parsers[name] = commands.add_parser(name, help=help_text)
        sub.add_argument('--game', choices=sorted(PROFILES), help='game revision (default sm64-us)')
        sub.add_argument('--map', metavar='FILE', required=name == 'learn', help='saved JSON bindings')
    local_client = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'n64rd-midi')
    for sub in (probe, parsers['run']):
        sub.add_argument('--n64rd', default=local_client if os.path.isfile(local_client) else 'n64rd',
                         help='patched n64rd executable (default: local n64rd-midi, then n64rd on PATH)')
        sub.add_argument('--port', default='/dev/parport0', help='Linux ppdev device')
    for sub in (parsers['learn'], parsers['run']):
        inputs = sub.add_mutually_exclusive_group()
        inputs.add_argument('--input', metavar='CLIENT:PORT', help='ALSA MIDI source to subscribe to')
        inputs.add_argument('--stdin', action='store_true', help='read recorded aseqdump text from stdin')
    parsers['learn'].add_argument('effect', help='effect name from list')
    parsers['run'].add_argument('--output', choices=['preview', 'gameshark', 'ares'], default='preview')
    parsers['run'].add_argument('--ares-port', type=int, default=9123, help='local ares debug server port')
    parsers['run'].add_argument('--cc-hz', type=float, default=8, help='total knob updates per second (default 8)')
    return parser


def main():
    parser = options()
    args = parser.parse_args()
    if args.command is None:
        parser.print_help()
        return 0
    if args.command == 'ports':
        return subprocess.call(['aseqdump', '-l'])
    if args.command == 'probe':
        say(GameShark(args.n64rd, args.port).probe())
        return 0
    profile, bindings = load_map(args.map, args.game, create=args.command == 'learn')
    controls = binding_table(profile, bindings)
    if args.command == 'list':
        show_map(profile, bindings)
    elif args.command == 'demo':
        demo(profile, bindings)
    elif args.command == 'learn':
        learn(args, profile)
    else:
        run(args, profile, controls)
    return 0


def stop(signum, frame):
    raise KeyboardInterrupt


if __name__ == '__main__':
    signal.signal(signal.SIGTERM, stop)
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except (OSError, RuntimeError, ValueError) as error:
        print('gameshark-midi: {0}'.format(error), file=sys.stderr)
        sys.exit(1)
