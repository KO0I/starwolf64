#!/usr/bin/env python3
"""Check campaign entry and shared upgrades in the actual native game."""
import argparse
import ctypes
from dataclasses import dataclass
import hashlib
import json
import math
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class MissionCase:
    name: str
    level: str
    form: str = 'FORM_ARWING'
    mode: str = 'LEVELMODE_ON_RAILS'
    star_wolf_arrival: bool = False


MISSIONS = (
    MissionCase('corneria', 'LEVEL_CORNERIA'),
    MissionCase('meteo', 'LEVEL_METEO'),
    MissionCase('sector-x', 'LEVEL_SECTOR_X'),
    MissionCase('area-6', 'LEVEL_AREA_6'),
    MissionCase('sector-y', 'LEVEL_SECTOR_Y'),
    MissionCase('venom-1', 'LEVEL_VENOM_1'),
    MissionCase('solar', 'LEVEL_SOLAR'),
    MissionCase('zoness', 'LEVEL_ZONESS'),
    MissionCase('andross', 'LEVEL_VENOM_ANDROSS'),
    MissionCase('macbeth', 'LEVEL_MACBETH', 'FORM_LANDMASTER'),
    MissionCase('titania', 'LEVEL_TITANIA', 'FORM_LANDMASTER'),
    MissionCase('aquas', 'LEVEL_AQUAS', 'FORM_BLUE_MARINE'),
    MissionCase('fortuna', 'LEVEL_FORTUNA', mode='LEVELMODE_ALL_RANGE'),
    MissionCase('katina', 'LEVEL_KATINA', mode='LEVELMODE_ALL_RANGE'),
    MissionCase('bolse', 'LEVEL_BOLSE', mode='LEVELMODE_ALL_RANGE'),
    MissionCase('sector-z', 'LEVEL_SECTOR_Z', mode='LEVELMODE_ALL_RANGE'),
    MissionCase('venom-2', 'LEVEL_VENOM_2', mode='LEVELMODE_ALL_RANGE', star_wolf_arrival=True),
)


def native_layout(build, output, *, extra_fields=None, extra_constants=(), extra_headers=()):
    entries = json.loads(subprocess.check_output(['ninja', '-C', str(build), '-t', 'compdb'], text=True))
    entry = next(e for e in entries if e['file'].endswith('/src/engine/fox_play.c'))
    arguments, flags = iter(shlex.split(entry['command'])), []
    for argument in arguments:
        if argument in ('-o', '-MF', '-MT', '-MQ'):
            next(arguments)
        elif argument not in ('-c', '-MD', '-MMD', '-MP', entry['file']):
            flags.append(argument)
    fields = {
        'Player': ('state', 'form', 'pos', 'rot', 'bankAngle', 'camRoll', 'cam', 'csTimer'),
        'PlayerShot': ('obj', 'sourceId'),
        'Object': ('status', 'id'),
        'CameraPoint': ('eye', 'at'),
        'OSContPad': ('button', 'stick_x', 'stick_y'),
    }
    for typ, names in (extra_fields or {}).items():
        fields[typ] = tuple(dict.fromkeys((*fields.get(typ, ()), *names)))
    expressions = {f'{typ}.size': f'sizeof({typ})' for typ in fields}
    expressions.update({f'{typ}.{name}': f'offsetof({typ}, {name})'
                        for typ, names in fields.items() for name in names})
    constants = {m.level for m in MISSIONS} | {
        'FORM_ARWING', 'FORM_LANDMASTER', 'FORM_BLUE_MARINE',
        'LEVELMODE_ON_RAILS', 'LEVELMODE_ALL_RANGE', 'GSTATE_PLAY', 'GSTATE_TITLE',
        'PLAY_UPDATE', 'PLAYERSTATE_ACTIVE', 'PLAYERSTATE_STANDBY', 'SHOT_ACTIVE',
        'PLAYERSHOT_SINGLE_LASER', 'PLAYERSHOT_TWIN_LASER', 'PLAYERSHOT_TANK', 'TEAM_ID_SLIPPY',
    }
    constants.update(extra_constants)
    expressions.update({name: name for name in sorted(constants)})
    expressions['shotCount'] = 'ARRAY_COUNT(gPlayerShots)'
    includes = '#include "global.h"\n' + ''.join(f'#include "{header}"\n' for header in extra_headers)
    source = includes + '#include <stdio.h>\n#include <stddef.h>\nint main(void) {\n'
    source += 'puts("{");\n' + '\nputs(",");\n'.join(
        f'printf("\\\"{key}\\\":%zu", (size_t)({value}));' for key, value in expressions.items())
    source += '\nputs("}");\n}\n'
    path = output / 'native-layout.c'
    path.write_text(source)
    with (output / 'layout-build.log').open('w') as stream:
        subprocess.run([*flags, str(path), '-o', str(output / 'native-layout')],
                       cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT, check=True)
    result = json.loads(subprocess.check_output([str(output / 'native-layout')], text=True))
    (output / 'native-layout.json').write_text(json.dumps(result, indent=2) + '\n')
    return result


