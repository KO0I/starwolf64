"""Exercise the real CLI against recorded ALSA events and a memory client."""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest


CLIENT = r'''
import binascii, json, os, sys
args = sys.argv[1:]
state = os.environ['TEST_SHARK_STATE']
with open(state) as source:
    memory = json.load(source)
record = {'args': args}
if args == ['-h']:
    print(os.environ.get('TEST_SHARK_VERSION', 'n64rd v0.2-midi1'))
    record['operation'] = 'help'
else:
    assert args[:2] == ['-p', '/dev/parallel test']
    assert args[2] == '-a'
    address = int(args[3], 0)
    if args[4] == '-w':
        assert len(args) == 6
        with open(args[5], 'rb') as source:
            data = source.read()
        assert 1 <= len(data) <= 32
        for offset, value in enumerate(data):
            memory[str(address + offset)] = value
        with open(state, 'w') as target:
            json.dump(memory, target)
        record.update(operation='write', address=address,
                      data=binascii.hexlify(data).decode('ascii'))
    else:
        assert len(args) == 7 and args[4] == '-l' and args[6].startswith('-d/')
        length = int(args[5], 0)
        assert address % 4 == 0 and length % 4 == 0
        data = bytes(memory.get(str(address + offset), 0) for offset in range(length))
        with open(args[6][2:], 'wb') as target:
            target.write(data)
        record['operation'] = 'read'
with open(os.environ['TEST_SHARK_LOG'], 'a') as log:
    log.write(json.dumps(record) + '\n')
'''


