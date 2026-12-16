import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]


class CliTests(unittest.TestCase):
    def test_native_rematch_keeps_original_recording_and_tutorial_blip_route(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary)
            subprocess.run([sys.executable, str(ROOT / 'tools/voice_blips.py'), 'build',
                            '--game-set', 'starwolf64', '--targets', 'native', '--output', str(output)],
                           cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
            release = output / json.loads((output / 'latest.json').read_text())['directory']
            events = json.loads((release / 'catalog.json').read_text())['events']
            line = next(event for event in events if event['id'] == 2110)
            speech, = [note for note in line['notes'] if note['instrument'] < 124]
            metadata = json.loads((ROOT / 'audio_data/metadata.json').read_text())
            font = metadata['soundfonts'][line['font_id']]['resource']
            offset = 68 + 8 * speech['instrument']
            with zipfile.ZipFile(ROOT / 'sf64.o2r') as base, \
                    zipfile.ZipFile(release / 'zz-voice-blips-starwolf64.o2r') as mod:
                self.assertEqual(mod.read(font)[offset:offset+8], base.read(font)[offset:offset+8])
                self.assertNotIn(speech['sample'], mod.namelist())
                marker = mod.read('audio/voice_blips')[68:]
                self.assertEqual(marker[:4], b'BLP1')
                count, = struct.unpack_from('<I', marker, 8)
                entries = marker[-count * struct.calcsize('<HH'):]
                alternate = dict(struct.iter_unpack('<HH', entries))[2110]
                self.assertTrue(24000 <= alternate < 25000)

    def test_inventory_preserves_the_current_playable_release(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary)
            previous = b'{"directory":"previous-release","report":"report.json","artifacts":{}}\n'
            (output / 'latest.json').write_bytes(previous)
            result = subprocess.run([sys.executable, str(ROOT / 'tools/voice_blips.py'), 'inventory',
                '--game-set', 'starfox64', '--output', str(output)], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((output / 'latest.json').read_bytes(), previous)
            inventory = json.loads((output / 'inventory.json').read_text())
            report = json.loads((output / inventory['directory'] / 'report.json').read_text())
            self.assertEqual(report['status_counts']['voiced'], 725)


if __name__ == '__main__':
    unittest.main()