class Keyboard:
    def __init__(self, display):
        self.x = ctypes.CDLL('libX11.so.6')
        self.xt = ctypes.CDLL('libXtst.so.6')
        self.x.XOpenDisplay.argtypes = [ctypes.c_char_p]
        self.x.XOpenDisplay.restype = ctypes.c_void_p
        self.x.XStringToKeysym.argtypes = [ctypes.c_char_p]
        self.x.XStringToKeysym.restype = ctypes.c_ulong
        self.x.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        self.x.XKeysymToKeycode.restype = ctypes.c_ubyte
        self.x.XFlush.argtypes = [ctypes.c_void_p]
        self.x.XCloseDisplay.argtypes = [ctypes.c_void_p]
        self.xt.XTestFakeKeyEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
        self.display = self.x.XOpenDisplay(display.encode())
        if not self.display:
            raise RuntimeError('Cannot connect to the test display')

    def key(self, name, down):
        code = self.x.XKeysymToKeycode(self.display, self.x.XStringToKeysym(name.encode()))
        if not code or not self.xt.XTestFakeKeyEvent(self.display, code, down, 0):
            raise RuntimeError(f'Cannot send key {name}')
        self.x.XFlush(self.display)

    def close(self):
        self.x.XCloseDisplay(self.display)


def allow_debugger():
    ctypes.CDLL(None).prctl(0x59616D61, ctypes.c_ulong(-1).value, 0, 0, 0)


def angle(value):
    return (value + 180) % 360 - 180


