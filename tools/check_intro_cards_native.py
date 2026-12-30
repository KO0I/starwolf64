#!/usr/bin/env python3
"""Capture each startup card and verify the native game reaches its title scene."""
import ctypes
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / 'build-cmake'
OUT = ROOT / 'build/intro-cards/native-check'
STAGES = [(0, 'disclaimer'), (180, 'dedication'), (330, 'credit-heading'), (360, 'chip'), (367, 'chip-chirp')]


def intro_frames(game):
    # Reattaching GDB for each sample can miss the seven-frame CHIP reveal.
    result = subprocess.check_output(['gdb', '--batch', '--quiet', '-iex', 'set print thread-events off',
        '-iex', 'set debuginfod enabled off', '-p', str(game.pid),
        '-ex', 'printf "ADDR %p %p\\n", &gGameState, &sIntroCardFrame', '-ex', 'detach'], text=True)
    line = next(x for x in result.splitlines() if x.startswith('ADDR '))
    addresses = [int(value, 16) for value in line.split()[1:]]
    deadline = time.monotonic() + 45
    with open(f'/proc/{game.pid}/mem', 'rb') as memory:
        while game.poll() is None and time.monotonic() < deadline:
            yield tuple(int.from_bytes(os.pread(memory.fileno(), 4, addr), sys.byteorder) for addr in addresses)
            time.sleep(.03)


def main():
    runtime = OUT / 'runtime'
    runtime.mkdir(parents=True, exist_ok=True)
    for name in ('sf64.o2r', 'starship.o2r', 'gamecontrollerdb.txt', 'mods'):
        target = runtime / name
        if not target.exists():
            target.symlink_to(BUILD / name)
    config = json.loads((BUILD / 'starship.cfg.json').read_text())
    config.setdefault('CVars', {}).update(gLevelSelector=0, gOpenMenuBar=0, gNotifications=0,
                                        gDebugPause=0, gVsyncEnabled=0, gInterpolationFPS=30)
    config['Window'].update(Width=960, Height=720, PositionX=0, PositionY=0, Fullscreen={'Enabled':False})
    (runtime / 'starship.cfg.json').write_text(json.dumps(config))
    display = next(':'+str(i) for i in range(91,120) if not Path('/tmp/.X11-unix/X'+str(i)).exists())
    env = dict(os.environ, DISPLAY=display, SHIP_HOME=str(runtime), LIBGL_ALWAYS_SOFTWARE='1', SDL_AUDIODRIVER='dummy')
    game = None
    with (OUT / 'runtime.log').open('w') as log:
        xserver = subprocess.Popen(['Xvfb', display, '-screen', '0', '960x720x24', '-nolisten', 'tcp'], stdout=log, stderr=log)
        try:
            time.sleep(.5)
            game = subprocess.Popen([str(BUILD / 'Starship')], cwd=runtime, env=env, stdout=log, stderr=log,
                preexec_fn=lambda: ctypes.CDLL(None).prctl(0x59616D61, ctypes.c_ulong(-1).value, 0, 0, 0))
            seen = set()
            for state, frame in intro_frames(game):
                if state == 105:
                    # The game increments the counter when submitting a frame for drawing.
                    start, label = next(stage for stage in reversed(STAGES) if frame >= stage[0])
                    if frame >= start + 3 and label not in seen:
                        subprocess.run(['import', '-display', display, '-window', 'root', str(OUT / (label+'.png'))], check=True)
                        seen.add(label)
                        print(label, frame, flush=True)
                if state == 2:
                    if len(seen) != len(STAGES):
                        break
                    (OUT / 'verification.json').write_text(json.dumps(dict(cards=sorted(seen), titleReached=True)))
                    print('PASS all three rendered cards and normal title transition')
                    return
            raise RuntimeError('Incomplete startup sequence: '+str(seen))
        finally:
            if game:
                game.terminate()
                try: game.wait(timeout=3)
                except subprocess.TimeoutExpired: game.kill(); game.wait()
            xserver.terminate(); xserver.wait()


if __name__ == '__main__':
    main()
