#!/usr/bin/env python3
"""Run radio color checks and record evidence for worktree-status."""
import argparse
import datetime
import fcntl
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import uuid

sys.dont_write_bytecode = True
import worktree_status as status
from radio_verification import validate_report

ROOT = Path(__file__).resolve().parents[1]


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def safe_path(root, value, *, directory=False):
    if not status.valid_path(value):
        raise ValueError(f'invalid relative path: {value}')
    root = Path(root).resolve()
    path = root / value
    for part in [path, *path.parents]:
        if part == root:
            break
        if part.is_symlink():
            raise ValueError(f'symlink path is not allowed: {value}')
    if not path.resolve().is_relative_to(root):
        raise ValueError(f'path outside worktree: {value}')
    if directory and not path.is_dir():
        raise ValueError(f'missing directory: {value}')
    return path


def hash_file(root, path):
    root = Path(root).resolve()
    relative = Path(path).relative_to(root).as_posix()
    file = safe_path(root, relative)
    if not file.is_file():
        raise ValueError(f'missing file: {relative}')
    return {'path': relative, 'sha256': status.digest(file.read_bytes())}


def artifact_manifest(root, artifact, surface, native_build):
    files = [safe_path(root, artifact)]
    if surface == 'native':
        build = safe_path(root, native_build, directory=True)
        files.extend(build / name for name in ('sf64.o2r', 'starship.o2r', 'gamecontrollerdb.txt', 'default.sav', 'starship.cfg.json'))
        mods = build / 'mods'
        if not mods.is_dir() or mods.is_symlink():
            raise ValueError('native build mods directory is missing or is a symlink')
        files.extend(sorted(mods.glob('*.o2r')))
    entries = [hash_file(root, path) for path in files]
    return sorted(entries, key=lambda x: x['path'])


def producer_manifest(surface):
    paths = ['tools/verify_radio_colors.py', 'tools/worktree_status.py', 'tools/radio_verification.py']
    if surface == 'rom':
        paths += ['tools/check_radio_colors_rom.mjs', 'browser/crew-chatter.mjs']
    else:
        paths += ['tools/check_radio_colors_native.py', 'tools/radio_colors_rom.py']
    return sorted((hash_file(ROOT, ROOT / p) for p in paths), key=lambda x: x['path'])