class NativeSession:
    def __init__(self, build, directory, layout, display, *, extra_values=None):
        self.directory, self.layout = directory, layout
        self.extra_values = dict(extra_values or {})
        directory.mkdir(parents=True, exist_ok=True)
        for name in ('sf64.o2r', 'starship.o2r', 'gamecontrollerdb.txt', 'mods'):
            (directory / name).symlink_to(build / name, target_is_directory=name == 'mods')
        shutil.copyfile(build / 'default.sav', directory / 'default.sav')
        config = json.loads((build / 'starship.cfg.json').read_text())
        variables = config.setdefault('CVars', {})
        for key in list(variables):
            if key == 'gCheckpoint' or key.startswith('gCheckpoint.'):
                del variables[key]
        variables.update(
            gLevelSelector=0, gSixDofFlight=0, gInterpolationFPS=30, gMatchRefreshRate=0,
            gVsyncEnabled=0, gOpenMenuBar=0, gNotifications=0, gDebugPause=0,
            gInvincible=1, gBolsePreview=0, gBolsePreviewLoadout=0, gRapidFire=0, gLtoCharge=0,
            gInvertYAxis=0, gHit64FalcoDead=0, gHit64SlippyDead=0, gHit64PeppyDead=0)
        config['Window'].update(Width=640, Height=480, PositionX=0, PositionY=0,
                                Fullscreen={'Enabled': False})
        controllers = config['CVars'].setdefault('gControllers', {})
        controllers['AxisDirectionMappings'] = {
            'P0-S0-D0-KB30': dict(AxisDirectionMappingClass='KeyboardKeyToAxisDirectionMapping',
                                  Direction=0, KeyboardScancode=30, Stick=0),
            'P0-S0-D1-KB32': dict(AxisDirectionMappingClass='KeyboardKeyToAxisDirectionMapping',
                                  Direction=1, KeyboardScancode=32, Stick=0),
        }
        controllers['ButtonMappings'] = {
            'P0-B4096-KB28': dict(Bitmask=4096, ButtonMappingClass='KeyboardKeyToButtonMapping',
                                 KeyboardScancode=28),
            'P0-B32768-KB45': dict(Bitmask=32768, ButtonMappingClass='KeyboardKeyToButtonMapping',
                                  KeyboardScancode=45),
        }
        (directory / 'starship.cfg.json').write_text(json.dumps(config))
        self.env = dict(os.environ, DISPLAY=display, SHIP_HOME=str(directory),
                        LIBGL_ALWAYS_SOFTWARE='1', SDL_AUDIODRIVER='dummy')
        self.log = (directory / 'runtime.log').open('w')
        self.game = subprocess.Popen([str(build / 'Starship')], cwd=directory, env=self.env,
                                     stdout=self.log, stderr=self.log, preexec_fn=allow_debugger)
        self.keyboard = Keyboard(display)
        self.samples = []

    def debug(self, commands):
        if self.game.poll() is not None:
            raise RuntimeError(f'Game exited with code {self.game.returncode}')
        script = self.directory / 'gdb-commands.txt'
        script.write_text('\n'.join([*commands, 'detach']) + '\n')
        result = subprocess.run(
            ['gdb', '-nx', '--batch', '--quiet', '-iex', 'set print thread-events off',
             '-iex', 'set debuginfod enabled off', '-p', str(self.game.pid),
             '-ex', 'thread 1', '-x', str(script)], capture_output=True, text=True, timeout=30)
        text = result.stdout + result.stderr
        with (self.directory / 'gdb.log').open('a') as stream:
            stream.write(text)
        errors = ('No symbol', 'Cannot access memory', 'Error in', 'SIGSEGV', 'Bad address',
                  'A syntax error', 'Undefined command', 'not defined')
        if result.returncode or any(error in text for error in errors):
            raise RuntimeError(text[-4000:])
        return text

    def field(self, name, kind='float', offset=0):
        return f'({{int}}&gGameState=={self.layout["GSTATE_PLAY"]} && {{int}}&gPlayState=={self.layout["PLAY_UPDATE"]} && *(void**)&gPlayer ? {{{kind}}}((char*)*(void**)&gPlayer + {self.layout["Player." + name] + offset}) : 0)'

    def state(self):
        values = {
            'frame': ('d', '{int}&gGameFrameCount'), 'cutscene': ('d', '{int}&gCsFrameCount'),
            'game': ('d', '{int}&gGameState'), 'play': ('d', '{int}&gPlayState'),
            'level': ('d', '{int}&gCurrentLevel'), 'mode': ('d', '{int}&gLevelMode'),
            'eventTimer': ('d', '{int}&gAllRangeEventTimer'),
            'spawnEvent': ('d', '{int}&gAllRangeSpawnEvent'),
            'player': ('d', self.field('state', 'int')), 'form': ('d', self.field('form', 'int')),
            'csTimer': ('d', self.field('csTimer', 'int')),
            'roll': ('f', self.field('bankAngle')), 'cameraRoll': ('f', self.field('camRoll')),
            'stickX': ('d', f'{{signed char}}((char*)&gControllerHold+{self.layout["OSContPad.stick_x"]})'),
            'buttons': ('d', f'{{unsigned short}}((char*)&gControllerHold+{self.layout["OSContPad.button"]})'),
            'playerShots': ('d', '$campaignShotCount'),
            'shootMask': ('d', '{unsigned short}&gShootButton'),
            'charge': ('d', '{int}&gChargeTimers'),
            'slippyShields': ('d', f'{{int}}((char*)&gTeamShields + 4*{self.layout["TEAM_ID_SLIPPY"]})'),
        }
        values.update(self.extra_values)
        for index, axis in enumerate('xyz'):
            values[axis] = ('f', self.field('pos', offset=index * 4))
            for point in ('eye', 'at'):
                offset = self.layout['CameraPoint.' + point] + index * 4
                values[point + axis] = ('f', self.field('cam', offset=offset))
        commands = ['set $campaignShotCount=0', 'set $campaignShotIndex=0',
                    f'while $campaignShotIndex < {self.layout["shotCount"]}',
                    f'set $campaignShot=(char*)&gPlayerShots+$campaignShotIndex*{self.layout["PlayerShot.size"]}',
                    f'if {{unsigned char}}($campaignShot+{self.layout["Object.status"]}) == {self.layout["SHOT_ACTIVE"]} && {{int}}($campaignShot+{self.layout["PlayerShot.sourceId"]}) == 0 && ({{unsigned short}}($campaignShot+{self.layout["Object.id"]}) == {self.layout["PLAYERSHOT_SINGLE_LASER"]} || {{unsigned short}}($campaignShot+{self.layout["Object.id"]}) == {self.layout["PLAYERSHOT_TWIN_LASER"]} || {{unsigned short}}($campaignShot+{self.layout["Object.id"]}) == {self.layout["PLAYERSHOT_TANK"]})',
                    'set $campaignShotCount=$campaignShotCount+1', 'end',
                    'set $campaignShotIndex=$campaignShotIndex+1', 'end']
        fmt = 'CAMPAIGN {' + ','.join('"' + key + '":%' + spec for key, (spec, _) in values.items()) + '}\n'
        commands.append('printf ' + json.dumps(fmt) + ', ' + ', '.join(expr for _, expr in values.values()))
        text = self.debug(commands)
        state = json.loads(next(line.removeprefix('CAMPAIGN ') for line in text.splitlines()
                                if line.startswith('CAMPAIGN ')))
        if any(not math.isfinite(value) for value in state.values()):
            raise AssertionError(f'Nonfinite game state {state}')
        state['sampleIndex'] = len(self.samples)
        self.samples.append(state)
        (self.directory / 'samples.json').write_text(json.dumps(self.samples, indent=2) + '\n')
        return state

    def upgrade_probe(self):
        text = self.debug(['printf "UPGRADES %d %d %d\\n", '
                           '(int)(unsigned char)Player_Uses6DOF(*(void**)&gPlayer), '
                           '(int)(unsigned char)Multilock_CanUpgrade(), '
                           '(int)CVarGetInteger("gSixDofFlight",0)'])
        row = next(line for line in text.splitlines() if line.startswith('UPGRADES '))
        return dict(zip(('uses6dof', 'canUpgrade', 'preference'), map(int, row.split()[1:])))

    def wait(self, predicate, timeout, interval=.4):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            state = self.state()
            if time.monotonic() >= getattr(self, 'next_progress', 0):
                print(f"  {self.directory.parent.name}: game={state['game']} level={state['level']} player={state['player']} frame={state['frame']}", flush=True)
                self.next_progress = time.monotonic() + 20
            if predicate(state):
                return state
            time.sleep(interval)
        raise AssertionError(f'State did not settle within {timeout}s: {self.samples[-1]}')

    def frames(self, count):
        start = self.state()
        return self.wait(lambda state: state['frame'] >= start['frame'] + count, 20)

    def close(self):
        for key in ('a', 'x'):
            self.keyboard.key(key, False)
        self.keyboard.close()
        if self.game.poll() is None:
            self.game.terminate()
            try:
                self.game.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.game.kill()
                self.game.wait(timeout=5)
        self.log.close()


