"""Generate browser-side ROM downloads from verified local build artifacts."""
import hashlib
import json
from pathlib import Path
import sys


def files(root, original_rom=None, reverse_rom=None):
    sys.path.insert(0, str(root / 'tools'))
    from rom_patch import create_patch
    coop_rom = root / 'build/rom/starwolf64-original-coop.z64'
    original_rom = Path(original_rom) if original_rom else (
        coop_rom if coop_rom.is_file() else root / 'browser/wolfen.z64')
    reverse_rom = Path(reverse_rom) if reverse_rom else root / 'build/rom/starwolf64-reverse.z64'
    base_path = root / 'Star Fox 64 (U) (V1.1) [!].z64'
    payloads, choices = {}, {}
    candidates = [('original', original_rom), ('reverse', reverse_rom)]
    if not any(p.is_file() for _, p in candidates):
        return payloads, choices
    source = base_path.read_bytes()
    if hashlib.sha256(source).hexdigest() != '385bcf1901ed12fb1152f3c227d1968cc54ae41e8566da66695df71af40a573f':
        raise ValueError('ROM download patches require the verified US v1.1 base')
    for campaign, path in candidates:
        if not path.is_file():
            continue
        target = path.read_bytes()
        descriptor = None
        modes = {}
        if campaign == 'original' and (path == coop_rom or path.with_suffix('.json').is_file()):
            report = json.loads(path.with_suffix('.json').read_text())
            if (report.get('format') != 'starwolf64-original-coop-n64-v1' or
                    report.get('campaign', {}).get('name') != 'original' or
                    report.get('rom_sha256') != hashlib.sha256(target).hexdigest()):
                raise ValueError('Original co-op ROM and build report do not match')
            modes = {'localCoop': report['campaign']['local_coop'],
                     'mainStory': report['campaign']['main_story'],
                     'ramBytes': report['required_ram_bytes']}
            preset = report.get('pilot_preset')
            if preset:
                descriptor = {**preset, 'byte_length': preset['bytes'], 'pilot_ids_offset': 8}
        if campaign == 'reverse':
            report = json.loads(path.with_suffix('.json').read_text())
            if report['rom_sha256'] != hashlib.sha256(target).hexdigest():
                raise ValueError('Reverse ROM and build report do not match')
            descriptor = report['campaign']['local_coop'].get('pilot_preset')
            if not descriptor:
                raise ValueError('Rebuild the reverse ROM with pilot preset support')
        patch_path = f'rom/{campaign}.patch.json'
        patch = create_patch(source, target)
        payloads[patch_path] = patch
        choices[campaign] = {'patch': patch_path, 'target': json.loads(patch)['target'],
                             'pilotPreset': descriptor, **modes}
    return payloads, choices
