"""Bake the ten native pilot voices into a personalized cartridge download."""
import json
import struct

from build_wolfen import TABLE, crc64
from rom_roster import AUTHORED_CREW, DEFAULT
from roster_portraits import PILOTS
from voice_blips_rom import REGIONS, VOICE_START, VOICE_END, parse_rom_audio, repack_voice_banks
from wasm.mod_recipe import apply
from wolf_dialogue import MESSAGE_OFFSET, RADIO_BASE, VOICE_RETURN_ROM, crew_voice_filter


def enable_crew_lookup(target):
    # Older Original campaign builds silence all four crew roles at this gate.
    # Keep the separate filter for edited non-crew captions.
    jump, delay = struct.unpack_from('>II', target, VOICE_RETURN_ROM)
    if (jump, delay) == (0x03E00008, 0x94620002):
        return
    if (jump, delay) != (0x08000000 | (((RADIO_BASE + MESSAGE_OFFSET) & 0x0fffffff) >> 2), 0x94620002):
        raise ValueError('Unrecognized cartridge voice lookup')
    radio = next(start for vrom, start, end, compressed in
                 struct.iter_unpack('>IIII', target[TABLE:TABLE + 64 * 16])
                 if vrom == 0xDE5D50 and not compressed)
    gate = radio + MESSAGE_OFFSET
    changed_jump, = struct.unpack_from('>I', target, gate + 14 * 4)
    expected = crew_voice_filter((changed_jump & 0x03ffffff) << 2)
    if target[gate:gate + len(expected)] != expected:
        raise ValueError('Unrecognized crew mute filter')
    struct.pack_into('>I', target, gate + 16 * 4, 0)


def regions(instrument):
    return list(struct.iter_unpack('<Qf', instrument[76:]))


def pilot_resources(root):
    directory = root / 'assets/wasm/mod'
    recipe = json.loads((directory / 'recipe.json').read_text())
    paths = {entry['path'] for entry in recipe['entries'] if '_blips_' in entry['path']}
    resources = apply(recipe, (directory / 'literals.dat').read_bytes(), {}, b'', paths=paths)
    names = {crc64(path): path for path in paths}

    banks = {}
    samples = {}
    for i, pilot in enumerate(PILOTS):
        instrument = resources[f'ast_audio/ast_audio_v1_instrument_blips_03_{109 + i:03}']
        sample_id = regions(instrument)[1][0]
        sample = resources[names[sample_id]]
        size, loop_id, book_id = struct.unpack_from('<IQQ', sample, 67)
        start, frames, repeats = struct.unpack_from('<III', resources[names[loop_id]], 64)
        book = resources[names[book_id]][64:]
        if (size != len(sample) - 87 or start or repeats != 0xffffffff or
                any(resources[names[loop_id]][76:]) or book != struct.pack('<III16h', 2, 1, 16, *([0] * 16))):
            raise ValueError('Unsupported pilot ADPCM loop or predictor')
        banks[pilot] = (sample[87:], frames)
        samples[sample_id] = pilot

    return resources, banks, samples


def install_voices(root, target, slots):
    resources, banks, samples = pilot_resources(root)
    # Reserve equal-sized sample destinations. Separate loop records let each
    # selection end at its own logical frame count, including duplicate pilots.
    width = max(len(data) for data, _ in banks.values()) + 4 * 9
    has_expert = parse_rom_audio(target)['fonts'][3]['instruments'][123] is not None
    replacements, roles = {}, {}
    for name, instrument in resources.items():
        if '_instrument_' not in name:
            continue
        fid, slot = map(int, name.rsplit('_', 2)[1:])
        if fid == 3 and 109 <= slot <= 118:
            continue
        sounds = regions(instrument)
        pilot = samples.get(next(key for key, _ in sounds if key))
        # The Reverse Expert sequence uses slot 123 for the lead.
        if (fid, slot) == (3, 123):
            if not has_expert:
                continue
            pilot = 'wolf'
        if pilot not in AUTHORED_CREW:
            continue
        data = banks[pilot][0].ljust(width, b'\0')
        marker_frames = width // 9 * 16 - AUTHORED_CREW.index(pilot)
        key = fid, slot
        replacements[key] = dict(data=data, frames=marker_frames, order=2, predictors=1, book=(0,) * 16,
                                 loop_state=(0,) * 16, region_tunings={r: t for r, (k, t) in zip(REGIONS, sounds) if k})
        roles[key] = pilot

    rebuilt, report = repack_voice_banks(target, replacements)
    fonts = parse_rom_audio(rebuilt)['fonts']
    result = bytearray(rebuilt)
    cursor = VOICE_START + report['compacted_bytes']
    sources, lengths = {}, {}
    for pilot, (payload, frames) in banks.items():
        if cursor + width + 4 > VOICE_END:
            raise ValueError('Insufficient freed voice space for cartridge pilots')
        result[cursor:cursor + width] = payload.ljust(width, b'\0')
        sources[pilot] = [cursor] * 4
        cursor += width
        struct.pack_into('>I', result, cursor, frames)
        lengths[pilot] = [cursor] * 4
        cursor += 4

    writes = {}
    for (fid, slot), pilot in roles.items():
        font = fonts[fid]
        start = font['offset']
        instrument = start + struct.unpack_from('>I', rebuilt, start + 4 + slot * 4)[0]
        for i, sound in enumerate(font['instruments'][slot]['regions']):
            if sound:
                sample = start + struct.unpack_from('>I', rebuilt, instrument + 8 + i * 8)[0]
                loop_end = start + struct.unpack_from('>I', rebuilt, sample + 8)[0] + 4
                writes[sound['data_range'][0]] = pilot, width, sources
                writes[loop_end] = pilot, 4, lengths
    for offset, (pilot, size, bank_sources) in writes.items():
        source = bank_sources[pilot][0]
        result[offset:offset + size] = result[source:source + size]
        slots[DEFAULT.index(pilot)].append(dict(offset=offset, size=size, sources=bank_sources))
    enable_crew_lookup(result)
    return result