class MapperIntegration(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix='gameshark-cli-test-')
        self.addCleanup(self.directory.cleanup)
        self.state = os.path.join(self.directory.name, 'memory.json')
        self.log = os.path.join(self.directory.name, 'commands.jsonl')
        self.client = os.path.join(self.directory.name, 'n64rd test')
        with open(self.client, 'w') as target:
            target.write('#!' + sys.executable + '\n' + CLIENT)
        os.chmod(self.client, 0o700)
        self.environment = dict(os.environ, TEST_SHARK_STATE=self.state, TEST_SHARK_LOG=self.log)
        self.mapper = os.path.join(os.path.dirname(__file__), 'mapper.py')
        self.prepare('635a2bff8b022326')

    def prepare(self, crc):
        header = bytearray(64)
        header[:4], header[16:24], header[62:64] = bytes.fromhex('80371240'), bytes.fromhex(crc), b'E\x00'
        blocks = [(0xB0000000, header), (0x8033B410, bytes.fromhex('0007ec20')),
                  (0x8007EC38, bytes.fromhex('7f0000007f000000ff000000ff000000')),
                  (0x80222622, bytes.fromhex('1680')),
                  (0x800808C0, b'\xff' * 32)]
        memory = {str(address + offset): value for address, data in blocks
                  for offset, value in enumerate(data)}
        with open(self.state, 'w') as target:
            json.dump(memory, target)
        with open(self.log, 'w'):
            pass

    def start(self, arguments):
        process = subprocess.Popen([sys.executable, '-B', self.mapper] + arguments,
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, env=self.environment)
        def stop_unfinished():
            if process.poll() is None:
                process.kill()
                process.communicate()
        self.addCleanup(stop_unfinished)
        return process

    def finish(self, process, text, success=True):
        output, error = process.communicate(text.encode('ascii'), timeout=10)
        self.assertEqual(process.returncode == 0, success, (output, error))
        return output.decode('utf-8') + error.decode('utf-8')

    def run_arguments(self, *extra):
        return ['run', '--stdin', '--output', 'gameshark', '--n64rd', self.client,
                '--port', '/dev/parallel test'] + list(extra)

    def records(self):
        with open(self.log) as source:
            return [json.loads(line) for line in source]

    def writes(self):
        return [(entry['address'], entry['data']) for entry in self.records()
                if entry['operation'] == 'write']

    def wait_writes(self, count):
        deadline = time.monotonic() + 5
        while len(self.writes()) < count and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertEqual(len(self.writes()), count)

    def test_channels_coalescing_pad_release_and_eof_restore(self):
        text = ('Waiting for data.\n'
                '20:0 Control change 1, controller 1, value 127\n'
                '20:0 Control change 0, controller 1, value 20\n'
                '20:0 Control change 0, controller 1, value 80\n'
                '20:0 Control change 0, controller 1, value 80\n'
                '20:0 Note on 0, note 38, velocity 127\n'
                '20:0 Note off 0, note 38\n')
        self.finish(self.start(self.run_arguments()), text)
        self.assertEqual(self.writes(), [
            (0x800808C0, '0001' * 16), (0x800808C0, 'ffff' * 16),
            (0x8007EC38, '007f7f00007f7f0000ffff0000ffff00'),
            (0x8007EC38, '7f0000007f000000ff000000ff000000')])
        for entry in self.records():
            for argument in entry['args']:
                if argument.startswith('-d/'):
                    self.assertFalse(os.path.exists(argument[2:]))

    def test_zero_and_reset_restore_active_knob(self):
        for release in ('20:0 Control change 0, controller 1, value 0',
                        '20:0 Control change 0, controller 1, value 90\n'
                        '20:0 Note on 0, note 48, velocity 127'):
            self.prepare('635a2bff8b022326')
            process = self.start(self.run_arguments())
            process.stdin.write(b'20:0 Control change 0, controller 1, value 80\n')
            process.stdin.flush()
            self.wait_writes(1)
            process.stdin.write((release + '\n').encode('ascii'))
            process.stdin.flush()
            self.wait_writes(2)
            self.finish(process, '')
            self.assertEqual(len(self.writes()), 2)
            self.assertEqual(self.writes()[-1][1], '7f0000007f000000ff000000ff000000')

    def test_wrong_rom_and_unpatched_client_never_write(self):
        self.prepare('ec58eabfad7c7169')
        output = self.finish(self.start(self.run_arguments()), '20:0 Note on 0, note 36, velocity 127', False)
        self.assertIn('does not match', output)
        self.assertEqual(self.writes(), [])
        self.prepare('635a2bff8b022326')
        self.environment['TEST_SHARK_VERSION'] = 'n64rd v0.2'
        output = self.finish(self.start(self.run_arguments()), '', False)
        self.assertIn('n64rd-midi.patch', output)
        self.assertEqual([entry['operation'] for entry in self.records()], ['help'])

    def test_dk64_one_shots_and_wrong_cartridge(self):
        self.prepare('ec58eabfad7c7169')
        self.finish(self.start(self.run_arguments('--game', 'dk64-us')),
                    '20:0 Note on 0, note 36, velocity 127\n20:0 Note off 0, note 36\n'
                    '20:0 Note on 0, note 38, velocity 64')
        self.assertEqual(self.writes(), [(0x80744484, '20'), (0x80744488, '11')])
        self.prepare('635a2bff8b022326')
        self.finish(self.start(self.run_arguments('--game', 'dk64-us')), '', False)
        self.assertEqual(self.writes(), [])

    def test_learned_pad_map_replays(self):
        mapping = os.path.join(self.directory.name, 'bindings.json')
        self.finish(self.start(['learn', '--stdin', '--map', mapping, 'cap-stripe']),
                    '20:0 Note on 3, note 70, velocity 127')
        with open(mapping) as source:
            self.assertEqual(json.load(source)['bindings']['cap-stripe'],
                             dict(kind='note', channel=4, number=70))
        self.finish(self.start(self.run_arguments('--map', mapping)),
                    '20:0 Note on 0, note 70, velocity 127\n'
                    '20:0 Note on 3, note 70, velocity 127\n20:0 Note off 3, note 70')
        self.assertEqual(self.writes(), [(0x800808C0, '0001' * 16), (0x800808C0, 'ffff' * 16)])

    def test_new_song_tempo_survives_release(self):
        process = self.start(self.run_arguments())
        process.stdin.write(b'20:0 Control change 0, controller 3, value 127\n')
        process.stdin.flush()
        self.wait_writes(1)
        self.assertEqual(self.writes(), [(0x80222622, '2d00')])
        with open(self.state) as source:
            memory = json.load(source)
        memory[str(0x80222622)] = 0x12
        memory[str(0x80222623)] = 0xC0
        with open(self.state, 'w') as target:
            json.dump(memory, target)
        output = self.finish(process, '20:0 Stop\n')
        self.assertIn('The game changed these bytes', output)
        self.assertEqual(len(self.writes()), 1)

    def test_cc_footswitch_fires_once_per_press(self):
        mapping = os.path.join(self.directory.name, 'foot.json')
        cc = '20:0 Control change 0, controller 64, value {0}\n'
        self.finish(self.start(['learn', '--stdin', '--map', mapping, 'fov-kick']),
                    cc.format(0) + cc.format(127))
        events = ''.join(cc.format(value) for value in (127, 127, 90, 0, 127, 0))
        self.finish(self.start(self.run_arguments('--map', mapping)), events)
        self.assertEqual(self.writes(), [(0x8033C5B0, '43800000000080000030')] * 2)


if __name__ == '__main__':
    unittest.main()
