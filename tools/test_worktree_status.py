import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).with_name('worktree-status')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class WorktreeStatusTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo = self.root / 'repo'
        self.repo.mkdir()
        self.git(self.repo, 'init', '-q', '-b', 'main')
        self.git(self.repo, 'config', 'user.name', 'Tester')
        self.git(self.repo, 'config', 'user.email', 'test@example.com')
        (self.repo / 'source.txt').write_text('original\n')
        (self.repo / 'old name.txt').write_text('rename\n')
        self.git(self.repo, 'add', '.')
        self.git(self.repo, 'commit', '-qm', 'initial')
        self.git(self.repo, 'branch', 'one')
        self.git(self.repo, 'branch', 'two')
        self.one = self.root / 'one'
        self.two = self.root / 'two'
        self.git(self.repo, 'worktree', 'add', '-q', str(self.one), 'one')
        self.git(self.repo, 'worktree', 'add', '-q', str(self.two), 'two')
        self.config = {'version': 1, 'integration_branch': 'main', 'targets': [
            {'name': 'one', 'branch': 'one', 'checks': ['check']},
            {'name': 'two', 'branch': 'two', 'checks': ['check']},
            {'name': 'missing', 'branch': 'missing', 'checks': []}],
            'shared_fixes': [], 'checks': [{'id': 'check', 'inputs': ['source.txt'], 'reports': ['out/report.json']}]}
        self.registry = self.root / 'registry.json'
        self.write_registry()

    def git(self, cwd, *args):
        return subprocess.run(['git', '-C', str(cwd), *args], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout.decode().strip()

    def write_registry(self):
        self.registry.write_text(json.dumps(self.config))

    def cli(self, *args, code=0):
        p = subprocess.run([str(CLI), '--repo', str(self.repo), '--registry', str(self.registry), *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(p.returncode, code, p.stderr)
        return p

    def report(self, *args, code=0):
        return json.loads(self.cli('--json', *args, code=code).stdout)

    def target(self, name, *args):
        return next(t for t in self.report(*args)['targets'] if t['name'] == name)

    def snapshot(self):
        return json.loads(self.cli('--snapshot', 'one').stdout)

    def test_dirty_rename_overlap_missing_strict_and_read_only(self):
        self.git(self.one, 'mv', 'old name.txt', 'new name.txt')
        (self.one / 'source.txt').write_text('one\n')
        (self.two / 'source.txt').write_text('two\n')
        (self.one / 'untracked space.txt').write_text('x')
        index = Path(self.git(self.one, 'rev-parse', '--git-path', 'index'))
        if not index.is_absolute(): index = self.one / index
        before = (sha(index), self.git(self.one, 'status', '--porcelain=v1'), self.git(self.one, 'rev-parse', 'HEAD'))
        one = self.target('one')
        after = (sha(index), self.git(self.one, 'status', '--porcelain=v1'), self.git(self.one, 'rev-parse', 'HEAD'))
        self.assertEqual(before, after)
        self.assertTrue(one['dirty'])
        self.assertTrue(any(c.get('original_path') == 'old name.txt' and c['path'] == 'new name.txt' for c in one['changes']))
        self.assertTrue(any(c['path'] == 'untracked space.txt' for c in one['changes']))
        self.assertEqual(one['possible_overlaps'][0]['paths'], ['source.txt'])
        self.assertEqual(self.target('missing')['availability'], 'missing')
        self.report('--strict', code=1)
        self.assertTrue(self.report()['unregistered_worktrees'])

    def test_history_cherry_pick_and_dirty_fix(self):
        (self.one / 'source.txt').write_text('fix\n')
        self.git(self.one, 'add', 'source.txt')
        self.git(self.one, 'commit', '-qm', 'fix')
        fix = self.git(self.one, 'rev-parse', 'HEAD')
        (self.two / 'unrelated.txt').write_text('unrelated')
        self.git(self.two, 'add', 'unrelated.txt')
        self.git(self.two, 'commit', '-qm', 'unrelated')
        self.git(self.two, 'cherry-pick', fix)
        (self.two / 'source.txt').write_text('dirty\n')
        self.config['shared_fixes'] = [{'id': 'fix', 'commit': fix, 'targets': ['one', 'two'], 'paths': ['source.txt']}]
        self.write_registry()
        self.assertEqual(self.target('one')['fixes'][0]['history'], 'ancestor')
        two = self.target('two')['fixes'][0]
        self.assertEqual(two['history'], 'patch-equivalent')
        self.assertEqual(two['dirty_paths'], ['source.txt'])
        self.assertEqual(self.target('missing')['availability'], 'missing')

    def test_receipt_freshness_snapshot_and_inert_command(self):
        report = self.one / 'out/report.json'
        report.parent.mkdir()
        report.write_text('report')
        artifact = self.one / 'out/artifact'
        artifact.write_text('artifact')
        self.assertEqual(self.target('one')['checks'][0]['state'], 'unverified')
        self.assertEqual(self.target('one')['checks'][0]['unbound_reports'], ['out/report.json'])
        source = self.snapshot()
        receipt = {'version': 1, 'target': 'one', 'check': 'check', 'result': 'pass', 'recorded_at': 'now', 'source': source,
                   'artifacts': [{'path': 'out/artifact', 'sha256': sha(artifact)}],
                   'report': {'path': 'out/report.json', 'sha256': sha(report)}, 'command': ['touch', str(self.root / 'executed')]}
        receipt_path = self.one / 'build/worktree-status/check.json'
        receipt_path.parent.mkdir(parents=True)
        receipt_path.write_text(json.dumps(receipt))
        check = self.target('one')['checks'][0]
        self.assertEqual(check['state'], 'recorded-pass')
        self.assertEqual(check['provenance'], 'unknown')
        self.assertFalse((self.root / 'executed').exists())
        receipt['result'] = 'fail'
        receipt_path.write_text(json.dumps(receipt))
        self.assertEqual(self.target('one')['checks'][0]['state'], 'recorded-fail')
        receipt['result'] = 'pass'
        receipt_path.write_text(json.dumps(receipt))
        report.write_text('changed')
        self.assertEqual(self.target('one')['checks'][0]['state'], 'stale')
        report.write_text('report')
        artifact.write_text('changed')
        self.assertEqual(self.target('one')['checks'][0]['state'], 'stale')
        artifact.write_text('artifact')
        (self.one / 'source.txt').write_text('changed while dirty\n')
        first = self.snapshot()
        (self.one / 'source.txt').write_text('changed again\n')
        second = self.snapshot()
        self.assertTrue(first['dirty'] and second['dirty'])
        self.assertNotEqual(first['fingerprint'], second['fingerprint'])
        self.assertEqual(self.target('one')['checks'][0]['state'], 'stale')
        receipt_path.write_text('{bad')
        self.assertEqual(self.target('one')['checks'][0]['state'], 'invalid')

    def test_invalid_missing_input_and_config(self):
        (self.one / 'source.txt').unlink()
        snap = self.snapshot()
        self.assertFalse(snap['complete'])
        self.assertTrue(snap['errors'])
        self.config['checks'][0]['inputs'] = ['../escape']
        self.write_registry()
        p = self.cli('--json', code=2)
        self.assertIn('invalid registry', p.stderr)
        self.assertNotIn('Traceback', p.stderr)

    def test_symlink_input_is_incomplete(self):
        (self.one / 'source.txt').unlink()
        (self.one / 'source.txt').symlink_to('old name.txt')
        snap = self.snapshot()
        self.assertFalse(snap['complete'])
        self.assertIn('symlink', ' '.join(snap['errors']))

    def test_prunable(self):
        import shutil
        shutil.rmtree(self.two)
        self.assertEqual(self.target('two')['availability'], 'prunable')

    def test_evidence_output_cannot_be_the_only_source(self):
        for value in ('build/worktree-status', 'out/report.json'):
            with self.subTest(value=value):
                self.config['checks'][0]['inputs'] = [value]
                self.write_registry()
                snap = self.snapshot()
                self.assertFalse(snap['complete'])
                self.assertTrue(snap['errors'])


if __name__ == '__main__':
    unittest.main()
