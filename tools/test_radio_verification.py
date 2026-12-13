import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from radio_verification import NATIVE_CASES, ROM_CASES, validate_report


class RadioCoverageTests(unittest.TestCase):
    def report(self, surface):
        result = dict(check='radio-colors', surface=surface, campaign='reverse',
                      ram_writes=True, controller_inputs_only=False)
        if surface == 'rom':
            result['rom_sha256'] = 'artifact'
            result['cases'] = [dict(label=label, speaker=speaker, state=state, game=2,
                                    color=color, pixels={color: 100})
                               for label, (speaker, state, color) in ROM_CASES.items()]
        else:
            result['executable_sha256'] = 'artifact'
            result['speaker_frames_and_static'] = 192
            result.update({label: dict(color=color, **{color + '_pixels': 501})
                           for label, color in NATIVE_CASES.items()})
        return result

    def test_rom_requires_speaking_and_static_rendered_cases(self):
        report = self.report('rom')
        self.assertEqual(len(validate_report(report, 'rom', 'artifact')), 4)
        for mutate in (lambda r: r['cases'].pop(),
                       lambda r: r['cases'][0]['pixels'].update(red=0),
                       lambda r: r['cases'][0].update(state=8),
                       lambda r: r.update(controller_inputs_only=True)):
            changed = copy.deepcopy(report)
            mutate(changed)
            with self.assertRaises(ValueError):
                validate_report(changed, 'rom', 'artifact')

    def test_native_requires_full_matrix_and_rendered_custom_dialogue(self):
        report = self.report('native')
        self.assertIn('speaker_frames_and_static', validate_report(report, 'native', 'artifact'))
        report['speaker_frames_and_static'] = 160
        with self.assertRaises(ValueError):
            validate_report(report, 'native', 'artifact')
        report = self.report('native')
        report['titania-fox-dialogue']['blue_pixels'] = 0
        with self.assertRaises(ValueError):
            validate_report(report, 'native', 'artifact')

    def test_report_cannot_claim_a_different_artifact_or_surface(self):
        with self.assertRaises(ValueError):
            validate_report(self.report('rom'), 'rom', 'different')
        with self.assertRaises(ValueError):
            validate_report(self.report('native'), 'rom', 'artifact')


if __name__ == '__main__':
    unittest.main()
