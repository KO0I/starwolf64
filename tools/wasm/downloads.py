"""Generate browser-side ROM downloads from verified local build artifacts."""
import hashlib
import json
from pathlib import Path
import sys
import struct


def browser_roster(root, rom):
    """Reconstruct just the crew resources from the same verified recipe used during Play."""
    from build_wolfen import TABLE, crc64, manifest, mio0
    from wasm.mod_recipe import apply, archive_files, asset_digest
    directory = root / 'assets/wasm/mod'
    recipe = json.loads((directory / 'recipe.json').read_text())
    literals = (directory / 'literals.dat').read_bytes()
    v2 = recipe.get('format') == 'starwolf64-native-mod-v2'
    base = {}
    projects = {}
    if v2:
        archive = root / 'sf64.o2r'
        if not archive.is_file():
            raise ValueError('Build the verified sf64.o2r from the original ROM before creating cartridge downloads.')
        base = archive_files(archive)
        expected = json.loads((directory / 'archives.json').read_text())['sf64.o2r']
        if asset_digest(base) != expected:
            raise ValueError('The base archive differs from the verified ROM extraction.')
        projects = {'restoration-model.bin': (root / 'assets/medusa/battleship.f3d').read_bytes()}

    # The selected fighter uses one opaque hull and a separate glass pass after
    # the pilot. Link the texture and vertex dependencies of both display lists.
    roots = {'ships/vitzy_fighter/HullDL', 'ships/vitzy_fighter/CanopyFullDL'}
    programs = apply(recipe, literals, base, b'', project_sources=projects, paths=roots)
    hashes = {crc64(e['path']): e['path'] for e in recipe['entries']}
    ship_paths = roots.copy()
    for name in roots:
        stream = iter(struct.iter_unpack('<II', programs[name][88:]))
        for op, arg in stream:
            if op >> 24 in (0x20, 0x32):
                hi, lo = next(stream)
                ship_paths.add(hashes[hi << 32 | lo])
    entries = [e for e in recipe['entries'] if e['path'].startswith('roster/') or e['path'] in ship_paths]
    if v2:
        return apply(recipe, literals, base, b'', project_sources=projects,
                     paths={e['path'] for e in entries})
    segments = {}
    rows = {v: (s, e, compressed) for v, s, e, compressed in
            struct.iter_unpack('>4I', rom[TABLE:TABLE + 64 * 16])}
    for entry in entries:
        if 'source' not in entry:
            continue
        name = entry['source']['path']
        stem, symbol = name.split('/')
        if stem not in segments:
            vrom, fields = manifest(stem)
            start, end, compressed = rows[vrom]
            data = rom[start:end]
            segments[stem] = (mio0(data) if compressed else data, fields)
        data, fields = segments[stem]
        field = fields[symbol]
        if field.get('format') != 'RGBA16':
            raise ValueError('Unsupported cartridge roster texture ' + name)
        width, height = int(field['width']), int(field['height'])
        size = width * height * 2
        offset = int(field['offset'], 16) & 0xFFFFFF
        # Torch's O2R texture header. The recipe verifies both the base and final resource hashes.
        header = struct.pack('<5I44x4I', 0, 0x4F544558, 0, 0xDEADBEEF, 0xDEADBEEF, 2, width, height, size)
        base[name] = header + data[offset:offset+size]
    return apply(recipe, literals, base, b'',
                 paths={e['path'] for e in entries})


def prepare_original_cartridge(root, target, source, report):
    """Install the same default crew in the standalone build and in site downloads."""
    from landmaster_assets import patch_rom as patch_landmaster_assets
    from landmaster_lasers_rom import patch_landmaster_lasers
    from medusa import patch_effects as patch_medusa_effects, patch_faction_mark
    from wolfen_detail_rom import patch_rear_crest
    from rom_roster import prepare_identity
    from rom_roster_models import install_models, model_banks
    from wolfen_detail_rom import patch as patch_wolfen_detail
    from wolfen_exhaust_rom import patch as patch_wolfen_exhaust
    from wolf_dialogue import patch_cartridge_dialogue_names
    target = patch_wolfen_exhaust(target)
    patch_cartridge_dialogue_names(target)
    target = patch_landmaster_assets(target, source)
    patch_rear_crest(target, source)
    patch_faction_mark(target)
    patch_medusa_effects(target)
    target = patch_landmaster_lasers(target)
    target = patch_wolfen_detail(target)
    resources = browser_roster(root, source)
    target, slots = prepare_identity(target, resources, report)
    install_models(target, slots, model_banks(resources, source), report)
    return target, slots