def atomic_json(path, data):
    temp = path.with_name('.' + path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        temp.write_text(json.dumps(data, indent=2, ensure_ascii=True) + '\n')
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def command_for(surface, root, artifact, native_build, output):
    if surface == 'rom':
        return ['node', str(ROOT / 'tools/check_radio_colors_rom.mjs'), '--rom', str(root / artifact), '--output', str(output)]
    return [sys.executable, '-B', str(ROOT / 'tools/check_radio_colors_native.py'), '--worktree', str(root), '--native-build', str(root / native_build), '--executable', str(root / artifact), '--output', str(output), '--runtime-output', str(output / 'runtime')]


def terminate_group(process):
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    try:
        process.wait(timeout=3)
    except subprocess.TimeoutExpired:
        pass
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.wait()


def run_process(command, cwd, log, timeout):
    with log.open('wb') as stream:
        process = subprocess.Popen(command, cwd=cwd, stdout=stream, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            return process.wait(timeout=timeout)
        except BaseException:
            terminate_group(process)
            raise


def run(root, target, checks, surface, artifact, native_build, timeout, command_factory=command_for):
    root = Path(root).resolve()
    state = safe_path(root, 'build/worktree-status')
    state.mkdir(parents=True, exist_ok=True)
    safe_path(root, 'build/worktree-status')
    lock_path = safe_path(root, 'build/worktree-status/radio-colors.lock')
    with lock_path.open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print('worktree-verify: radio-colors verification is already running', file=sys.stderr)
            return 1
        run_id = uuid.uuid4().hex
        run_relative = f'build/worktree-status/runs/radio-colors-{run_id}'
        run_dir = safe_path(root, run_relative)
        receipt_path = state / 'radio-colors.json'
        started = now()
        receipt = {'version': 2, 'target': target['name'], 'check': 'radio-colors', 'result': 'running', 'run_id': run_id,
                   'recorded_at': started, 'started_at': started, 'finished_at': None, 'command': [], 'source': None,
                   'source_after': None, 'artifacts': [], 'artifacts_after': [], 'producer': [], 'producer_after': [],
                   'report': None, 'checker_report': None, 'exit_code': None, 'reason': None, 'surface': surface,
                   'campaign': 'reverse', 'artifact': artifact, 'native_build': native_build if surface == 'native' else None, 'provenance': 'unknown'}
        atomic_json(receipt_path, receipt)
        checker_data = None
        summary = {'check': 'radio-colors', 'surface': surface, 'campaign': 'reverse', 'run_id': run_id,
                   'checker_report': None, 'coverage': [], 'errors': []}
        process_result = 1
        checker_output = None
        def interrupted(signum, frame):
            raise KeyboardInterrupt(f'signal {signum}')
        old_handler = signal.signal(signal.SIGTERM, interrupted)
        try:
            run_dir.mkdir(parents=True, exist_ok=False)
            safe_path(root, run_relative)
            receipt['source'] = status.snapshot(root, target, checks)
            if not receipt['source']['complete']:
                raise ValueError('incomplete source snapshot: ' + '; '.join(receipt['source']['errors']))
            if surface == 'native':
                inputs = receipt['source']['inputs']
                required = ('src', 'include', 'tools/preview_reverse_titania.py', 'tools/crew_portraits.py', 'assets/crew_portraits')
                if any(not any(path == item or path.startswith(item.rstrip('/') + '/') for item in inputs) for path in required):
                    raise ValueError('native profile lacks required source and runtime helper inputs')
            receipt['artifacts'] = artifact_manifest(root, artifact, surface, native_build)
            receipt['producer'] = producer_manifest(surface)
            checker_output = run_dir / 'checker'
            checker_output.mkdir()
            receipt['command'] = command_factory(surface, root, artifact, native_build, checker_output)
            receipt['exit_code'] = run_process(receipt['command'], root, run_dir / 'run.log', timeout)
            if receipt['exit_code'] != 0:
                log_tail = (run_dir / 'run.log').read_text(errors='replace')[-4000:]
                summary['log_tail'] = log_tail
                detail = next((line.strip() for line in reversed(log_tail.splitlines()) if line.startswith(('Error:', 'AssertionError:', 'RuntimeError:', 'ValueError:'))), '')
                raise ValueError(f'checker exited with status {receipt["exit_code"]}' + (': ' + detail[:500] if detail else ''))
            checker_path = checker_output / 'verification.json'
            receipt['checker_report'] = hash_file(root, checker_path)
            checker_data = json.loads(checker_path.read_text())
            summary['checker_report'] = checker_data
            artifact_hash = next(x['sha256'] for x in receipt['artifacts'] if x['path'] == artifact)
            summary['coverage'] = validate_report(checker_data, surface, artifact_hash)
            receipt['source_after'] = status.snapshot(root, target, checks)
            receipt['artifacts_after'] = artifact_manifest(root, artifact, surface, native_build)
            receipt['producer_after'] = producer_manifest(surface)
            if receipt['source'] != receipt['source_after'] or not receipt['source_after']['complete']:
                raise ValueError('source changed during verification')
            if receipt['artifacts'] != receipt['artifacts_after']:
                raise ValueError('artifacts changed during verification')
            if receipt['producer'] != receipt['producer_after']:
                raise ValueError('checker or verifier changed during verification')
            receipt['result'] = 'pass'
            process_result = 0
        except (Exception, KeyboardInterrupt) as exc:
            if isinstance(exc, subprocess.TimeoutExpired):
                reason = f'checker timed out after {timeout} seconds'
            elif isinstance(exc, KeyboardInterrupt):
                reason = 'verification interrupted'
            else:
                reason = str(exc) or type(exc).__name__
            receipt['result'] = 'fail'
            receipt['reason'] = reason
            if checker_output is not None:
                try:
                    checker_path = checker_output / 'verification.json'
                    receipt['checker_report'] = hash_file(root, checker_path)
                    summary['checker_report'] = json.loads(checker_path.read_text())
                except (OSError, ValueError, json.JSONDecodeError):
                    pass
            summary['errors'].append(reason)
        finally:
            signal.signal(signal.SIGTERM, old_handler)
            receipt['finished_at'] = receipt['recorded_at'] = now()
            try:
                if run_dir.is_dir():
                    atomic_json(run_dir / 'summary.json', summary)
                    receipt['report'] = hash_file(root, run_dir / 'summary.json')
                atomic_json(receipt_path, receipt)
            except OSError as exc:
                print(f'worktree-verify: could not finalize receipt: {exc}', file=sys.stderr)
                process_result = 1
        print(f"radio-colors: {receipt['result']}" + (f" ({receipt['reason']})" if receipt['reason'] else ''))
        print(f'receipt: {receipt_path}')
        if receipt['report']:
            print(f"report: {root / receipt['report']['path']}")
        return process_result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target', required=True)
    parser.add_argument('--repo', default='.')
    parser.add_argument('--registry', default=str(ROOT / 'tools/worktrees.json'))
    parser.add_argument('--surface', choices=('rom', 'native'))
    parser.add_argument('--campaign', choices=('reverse',), default='reverse')
    parser.add_argument('--artifact')
    parser.add_argument('--native-build')
    parser.add_argument('--timeout', type=float, default=240)
    args = parser.parse_args(argv)
    try:
        if args.timeout <= 0 or not args.timeout < float('inf'):
            raise ValueError('timeout must be positive and finite')
        config = status.registry(args.registry)
        target = next((t for t in config['targets'] if t['name'] == args.target), None)
        if target is None:
            raise ValueError(f'unknown target: {args.target}')
        profile = target.get('radio_verification')
        if not isinstance(profile, dict) or 'radio-colors' not in target['checks']:
            raise ValueError('target has no supported radio verification profile')
        surface = args.surface or profile.get('surface')
        if surface not in ('rom', 'native') or surface != profile.get('surface') or profile.get('campaign') != 'reverse':
            raise ValueError('unsupported surface or campaign for target')
        if target.get('build') == 'wasm':
            raise ValueError('WASM radio verification requires a browser speaker probe; native results cannot verify this target')
        artifact = args.artifact or profile.get('artifact')
        native_build = args.native_build or profile.get('native_build')
        if not status.valid_path(artifact) or (surface == 'native' and not status.valid_path(native_build)):
            raise ValueError('artifact and native build must be relative worktree paths')
        trees = [t for t in status.worktrees(args.repo) if t.get('branch') == 'refs/heads/' + target['branch']]
        live = [t for t in trees if not t.get('prunable')]
        if len(live) != 1 or not Path(live[0]['worktree']).is_dir():
            raise ValueError('target worktree is missing, unavailable, or ambiguous')
        root = Path(live[0]['worktree']).resolve()
        return run(root, target, config['checks'], surface, artifact, native_build, args.timeout)
    except (ValueError, OSError) as exc:
        print(f'worktree-verify: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
