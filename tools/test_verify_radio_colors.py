import contextlib
import fcntl
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_radio_colors as verify
import worktree_status as status

FIXTURE = '''
import hashlib, json, os, pathlib, subprocess, sys, time
root, artifact, output, mode = map(pathlib.Path, sys.argv[1:])
mode = str(mode)
if mode == 'timeout':
    child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])
    (root / 'child.pid').write_text(str(child.pid))
    time.sleep(60)
if mode == 'running':
    (root / 'ready').write_text(str(os.getpid()))
    time.sleep(60)
if mode == 'source':
    (root / 'input.txt').write_text('changed')
if mode == 'artifact':
    artifact.write_text('changed')
if mode == 'nonzero':
    sys.exit(3)
if mode == 'missing':
    sys.exit(0)
if mode == 'invalid':
    (output / 'verification.json').write_text('not json')
    sys.exit(0)
report = {'check': 'radio-colors', 'surface': 'rom', 'campaign': 'reverse',
          'rom_sha256': hashlib.sha256(artifact.read_bytes()).hexdigest(),
          'ram_writes': True, 'controller_inputs_only': False,
          'cases': [{'label': label, 'speaker': speaker, 'state': state, 'game': 2, 'color': color, 'pixels': {color: 101}}
                    for label, speaker, state, color in [('wolf-static-red', 0, 2, 'red'),
                      ('cornerian-static-blue', 80, 2, 'blue'), ('wolf-speaking-red', 0, 8, 'red'),
                      ('cornerian-speaking-blue', 80, 8, 'blue')]]}
(output / 'verification.json').write_text(json.dumps(report))
'''


class VerificationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name)
        self.repo = base / 'repo'
        self.repo.mkdir()
        self.git('init', '-b', 'main')
        self.git('config', 'user.email', 'test@example.org')
        self.git('config', 'user.name', 'Test')
        (self.repo / 'input.txt').write_text('source')
        self.git('add', 'input.txt')
        self.git('commit', '-m', 'initial')
        self.root = base / 'worktree'
        self.git('worktree', 'add', '-b', 'target', str(self.root))
        (self.root / 'build').mkdir()
        (self.root / 'build/game.z64').write_text('rom')
        self.producer = base / 'producer'
        for name in ('tools/verify_radio_colors.py', 'tools/worktree_status.py', 'tools/radio_verification.py', 'tools/check_radio_colors_rom.mjs', 'browser/crew-chatter.mjs'):
            path = self.producer / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(name)
        self.fixture = base / 'checker.py'
        self.fixture.write_text(FIXTURE)
        self.target = {'name': 'target', 'branch': 'target', 'checks': ['radio-colors'],
                       'radio_verification': {'surface': 'rom', 'campaign': 'reverse', 'artifact': 'build/game.z64'}}
        self.checks = [{'id': 'radio-colors', 'inputs': ['input.txt'], 'reports': []}]
        self.patch = mock.patch.object(verify, 'ROOT', self.producer)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def git(self, *args):
        return subprocess.run(['git', '-C', str(self.repo), *args], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def run_check(self, mode='pass', timeout=5):
        def command(surface, root, artifact, native_build, output):
            return [sys.executable, str(self.fixture), str(root), str(root / artifact), str(output), mode]
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return verify.run(self.root, self.target, self.checks, 'rom', 'build/game.z64', None, timeout, command)

    def receipt(self):
        return json.loads((self.root / 'build/worktree-status/radio-colors.json').read_text())

    def test_pass_and_reader_detects_producer_change(self):
        self.assertEqual(self.run_check(), 0)
        receipt = self.receipt()
        self.assertEqual(receipt['result'], 'pass')
        self.assertEqual(receipt['source'], receipt['source_after'])
        self.assertEqual(receipt['artifacts'], receipt['artifacts_after'])
        self.assertEqual(receipt['producer'], receipt['producer_after'])
        self.assertTrue((self.root / receipt['report']['path']).is_file())
        self.assertTrue((self.root / receipt['checker_report']['path']).is_file())
        with mock.patch.object(status, '__file__', str(self.producer / 'tools/worktree_status.py')):
            evidence = status.evidence(self.root, self.target, self.checks[0], self.checks, [])
            self.assertEqual(evidence['state'], 'recorded-pass')
            (self.producer / 'tools/check_radio_colors_rom.mjs').write_text('changed')
            evidence = status.evidence(self.root, self.target, self.checks[0], self.checks, [])
            self.assertEqual(evidence['state'], 'stale')

    def test_failures_supersede_prior_pass_and_old_report(self):
        self.assertEqual(self.run_check(), 0)
        old = self.receipt()['checker_report']['path']
        for mode in ('nonzero', 'missing', 'invalid', 'source', 'artifact'):
            with self.subTest(mode=mode):
                (self.root / 'input.txt').write_text('source')
                (self.root / 'build/game.z64').write_text('rom')
                self.assertEqual(self.run_check(mode), 1)
                receipt = self.receipt()
                self.assertEqual(receipt['result'], 'fail')
                self.assertTrue(receipt['reason'])
                self.assertNotEqual((receipt['checker_report'] or {}).get('path'), old)
                self.assertTrue((self.root / receipt['report']['path']).is_file())

    def test_timeout_kills_child(self):
        self.assertEqual(self.run_check('timeout', .4), 1)
        self.assertIn('timed out', self.receipt()['reason'])
        pid = int((self.root / 'child.pid').read_text())
        for _ in range(40):
            try:
                state = Path(f'/proc/{pid}/stat').read_text().split()[2]
            except FileNotFoundError:
                break
            if state == 'Z':
                break
            time.sleep(.05)
        else:
            self.fail('checker child survived timeout')

    def test_lock_contention_preserves_receipt(self):
        self.assertEqual(self.run_check(), 0)
        before = self.receipt()
        lock = self.root / 'build/worktree-status/radio-colors.lock'
        with lock.open('a') as stream:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.assertEqual(self.run_check(), 1)
        self.assertEqual(self.receipt(), before)

    def test_running_receipt_supersedes_pass_after_kill(self):
        self.assertEqual(self.run_check(), 0)
        script = '''import sys\nsys.path.insert(0, sys.argv[1])\nimport verify_radio_colors as v\nfrom pathlib import Path\nv.ROOT=Path(sys.argv[2])\ntarget={"name":"target","branch":"target","checks":["radio-colors"]}\nchecks=[{"id":"radio-colors","inputs":["input.txt"],"reports":[]}]\ndef command(surface,root,artifact,native_build,output):\n return [sys.executable,sys.argv[3],str(root),str(root/artifact),str(output),"running"]\nv.run(Path(sys.argv[4]),target,checks,"rom","build/game.z64",None,30,command)\n'''
        proc = subprocess.Popen([sys.executable, '-B', '-c', script, str(Path(verify.__file__).parent), str(self.producer), str(self.fixture), str(self.root)])
        try:
            for _ in range(100):
                if (self.root / 'ready').exists():
                    break
                time.sleep(.05)
            else:
                self.fail('checker did not start')
            self.assertEqual(self.receipt()['result'], 'running')
            os.kill(proc.pid, signal.SIGKILL)
            proc.wait(timeout=5)
            self.assertEqual(self.receipt()['result'], 'running')
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            ready = self.root / 'ready'
            if ready.exists():
                try:
                    os.killpg(int(ready.read_text()), signal.SIGKILL)
                except ProcessLookupError:
                    pass

    def test_sigterm_records_failure_and_stops_checker(self):
        script = """import sys
sys.path.insert(0, sys.argv[1])
import verify_radio_colors as v
from pathlib import Path
v.ROOT=Path(sys.argv[2])
target={"name":"target","branch":"target","checks":["radio-colors"]}
checks=[{"id":"radio-colors","inputs":["input.txt"],"reports":[]}]
def command(surface,root,artifact,native_build,output):
 return [sys.executable,sys.argv[3],str(root),str(root/artifact),str(output),"running"]
v.run(Path(sys.argv[4]),target,checks,"rom","build/game.z64",None,30,command)
"""
        proc = subprocess.Popen([sys.executable, '-B', '-c', script, str(Path(verify.__file__).parent),
                                 str(self.producer), str(self.fixture), str(self.root)],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            for _ in range(100):
                if (self.root / 'ready').exists():
                    break
                time.sleep(.05)
            else:
                self.fail('checker did not start')
            pid = int((self.root / 'ready').read_text())
            proc.send_signal(signal.SIGTERM)
            proc.communicate(timeout=5)
            self.assertEqual(self.receipt()['result'], 'fail')
            self.assertIn('interrupted', self.receipt()['reason'])
            with self.assertRaises(ProcessLookupError):
                os.kill(pid, 0)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()

    def test_cli_resolves_worktree_and_records_preflight_failure(self):
        config = {'version': 1, 'integration_branch': 'main', 'targets': [self.target],
                  'checks': self.checks, 'shared_fixes': []}
        registry = Path(self.temp.name) / 'registry.json'
        registry.write_text(json.dumps(config))
        (self.root / 'build/game.z64').unlink()
        cli = Path(verify.__file__).with_name('worktree-verify')
        result = subprocess.run([str(cli), '--repo', str(self.repo), '--registry', str(registry),
                                 '--target', 'target'], capture_output=True, text=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(self.receipt()['result'], 'fail')
        self.assertIn('missing file', self.receipt()['reason'])
        bad = subprocess.run([str(cli), '--repo', str(self.repo), '--registry', str(registry),
                              '--target', 'target', '--artifact', '../outside'], capture_output=True, text=True)
        self.assertEqual(bad.returncode, 2)
        self.assertEqual(self.receipt()['result'], 'fail')

    def test_native_manifest_covers_runtime_inputs(self):
        build = self.root / 'build/native'
        (build / 'mods').mkdir(parents=True)
        for name in ('sf64.o2r', 'starship.o2r', 'gamecontrollerdb.txt', 'default.sav', 'starship.cfg.json', 'mods/custom.o2r'):
            (build / name).write_text(name)
        before = verify.artifact_manifest(self.root, 'build/game.z64', 'native', 'build/native')
        self.assertEqual(len(before), 7)
        (build / 'mods/new.o2r').write_text('new')
        self.assertNotEqual(before, verify.artifact_manifest(self.root, 'build/game.z64', 'native', 'build/native'))
        (build / 'default.sav').unlink()
        with self.assertRaisesRegex(ValueError, 'missing file'):
            verify.artifact_manifest(self.root, 'build/game.z64', 'native', 'build/native')

    def test_rejects_escaping_paths(self):
        for path in ('../outside', '/tmp/outside'):
            with self.subTest(path=path), self.assertRaises(ValueError):
                verify.safe_path(self.root, path)
        (self.root / 'escape').symlink_to(self.producer, target_is_directory=True)
        with self.assertRaises(ValueError):
            verify.safe_path(self.root, 'escape/tools/worktree_status.py')


if __name__ == '__main__':
    unittest.main()