def run_mission(case, build, output, layout, display, timeout):
    directory = output / case.name
    directory.mkdir(parents=True)
    session = NativeSession(build, directory / 'runtime', layout, display)
    report = {'mission': case.name, 'checks': {}, 'fixtures': [
        'Fresh private save/config; invincibility enabled to keep diagnostic attachment from causing deaths',
        'Queue the normal GSTATE_PLAY transition; shared preference probes set gSixDofFlight',
        'Keyboard a and x use real X11 input with isolated bindings',
    ], 'missionCompletion': 'not-run'}
    try:
        time.sleep(4)
        boot_deadline = time.monotonic() + 60
        while True:
            boot = session.debug(['printf "BOOT %d\\n", {int}&gGameState'])
            if f'BOOT {layout["GSTATE_TITLE"]}' in boot.splitlines():
                break
            if time.monotonic() > boot_deadline:
                raise RuntimeError('Game did not finish booting into the title screen')
            time.sleep(.5)
        if case.name == 'titania':
            session.debug([f'set {{int}}((char*)&gSavedTeamShields + 4*{layout["TEAM_ID_SLIPPY"]})=-2',
                           'set {int}&gBombCount=3'])
            report['fixtures'].append('Titania retains the missing Slippy rescue condition')
        session.debug([
            'set {unsigned char}&gVersusMode=0', 'set {int}&gPlayerNum=0',
            'set {unsigned short}&gNextLevelPhase=0',
            f'set {{int}}&gClearPlayerInfo={int(case.name != "titania")}',
            f'set {{unsigned short}}&gNextLevel={layout[case.level]}',
            f'set {{unsigned short}}&gNextGameState={layout["GSTATE_PLAY"]}'])
        active = session.wait(lambda s: s['game'] == layout['GSTATE_PLAY'] and
                              s['play'] == layout['PLAY_UPDATE'] and
                              s['player'] == layout['PLAYERSTATE_ACTIVE'] and s['csTimer'] == 0, timeout)
        assert active['level'] == layout[case.level], active
        assert active['form'] == layout[case.form], active
        assert active['mode'] == layout[case.mode], active
        if case.name == 'titania':
            assert active['slippyShields'] < 0, active
            report['checks']['rescueCondition'] = 'pass'
        assert sum((active['eye' + axis] - active['at' + axis]) ** 2 for axis in 'xyz') > 1, active
        report['checks']['naturalEntry'] = 'pass'
        report['entry'] = active
        if case.star_wolf_arrival:
            session.debug(['call (void)CVarSetInteger("gSixDofFlight",1)'])
            session.keyboard.key('a', True)
            banked_before_arrival = session.frames(20)
            session.keyboard.key('a', False)
            assert abs(angle(banked_before_arrival['roll'] - active['roll'])) > 30, banked_before_arrival
            standby = session.wait(lambda state: state['player'] == layout['PLAYERSTATE_STANDBY'], timeout)
            resumed = session.wait(lambda state: state['player'] == layout['PLAYERSTATE_ACTIVE'] and
                                   state['eventTimer'] >= state['spawnEvent'] + 300, timeout)
            resumed = session.frames(3)
            assert session.upgrade_probe()['uses6dof'], resumed
            assert abs(angle(resumed['cameraRoll'] + resumed['roll'])) < 2, resumed
            report['checks']['starWolfArrivalAndFlightResume'] = 'pass'
            report['starWolfArrival'] = dict(banked=banked_before_arrival, standby=standby, resumed=resumed)
        moving = session.frames(10)
        assert moving['frame'] > active['frame'] and moving['player'] == layout['PLAYERSTATE_ACTIVE'], moving
        report['checks']['frameProgress'] = 'pass'
        assert moving['playerShots'] == 0, moving
        session.keyboard.key('x', True)
        firing = session.wait(lambda state: state['buttons'] & 32768 and state['playerShots'] > 0, 5, interval=.02)
        session.keyboard.key('x', False)
        assert firing['buttons'] & 32768 and firing['playerShots'] > 0, firing
        report['checks']['keyboardFire'] = 'pass'
        session.debug(['call (void)CVarSetInteger("gSixDofFlight",1)'])
        if case.name == 'bolse':
            session.debug(['call (void)Bolse_StationSet6DOF(1)'])
        enabled = session.frames(3)
        arwing = case.form == 'FORM_ARWING'
        upgrades = session.upgrade_probe()
        assert bool(upgrades['uses6dof']) == arwing, upgrades
        assert bool(upgrades['canUpgrade']) == (case.name != 'aquas'), upgrades
        report['upgradeProbe'] = upgrades
        report['enabledState'] = enabled
        report['checks']['sharedUpgradeEligibility'] = 'pass'
        session.keyboard.key('a', True)
        banked = session.frames(35)
        session.keyboard.key('a', False)
        released = session.frames(3)
        held = session.frames(12)
        for sample in (enabled, banked, released, held):
            assert sample['player'] == layout['PLAYERSTATE_ACTIVE'], sample
        assert banked['stickX'] < -30, banked
        if arwing:
            assert abs(angle(banked['roll'] - enabled['roll'])) > 45, (enabled, banked)
            assert abs(angle(held['roll'] - released['roll'])) < 2, (released, held)
            assert abs(angle(held['roll'] - enabled['roll'])) > 45, (enabled, held)
            assert abs(angle(held['cameraRoll'] + held['roll'])) < 2, held
            report['checks']['retainedRollAndCamera'] = 'pass'
        else:
            assert held['form'] == layout[case.form] and not upgrades['uses6dof'], held
            assert abs(banked['x'] - enabled['x']) > 2, (enabled, banked)
            report['checks']['originalVehicleControls'] = 'pass'
        report['control'] = held
        if arwing:
            six_dof_screenshot = directory / 'six-dof.png'
            subprocess.run(['import', '-display', display, '-window', 'root', str(six_dof_screenshot)],
                           env=session.env, check=True, timeout=10)
            report['sixDofScreenshot'] = str(six_dof_screenshot)
        session.debug(['call (void)CVarSetInteger("gSixDofFlight",0)'])
        if case.name == 'bolse':
            session.debug(['call (void)Bolse_StationSet6DOF(0)'])
        restored = session.frames(4)
        restored_probe = session.upgrade_probe()
        assert not restored_probe['uses6dof'], restored_probe
        report['restoreProbe'] = restored_probe
        report['checks']['restoreStandardFlight'] = 'pass'
        screenshot = directory / 'gameplay.png'
        subprocess.run(['import', '-display', display, '-window', 'root', str(screenshot)],
                       env=session.env, check=True, timeout=10)
        from PIL import Image
        with Image.open(screenshot) as image:
            assert image.convert('RGB').getcolors(32) is None, 'Rendered frame has too few colors'
        report['checks']['renderedStage'] = 'pass'
        report['screenshot'] = str(screenshot)
        report['result'] = 'pass'
    except (AssertionError, RuntimeError, OSError, subprocess.SubprocessError, StopIteration, ValueError) as error:
        report['result'] = 'fail'
        report['error'] = str(error) or repr(error)
        report['lastState'] = session.samples[-1] if session.samples else None
    finally:
        session.close()
        (directory / 'result.json').write_text(json.dumps(report, indent=2) + '\n')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--native-build', type=Path, default=ROOT / 'build-cmake')
    parser.add_argument('--output', type=Path, default=ROOT / 'build/campaign-gameplay')
    parser.add_argument('--runtime-inputs', type=Path, help='Reuse a frozen input directory from an earlier run')
    parser.add_argument('--level', action='append', choices=['all', *(m.name for m in MISSIONS)])
    parser.add_argument('--timeout', type=float, default=180)
    args = parser.parse_args()
    build, output = args.native_build.resolve(), args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    selected = [m for m in MISSIONS if not args.level or 'all' in args.level or m.name in args.level]
    occupied = [output / case.name for case in selected if (output / case.name).exists()]
    if occupied:
        parser.error('Use a fresh output directory; existing evidence at ' + str(occupied[0]))
    layout = native_layout(build, output)
    reports = []
    snapshot = args.runtime_inputs.resolve() if args.runtime_inputs else output / 'inputs'
    if not args.runtime_inputs:
        snapshot.mkdir()
        for name in ('Starship', 'sf64.o2r', 'starship.o2r', 'gamecontrollerdb.txt',
                     'default.sav', 'starship.cfg.json'):
            shutil.copy2(build / name, snapshot / name)
        shutil.copytree(build / 'mods', snapshot / 'mods')
    inputs = {}
    for path in sorted(snapshot.rglob('*')):
        if path.is_file():
            name = path.relative_to(snapshot).as_posix()
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if not args.runtime_inputs and digest != hashlib.sha256((build / name).read_bytes()).hexdigest():
                raise RuntimeError(f'Input changed while copying {name}; use a fresh output directory')
            inputs[name] = digest
    with (output / 'xvfb.log').open('w') as log:
        server = subprocess.Popen(['Xvfb', '-displayfd', '1', '-screen', '0', '640x480x24',
                                   '-nolisten', 'tcp'], stdout=subprocess.PIPE, stderr=log, text=True)
        try:
            display = ':' + server.stdout.readline().strip()
            for case in selected:
                print('Checking ' + case.name, flush=True)
                report = run_mission(case, snapshot, output, layout, display, args.timeout)
                reports.append(report)
                status = 'fail' if any(row['result'] != 'pass' for row in reports) else (
                    'pass' if len(reports) == len(selected) else 'incomplete')
                aggregate = dict(status=status, requestedLevels=[case.name for case in selected],
                                 results=reports, executable=str(snapshot / 'Starship'),
                                 sourceNativeBuild=str(build), inputSha256=inputs,
                                 coverage='Natural default entry and active controls; full mission completion and route branches not run')
                (output / 'result.json').write_text(json.dumps(aggregate, indent=2) + '\n')
                print(report['result'].upper() + ': ' + case.name +
                      (': ' + report['error'] if 'error' in report else ''), flush=True)
        finally:
            server.terminate()
            server.wait(timeout=5)
    passed = sum(report['result'] == 'pass' for report in reports)
    print(f'{passed}/{len(reports)} campaign cases passed. Evidence in {output}', flush=True)
    return int(passed != len(reports))


if __name__ == '__main__':
    raise SystemExit(main())
