#!/usr/bin/env python3
"""Build an isolated Titania preview using an existing native build's dependencies."""
import argparse
import shutil
import zipfile
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def prepare_runtime(build, output):
    """Keep saves and mission portrait aliases separate from the source build."""
    runtime = output / 'runtime'
    runtime.mkdir(parents=True, exist_ok=True)
    for name in ('sf64.o2r', 'starship.o2r', 'gamecontrollerdb.txt'):
        target = runtime / name
        if not target.exists():
            target.symlink_to(build / name)
    mods = runtime / 'mods'
    if mods.is_symlink():
        mods.unlink()
    mods.mkdir(exist_ok=True)
    for archive in (build / 'mods').glob('*.o2r'):
        target = mods / archive.name
        if not target.exists():
            target.symlink_to(archive)
    with zipfile.ZipFile(build / 'sf64.o2r') as base, zipfile.ZipFile(mods / 'reverse-titania.o2r', 'w', zipfile.ZIP_DEFLATED) as mission:
        for character in ('fox', 'falco', 'peppy', 'slippy'):
            resource = base.read('ast_common/a' + character.capitalize() + 'PortraitTex')
            mission.writestr('reverse_titania/' + character, resource)
        for alias, original in (('great_fox', 'aGreatFoxIntactDL'), ('great_fox_damaged', 'aGreatFoxDamagedDL')):
            mission.writestr('reverse_titania/' + alias, base.read('ast_great_fox/' + original))
        template = base.read('ast_common/aSlippyPortraitTex')[:80]
        from crew_portraits import encode_rgba16
        from PIL import Image
        for character in ('kami', 'krystal'):
            with Image.open(ROOT / 'assets/crew_portraits/native' / (character + '_closed.rgba16.png')) as image:
                mission.writestr('reverse_titania/' + character, template + encode_rgba16(image))
    if not (runtime / 'default.sav').exists():
        shutil.copyfile(build / 'default.sav', runtime / 'default.sav')
    config = json.loads((build / 'starship.cfg.json').read_text())
    config.setdefault('CVars', {}).update(gLevelSelector=1, gInterpolationFPS=30, gVsyncEnabled=0,
        gOpenMenuBar=0, gNotifications=0, gDebugPause=0, gLToDebugPause=1, gInvincible=0,
        gOriginalCampaign=0, gReverseCampaign=1)
    config['Window'].update(Width=1280, Height=960, PositionX=0, PositionY=0, Fullscreen={'Enabled': False})
    (runtime / 'starship.cfg.json').write_text(json.dumps(config))
    return runtime


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native-build", required=True, type=Path)
    args = parser.parse_args()
    build = args.native_build.resolve()
    output = ROOT / "build/reverse-titania"
    output.mkdir(parents=True, exist_ok=True)
    # The merged campaign also needs Venom's added engine unit and Bolse changes.
    import sys
    subprocess.run([sys.executable, "-B", str(ROOT / "tools/venom_preview.py"),
                    "--native-build", str(build)], check=True)
    shutil.copy2(ROOT / "build/venom-preview/Starship", output / "Starship")
    runtime = prepare_runtime(build, output)
    from venom_assets import write_addon
    write_addon(build / "sf64.o2r", runtime / "mods/zz-venom-starfox.o2r")
    print("Executable:", output / "Starship")
    print("Runtime:", runtime)


if __name__ == "__main__":
    main()
