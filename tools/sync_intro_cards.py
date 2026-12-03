#!/usr/bin/env python3
"""Preflight or apply the shared intro to live source worktrees without replacing their game code."""
import argparse
import base64
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SHARED = ('include/intro_cards.h', 'include/intro_card_textures.h', 'src/engine/intro_cards.inc',
          'tools/n64/intro_cards.c', 'tools/n64/intro_cards.ld', 'tools/intro_cards_rom.py',
          'tools/build_intro_cards.py', 'assets/intro/disclaimer.png', 'assets/intro/credit.png',
          'src/engine/intro_audio.inc', 'include/intro_audio_data.h', 'tools/intro_audio.py',
          'assets/intro/source-audio.wav', 'assets/intro/chip.wav', 'assets/intro/chirp.wav',
          'assets/intro/chip.vadpcm', 'assets/intro/chirp.vadpcm',
          'assets/intro/chip.audio.json', 'assets/intro/chirp.audio.json',
          'assets/intro/rom-payload.bin', 'assets/intro/rom-payload.json', 'assets/intro/README.md')


def replace_once(source, old, new):
    if new in source:
        return source
    if source.count(old) != 1:
        raise ValueError('Expected one insertion point: '+old[:90])
    return source.replace(old, new, 1)


def game(source):
    if '#include "intro_cards.inc"' not in source:
        source = replace_once(source, 'f32 gProjectFar;', 'f32 gProjectFar;\n\n#include "intro_cards.inc"\nstatic s32 sIntroCardFrame;')
    if '#include "intro_audio.inc"' not in source:
        source = source.replace('#include "intro_cards.inc"', '#include "intro_audio.inc"\n#include "intro_cards.inc"')
    source = replace_once(source, '            case GSTATE_BOOT:\n', '            case GSTATE_BOOT:\n                sIntroCardFrame = 0;\n')
    return replace_once(source, '            case GSTATE_START:\n', '''            case GSTATE_START:
                if (sIntroCardFrame < INTRO_TOTAL_FRAMES) {
                    IntroCards_Draw(sIntroCardFrame++);
                    break;
                }
''')


def audio_thread(source):
    source = replace_once(source, '#include "audiothread_cmd.h"', '#include "audiothread_cmd.h"\n\nvoid IntroAudio_Mix(short* samples, unsigned int frames, int channels);')
    return replace_once(source, '    AudioSynth_Update(gCurAbiCmdBuffer, &abiCmdCount, samples, num_samples);',
        '    AudioSynth_Update(gCurAbiCmdBuffer, &abiCmdCount, samples, num_samples);\n    IntroAudio_Mix(samples, num_samples, GetNumAudioChannels());')


def wolfen(source):
    source = replace_once(source, '    args = parser.parse_args()', '''    parser.add_argument('--no-intro-cards', action='store_true',
                        help='Intermediate ROM only; final gameplay builds install the opening cards')
    args = parser.parse_args()''')
    anchor = '        browser_page = ROOT / \'browser/index.html\''
    if anchor not in source:
        anchor = '        if args.check:'
    return replace_once(source, anchor, '''        if not args.no_intro_cards:
            from intro_cards_rom import patch as patch_intro_cards
            patch_intro_cards(rom)
''' + anchor)


def gameplay(source):
    source = source.replace('        patch_intro_cards(rom)\n        checked=',
        '        patch_intro_cards(rom, reserved_end=destination+len(module))\n        checked=')
    return replace_once(source, '        checked=verify(base,rom)', '''        from intro_cards_rom import patch as patch_intro_cards
        patch_intro_cards(rom, reserved_end=destination+len(module))
        checked=verify(base,rom)''')


def targets(source):
    return replace_once(source, 'run("build_wolfen.py", "--native",', 'run("build_wolfen.py", "--no-intro-cards", "--native",')


def campaign(source):
    source = source.replace('    patch_intro_cards(rom)\n',
                            '    patch_intro_cards(rom, reserved_end=module_rom+len(image))\n')
    if 'from intro_cards_rom import patch as patch_intro_cards' in source:
        return source
    # Install after campaign code/assets and before computing the final CRC/report.
    index = source.rindex('    struct.pack_into(')
    if 'calculate_crcs(rom)' not in source[index:source.index('\n', index)]:
        raise ValueError('Unrecognized campaign CRC boundary')
    return source[:index] + '    from intro_cards_rom import patch as patch_intro_cards\n    patch_intro_cards(rom, reserved_end=module_rom+len(image))\n' + source[index:]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--all-worktrees', action='store_true')
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    roots = [ROOT]
    if args.all_worktrees:
        rows = subprocess.check_output(['git', 'worktree', 'list', '--porcelain'], cwd=ROOT, text=True)
        roots = [Path(line.split(' ', 1)[1]) for line in rows.splitlines() if line.startswith('worktree ')]
        roots = [p for p in roots if (p/'src/engine/fox_game.c').is_file()]
    transforms = {'.gitignore':lambda s: s if '!tools/build_intro_cards.py' in s else s+'\n!tools/build_intro_cards.py\n',
                  'src/engine/fox_game.c':game, 'src/audio/audio_thread.c':audio_thread, 'tools/build_wolfen.py':wolfen,
                  'tools/build_6dof_rom.py':gameplay, 'tools/rom_targets.py':targets,
                  'tools/build_reverse_rom.py':campaign, 'tools/build_bolse_rom.py':campaign}
    plans, report = [], []
    for root in roots:
        changes = []
        for relative, transform in transforms.items():
            path = root / relative
            if not path.exists():
                continue
            before = path.read_bytes()
            after = transform(before.decode()).encode()
            if before != after:
                plans.append((path, before, after)); changes.append(relative)
        for relative in SHARED:
            path = root / relative
            before = path.read_bytes() if path.exists() else None
            after = (ROOT / relative).read_bytes()
            if before != after:
                plans.append((path, before, after)); changes.append(relative)
        if not (root / 'tools/voice_blips_codec.py').exists():
            plans.append((root/'tools/voice_blips_codec.py', None, (ROOT/'tools/voice_blips_codec.py').read_bytes()))
            changes.append('tools/voice_blips_codec.py')
        if not (root / 'tools/n64_scenes.py').exists():
            plans.append((root/'tools/n64_scenes.py', None, (ROOT/'tools/n64_scenes.py').read_bytes()))
            changes.append('tools/n64_scenes.py')
        report.append(dict(worktree=str(root), changes=changes))
    if args.apply:
        output = ROOT / 'build/intro-cards'
        output.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        (output / ('backup-'+stamp+'.json')).write_text(json.dumps([
            dict(path=str(p), before=base64.b64encode(b).decode() if b is not None else None)
            for p,b,a in plans]))
        for path,before,after in plans:
            if (path.read_bytes() if path.exists() else None) != before:
                raise RuntimeError('Source changed since preflight: '+str(path))
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(after)
        (output/'worktrees.json').write_text(json.dumps(report, indent=2)+'\n')
    for row in report:
        print(row['worktree']+': '+str(len(row['changes']))+' file changes')
    print(f'{len(roots)} source worktrees; {len(plans)} updates '+('applied' if args.apply else 'pending'))


if __name__ == '__main__':
    main()