def files(root, original_rom=None, reverse_rom=None):
    coop_rom = root / 'build/rom/starwolf64-original-coop.z64'
    original_rom = Path(original_rom) if original_rom else (
        coop_rom if coop_rom.is_file() else root / 'browser/wolfen.z64')
    reverse_rom = Path(reverse_rom) if reverse_rom else root / 'build/rom/starwolf64-reverse.z64'
    base_path = root / 'Star Fox 64 (U) (V1.1) [!].z64'
    payloads, choices = {}, {}
    candidates = [('original', original_rom), ('reverse', reverse_rom)]
    if not any(p.is_file() for _, p in candidates):
        return payloads, choices

    sys.path.insert(0, str(root / 'tools'))
    from landmaster_assets import patch_rom as patch_landmaster_assets
    from medusa import patch_effects as patch_medusa_effects, patch_faction_mark
    from rom_patch import create_patch
    from rom_roster import SLOT_ROLES
    from wolf_dialogue import patch_cartridge_dialogue_names
    from wolfen_detail_rom import patch_rear_crest
    from wolfen_exhaust_rom import patch as patch_wolfen_exhaust

    source = base_path.read_bytes()
    if hashlib.sha256(source).hexdigest() != '385bcf1901ed12fb1152f3c227d1968cc54ae41e8566da66695df71af40a573f':
        raise ValueError('ROM download patches require the verified US v1.1 base')
    for campaign, path in candidates:
        if not path.is_file():
            continue
        target = path.read_bytes()
        descriptor = None
        report = None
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
                descriptor = {**preset, 'ids': list(range(4)), 'byte_length': preset['bytes'], 'pilot_ids_offset': 8}
        if campaign == 'reverse':
            report = json.loads(path.with_suffix('.json').read_text())
            if report['rom_sha256'] != hashlib.sha256(target).hexdigest():
                raise ValueError('Reverse ROM and build report do not match')
            descriptor = report['campaign']['local_coop'].get('pilot_preset')
            if not descriptor:
                raise ValueError('Rebuild the reverse ROM with pilot preset support')
            target = patch_wolfen_exhaust(target)
            patch_cartridge_dialogue_names(target)
            target = patch_landmaster_assets(target, source)
            patch_rear_crest(target, source)
            patch_faction_mark(target)
            patch_medusa_effects(target)
            from build_bolse_dialogue import patch_reverse_pinkton
            from reverse_roster_identity import expand_descriptor
            from reverse_roster_ships import prepare_reverse_roster
            target = patch_reverse_pinkton(target)
            resources = browser_roster(root, source)
            target, slots = prepare_reverse_roster(target, source, resources, report)
            descriptor = expand_descriptor(descriptor)
            modes.update(rosterSlots=slots, ramBytes=8 * 1024 * 1024)
        if campaign == 'original':
            if report and 'roster_slots' in report:
                if 'roster_slot_order' not in report:
                    from rom_roster_models import upgrade_prepared_roles
                    target, slots = upgrade_prepared_roles(target, report)
                elif tuple(report['roster_slot_order']) == SLOT_ROLES:
                    slots = report['roster_slots']
                else:
                    raise ValueError('Unknown cartridge crew role order')
                from rom_roster_models import refresh_vitzy_models
                target = patch_wolfen_exhaust(target)
                refresh_vitzy_models(target, slots, browser_roster(root, source), source)
            else:
                target, slots = prepare_original_cartridge(root, target, source, report)
            modes.update(rosterSlots=slots, ramBytes=8 * 1024 * 1024)
        from rom_roster_voices import install_voices
        target = install_voices(root, target, slots)
        patch_path = f'rom/{campaign}.patch.json'
        patch = create_patch(source, target)
        payloads[patch_path] = patch
        choices[campaign] = {'patch': patch_path, 'target': json.loads(patch)['target'], 'rosterSlotOrder': SLOT_ROLES,
                             'pilotPreset': descriptor, **modes}
    return payloads, choices
