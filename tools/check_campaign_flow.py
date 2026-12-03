#!/usr/bin/env python3
"""Verify fixture-assisted mission transitions in the running native engine."""
import argparse
from bisect import bisect_left
from dataclasses import dataclass
from enum import Enum
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import time
import zipfile

from check_campaign_gameplay import MISSIONS, NativeSession, ROOT, native_layout
from level_tool import check_resource
import campaign_extra_fixtures as extra_bosses
import campaign_boss_fixtures as rail_bosses
import campaign_allrange_fixtures as objectives
from campaign_gameover_fixture import run_last_life
import campaign_final_fixtures as final_missions
import campaign_finale_fixture as finale


class FlowKind(Enum):
    CHECKPOINT_RETRY = 'checkpoint-retry'
    GRANGA_COMPLETE = 'granga-complete'
    WARP_ROUTE = 'warp-route'
    BOSS_COMPLETE = 'boss-complete'
    BOSS_ACCOMPLISHED = 'boss-accomplished'
    STATION_COMPLETE = 'station-complete'
    OBJECTIVE_SUCCESS = 'objective-success'
    OBJECTIVE_FAILURE = 'objective-failure'
    LAST_LIFE = 'last-life'
    FINALE_COMPLETE = 'finale-complete'
    FINALE_LAST_LIFE = 'finale-last-life'


@dataclass(frozen=True)
class MissionScenario:
    mission: str
    kind: FlowKind


RESOURCES = {
    'corneria': 'ast_corneria/aCoOnRailsLevelObjects',
    'meteo': 'ast_meteo/D_ME_6026CC4',
    'sector-x': 'ast_sector_x/D_SX_602A164',
    'area-6': 'ast_area_6/D_A6_6023F64',
    'sector-y': 'ast_sector_y/D_SY_602E4F4',
    'venom-1': 'ast_venom_1/D_VE1_6007E74',
    'solar': 'ast_solar/D_SO_601F234',
    'zoness': 'ast_zoness/D_ZO_6026714',
    'macbeth': 'ast_macbeth/D_MA_6031000',
    'titania': 'ast_titania/D_TI_6006C60',
    'aquas': 'ast_aquas/D_AQ_602E5C8',
}
FIELDS = {
    'Player': ('trueZpos', 'zPath', 'shields', 'heal', 'hitTimer', 'mercyTimer', 'csState', 'baseSpeed', 'camDist'),
    'Item': ('obj', 'state', 'collected', 'playerNum', 'timer_4A'),
    'Object': ('pos',),
    'ObjectInit': ('id',),
    'Boss': ('obj', 'info', 'index', 'state', 'health', 'swork', 'fwork', 'dmgType', 'dmgPart', 'damage',
             'timer_050', 'timer_052', 'timer_056', 'timer_05A'),
    'Actor': ('obj', 'state', 'health', 'animFrame', 'aiType', 'dmgSource', 'iwork', 'fwork', 'dmgType', 'dmgPart', 'damage', 'timer_0BC', 'timer_0BE'),
}
CONSTANTS = (
    'OBJ_ITEM_CHECKPOINT', 'OBJ_BOSS_CO_GRANGA', 'OBJ_ACTIVE', 'OBJ_FREE',
    'PLAYERSTATE_DOWN', 'PLAYERSTATE_NEXT', 'PLAYERSTATE_LEVEL_COMPLETE', 'PLAYERSTATE_START_360',
    'GSTATE_MAP', 'GSTATE_GAME_OVER', 'GSTATE_ENDING', 'MISSION_COMPLETE',
    'MISSION_ACCOMPLISHED', 'MISSION_WARP', 'PLANET_METEO', 'GRANGA_BACKPACK_HP',
    'GRANGA_DMG_BACKPACK', 'DMG_BEAM', 'LASERS_HYPER', 'LASERS_SINGLE',
    'OBJ_ITEM_METEO_WARP', 'OBJ_ITEM_PATH_SPLIT_X', 'PLAYERSTATE_ENTER_WARP_ZONE', 'PLANET_KATINA',
    'PLANET_FORTUNA', 'PLANET_AQUAS', 'PLANET_MACBETH', 'PLANET_ZONESS', 'PLANET_SECTOR_Z', 'MAP_GAME_OVER',
)


def scenarios():
    return tuple(MissionScenario(name, FlowKind.CHECKPOINT_RETRY) for name in RESOURCES) + (
        MissionScenario('corneria', FlowKind.GRANGA_COMPLETE),
        MissionScenario('corneria', FlowKind.FINALE_COMPLETE),
        MissionScenario('corneria', FlowKind.FINALE_LAST_LIFE),
        MissionScenario('venom-2', FlowKind.FINALE_LAST_LIFE),
        MissionScenario('meteo', FlowKind.WARP_ROUTE),
        MissionScenario('meteo', FlowKind.BOSS_COMPLETE),
        MissionScenario('sector-y', FlowKind.BOSS_COMPLETE),
        MissionScenario('sector-y', FlowKind.BOSS_ACCOMPLISHED),
        MissionScenario('bolse', FlowKind.STATION_COMPLETE),
        MissionScenario('area-6', FlowKind.BOSS_COMPLETE),
        MissionScenario('sector-x', FlowKind.BOSS_ACCOMPLISHED),
        MissionScenario('solar', FlowKind.BOSS_COMPLETE),
        MissionScenario('zoness', FlowKind.BOSS_ACCOMPLISHED),
        MissionScenario('aquas', FlowKind.BOSS_COMPLETE),
        MissionScenario('aquas', FlowKind.LAST_LIFE),
        MissionScenario('titania', FlowKind.BOSS_COMPLETE),
        MissionScenario('macbeth', FlowKind.BOSS_COMPLETE),
        MissionScenario('macbeth', FlowKind.BOSS_ACCOMPLISHED),
        MissionScenario('venom-1', FlowKind.BOSS_COMPLETE),
        MissionScenario('venom-2', FlowKind.BOSS_COMPLETE),
        *(MissionScenario(row.mission,FlowKind.OBJECTIVE_SUCCESS if row.outcome=='success' else FlowKind.OBJECTIVE_FAILURE)
          for row in objectives.SCENARIOS),
    )


def freeze_inputs(build, output, existing):
    if existing:
        snapshot = existing.resolve()
    else:
        snapshot = output / 'inputs'
        snapshot.mkdir()
        for name in ('Starship', 'sf64.o2r', 'starship.o2r', 'gamecontrollerdb.txt',
                     'default.sav', 'starship.cfg.json'):
            shutil.copy2(build / name, snapshot / name)
        shutil.copytree(build / 'mods', snapshot / 'mods')
    manifest = {path.relative_to(snapshot).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                for path in sorted(snapshot.rglob('*')) if path.is_file()}
    if not existing:
        assert all(hashlib.sha256((build / name).read_bytes()).hexdigest() == digest
                   for name, digest in manifest.items()), 'Inputs changed during snapshot'
    return snapshot, manifest


class FlowSession(NativeSession):
    def __init__(self, build, directory, layout, display):
        self.events = []
        values = {
            'lives': ('d', '{short}&gLifeCount'),
            'savedIndex': ('d', '{int}&gSavedObjectLoadIndex'),
            'savedPath': ('f', '{float}&gSavedPathProgress'),
            'path': ('f', '{float}&gPathProgress'),
            'loadIndex': ('d', '{int}&gObjectLoadIndex'),
            'savedHits': ('d', '{int}&gSavedHitCount'),
            'hits': ('d', '{int}&gHitCount'),
            'levelPhase': ('d', '{int}&gLevelPhase'),
            'missionStatus': ('d', '{unsigned char}&gMissionStatus'),
            'missionNumber': ('d', '{int}&gMissionNumber'),
            'nextPlanet': ('d', '{int}&sNextPlanetId'),
            'mapState': ('d', '{int}&gMapState'),
            'mapMode': ('d', '{int}&sMapState'),
            'lastGame': ('d', '{unsigned short}&gLastGameState'),
            'capacity': ('d', '{int}&gMultilockCapacity'),
            'rings': ('d', '{int}&gRingPassCount'),
        }
        for name, kind in (('shields', 'int'), ('heal', 'int'), ('csState', 'int')):
            values[name] = ('d', f'({{int}}&gGameState=={layout["GSTATE_PLAY"]} && {{int}}&gPlayState=={layout["PLAY_UPDATE"]} && *(void**)&gPlayer ? {{{kind}}}((char*)*(void**)&gPlayer+{layout["Player."+name]}) : 0)')
        for name in ('trueZpos', 'camDist'):
            values[name] = ('f', f'({{int}}&gGameState=={layout["GSTATE_PLAY"]} && {{int}}&gPlayState=={layout["PLAY_UPDATE"]} && *(void**)&gPlayer ? {{float}}((char*)*(void**)&gPlayer+{layout["Player."+name]}) : 0)')
        for name, kind, offset in (('status', 'unsigned char', layout['Object.status']),
                                   ('collected', 'signed char', layout['Item.collected']),
                                   ('z', 'float', layout['Object.pos']+8)):
            values['item'+name.title()] = ('f' if kind=='float' else 'd', f'{{{kind}}}((char*)&gItems+{offset})')
        for name, kind, spec in (('state', 'short', 'd'), ('health', 'short', 'd')):
            values['boss'+name.title()] = (spec, f'{{{kind}}}((char*)&gBosses+{layout["Boss."+name]})')
        values['bossId'] = ('d', f'{{unsigned short}}((char*)&gBosses+{layout["Object.id"]})')
        values['bossStatus'] = ('d', f'{{unsigned char}}((char*)&gBosses+{layout["Object.status"]})')
        values['backpackHealth'] = ('d', f'{{short}}((char*)&gBosses+{layout["Boss.swork"]}+2*{layout["GRANGA_BACKPACK_HP"]})')
        super().__init__(build, directory, layout, display, extra_values=values)

    def player(self):
        return '(char*)*(void**)&gPlayer'

    def write(self, typ, field, value, kind='float', index=0, offset=0):
        address = self.player() if typ == 'Player' else f'((char*)&g{typ}es+{index}*{self.layout[typ+".size"]})'
        if typ == 'Item':
            address = f'((char*)&gItems+{index}*{self.layout["Item.size"]})'
        if typ == 'Actor':
            address = f'((char*)&gActors+{index}*{self.layout["Actor.size"]})'
        return f'set {{{kind}}}({address}+{self.layout[typ+"."+field]+offset})={value}'

    def act(self, label, commands, evidence):
        before = self.state()
        self.debug(commands)
        after = self.state()
        self.events.append(dict(label=label, evidence=evidence, commands=commands, before=before, after=after))
        (self.directory / 'events.json').write_text(json.dumps(self.events, indent=2)+'\n')
        return after

    def launch(self, mission, timeout):
        time.sleep(4)
        deadline = time.monotonic()+60
        while True:
            text = self.debug(['printf "BOOT %d\\n", {int}&gGameState'])
            if f'BOOT {self.layout["GSTATE_TITLE"]}' in text.splitlines():
                break
            if time.monotonic()>deadline:
                raise RuntimeError('Native game did not finish booting')
            time.sleep(.4)
        case = next(case for case in MISSIONS if case.name == mission)
        if mission == 'titania':
            self.debug([f'set {{int}}((char*)&gSavedTeamShields+4*{self.layout["TEAM_ID_SLIPPY"]})=-2',
                        'set {int}&gBombCount=3'])
        self.debug([
            'set {unsigned char}&gVersusMode=0', 'set {int}&gPlayerNum=0',
            'set {unsigned short}&gNextLevelPhase=0',
            f'set {{int}}&gClearPlayerInfo={int(mission != "titania")}',
            f'set {{unsigned short}}&gNextLevel={self.layout[case.level]}',
            f'set {{unsigned short}}&gNextGameState={self.layout["GSTATE_PLAY"]}',
        ])
        state = self.wait(lambda s: s['game']==self.layout['GSTATE_PLAY'] and
                          s['play']==self.layout['PLAY_UPDATE'] and
                          s['player']==self.layout['PLAYERSTATE_ACTIVE'] and s['csTimer']==0, timeout)
        assert state['form']==self.layout[case.form], state
        return state

    def capture(self, path):
        subprocess.run(['import', '-display', self.env['DISPLAY'], '-window', 'root', str(path)],
                       check=True, env=self.env, timeout=10)


def checkpoint_retry(session, mission, snapshot, timeout):
    resource = RESOURCES[mission]
    with zipfile.ZipFile(snapshot/'sf64.o2r') as archive:
        records = check_resource(archive.read(resource))
    checkpoint_index, record = next((i, row) for i, row in enumerate(records)
                                    if row['objectId']==session.layout['OBJ_ITEM_CHECKPOINT'])
    checkpoint_z = -record['pathDistance']-3000+record['offset']['z']
    player_z = checkpoint_z+1000
    load_index = max(checkpoint_index+1, bisect_left([row['pathDistance'] for row in records], -player_z))
    assert 40<=load_index<len(records)
    initial = session.state()
    assert initial['savedIndex']==0
    session.act('Prepare existing checkpoint approach', [
        'call (void)CVarSetInteger("gSixDofFlight",1)',
        'call (void)Multilock_Upgrade()', 'call (void)Multilock_Upgrade()',
        f'set {{int}}&gObjectLoadIndex={load_index}',
        f'set {{float}}&gPathProgress={-player_z}',
        session.write('Player','zPath',-player_z),
        session.write('Player','pos',record['offset']['x']),
        session.write('Player','pos',record['offset']['y']-(40 if initial['form']==session.layout['FORM_LANDMASTER'] else 0),offset=4),
        session.write('Player','pos',player_z-initial['camDist'],offset=8), session.write('Player','trueZpos',player_z),
        'set {int}&gHitCount=27',
        f'set $flowCheckpoint=(char*)ResourceGetDataByName("{resource}")+{checkpoint_index}*{session.layout["ObjectInit.size"]}',
        'call (void)Item_Load((void*)&gItems,(void*)$flowCheckpoint)',
    ], 'fixture preparation; saved checkpoint and item collected flag are untouched')
    if initial['form']==session.layout['FORM_LANDMASTER']:
        session.act('Place tank hitbox at the stock checkpoint', [
            'set scheduler-locking on',
            'call (void)Item_Update((void*)&gItems)',
            session.write('Player','pos',record['offset']['x']),
            session.write('Player','pos',record['offset']['y']-40,offset=4),
            session.write('Player','pos',checkpoint_z-initial['camDist'],offset=8),
            session.write('Player','trueZpos',checkpoint_z),
            f'call (void)Player_UpdateHitbox((void*){session.player()})',
            f'call (void)Player_CheckItemCollect((void*){session.player()})',
            'set scheduler-locking off',
        ], 'helper-driven hitbox collision at stock height; collected flag remains owned by Player_CheckItemCollect')
    saved = session.wait(lambda s: s['savedIndex']>=40 and s['savedPath']>0, timeout)
    assert abs(saved['savedPath']-(-checkpoint_z-250))<1, saved
    assert saved['savedHits']==27, saved
    assert saved['capacity']==(1 if initial['form']==session.layout['FORM_BLUE_MARINE'] else 3), saved
    session.wait(lambda s: s['heal']==0, 15)
    before_damage = session.state()
    session.act('Apply fatal damage to a wounded player', [
        'call (void)CVarSetInteger("gInvincible",0)',
        session.write('Player','shields',1,'int'),
        session.write('Player','mercyTimer',0,'int'),
        'set {int}&gHasShield=0',
        f'call (void)Player_ApplyDamage((void*){session.player()},0,8)',
    ], 'helper-driven incoming damage; engine performs death and retry')
    down = session.wait(lambda s: s['player'] in (session.layout['PLAYERSTATE_DOWN'], session.layout['PLAYERSTATE_NEXT']) or s['lives']<before_damage['lives'], 15)
    retried = session.wait(lambda s: s['game']==session.layout['GSTATE_PLAY'] and
                           s['play']==session.layout['PLAY_UPDATE'] and
                           s['player']==session.layout['PLAYERSTATE_ACTIVE'] and
                           s['lives']==before_damage['lives']-1, timeout)
    assert retried['savedIndex']==saved['savedIndex'], retried
    assert abs(retried['savedPath']-saved['savedPath'])<1, retried
    assert 0<=retried['path']-saved['savedPath']<1800, retried
    assert retried['capacity']==1 and retried['hits']==saved['savedHits'], retried
    upgrades=session.upgrade_probe()
    assert upgrades['preference']==1 and upgrades['uses6dof']==int(initial['form']==session.layout['FORM_ARWING']), upgrades
    return dict(checkpoint=saved, damage=before_damage, down=down, retried=retried,
                fixtureResource=resource, fixtureRecord=checkpoint_index,
                evidence='real pickup/collision and engine death/retry after controlled approach and incoming damage')


def granga_complete(session, snapshot, timeout):
    with zipfile.ZipFile(snapshot/'sf64.o2r') as archive:
        records=check_resource(archive.read('ast_corneria/aCoOnRailsLevelObjects'))
    boss_index=next(i for i,row in enumerate(records) if row['objectId']==session.layout['OBJ_BOSS_CO_GRANGA'])
    session.act('Prepare Corneria boss encounter', [
        'call (void)CVarSetInteger("gSixDofFlight",1)',
        'call (void)Multilock_Upgrade()', 'call (void)Multilock_Upgrade()',
        'set $flowBossList=(char*)ResourceGetDataByName("ast_corneria/aCoOnRailsLevelObjects")',
        f'call (void)Boss_Load((void*)&gBosses,(void*)($flowBossList+{boss_index}*{session.layout["ObjectInit.size"]}))',
    ], 'fixture preparation; real Granga initialization requests the all-range transition')
    encounter = session.wait(lambda s: s['mode']==session.layout['LEVELMODE_ALL_RANGE'] and
                             s['player']==session.layout['PLAYERSTATE_ACTIVE'] and
                             s['bossId']==session.layout['OBJ_BOSS_CO_GRANGA'] and
                             s['backpackHealth']>0, timeout)
    session.act('Expose low-health backpack', [
        session.write('Boss','swork',1,'short',offset=2*session.layout['GRANGA_BACKPACK_HP']),
    ], 'fixture preparation; boss is alive')
    session.act('Deliver final backpack beam hit', [
        session.write('Boss','dmgPart',session.layout['GRANGA_DMG_BACKPACK'],'short'),
        session.write('Boss','damage',2,'short'),
        session.write('Boss','dmgType',session.layout['DMG_BEAM'],'signed char'),
    ], 'incoming damage result; normal Boss_Update performs defeat')
    defeated = session.wait(lambda s: s['player']==session.layout['PLAYERSTATE_LEVEL_COMPLETE'] and
                            s['backpackHealth']<=0, 15)
    mapped = session.wait(lambda s: s['game']==session.layout['GSTATE_MAP'] and
                          s['mapState']>=2 and s['missionNumber']>=1, timeout)
    assert mapped['missionStatus']==session.layout['MISSION_COMPLETE'], mapped
    assert mapped['nextPlanet']==session.layout['PLANET_METEO'], mapped
    assert mapped['capacity']==3, mapped
    return dict(encounter=encounter, defeated=defeated, map=mapped,
                evidence='real boss damage, defeat, full completion dispatch and map route after controlled encounter setup')



def meteo_warp(session, snapshot, timeout):
    resource=RESOURCES['meteo']
    with zipfile.ZipFile(snapshot/'sf64.o2r') as archive:
        records=check_resource(archive.read(resource))
        warp_records=check_resource(archive.read('ast_meteo/D_ME_602B148'))
    ring_index,ring=next((i,r) for i,r in reversed(list(enumerate(records)))
                        if r['objectId']==session.layout['OBJ_ITEM_METEO_WARP'])
    ring_z=-ring['pathDistance']-3000+ring['offset']['z']
    approach_z=ring_z+1000
    initial=session.state()
    index=max(ring_index+1,bisect_left([r['pathDistance'] for r in records],-approach_z))
    session.act('Approach the seventh stock warp ring after six prior rings',[
        'call (void)CVarSetInteger("gSixDofFlight",1)',
        'call (void)Multilock_Upgrade()', 'call (void)Multilock_Upgrade()',
        'set {int}&gRingPassCount=6',
        f'set {{int}}&gObjectLoadIndex={index}',
        f'set {{float}}&gPathProgress={-approach_z}',
        session.write('Player','zPath',-approach_z),
        session.write('Player','pos',ring['offset']['x']),
        session.write('Player','pos',ring['offset']['y'],offset=4),
        session.write('Player','pos',approach_z-initial['camDist'],offset=8),
        session.write('Player','trueZpos',approach_z),
        f'set $flowRing=(char*)ResourceGetDataByName("{resource}")+{ring_index}*{session.layout["ObjectInit.size"]}',
        'call (void)Item_Load((void*)&gItems,(void*)$flowRing)',
    ],'fixture preparation; six prior rings are seeded, final ring uses real collection')
    entered=session.wait(lambda r:r['player']==session.layout['PLAYERSTATE_ENTER_WARP_ZONE'],timeout)
    assert entered['rings']==7 and entered['missionStatus']==session.layout['MISSION_WARP'],entered
    warp=session.wait(lambda r:r['levelPhase']==1 and r['player']==session.layout['PLAYERSTATE_ACTIVE'],timeout)
    assert warp['savedIndex']==0 and warp['capacity']==3,warp
    end_index,end=next((i,r) for i,r in enumerate(warp_records)
                       if r['objectId']==session.layout['OBJ_ITEM_PATH_SPLIT_X'])
    end_path=end['pathDistance']-1000
    session.act('Approach the stock warp-zone endpoint',[
        f'set {{int}}&gObjectLoadIndex={end_index}',
        f'set {{float}}&gPathProgress={end_path}',
        session.write('Player','zPath',end_path),
        session.write('Player','pos',-end_path,offset=8),
        session.write('Player','trueZpos',-end_path),
    ],'fixture preparation; normal object loading and path-change action own completion')
    complete=session.wait(lambda r:r['player']==session.layout['PLAYERSTATE_LEVEL_COMPLETE'],timeout)
    mapped=session.wait(lambda r:r['game']==session.layout['GSTATE_MAP'] and r['missionNumber']>=1,timeout)
    assert mapped['missionStatus']==session.layout['MISSION_WARP'],mapped
    assert mapped['nextPlanet']==session.layout['PLANET_KATINA'] and mapped['capacity']==3,mapped
    return dict(entered=entered,warp=warp,complete=complete,map=mapped,
                evidence='final real warp-ring pickup, phase change, stock endpoint action and full map dispatch after controlled prior progress')



def boss_complete(session, case, snapshot, timeout):
    if case.mission in final_missions.MISSIONS:
        return final_missions.resolve(session,case.mission,snapshot,timeout,
            accomplished=case.kind is FlowKind.BOSS_ACCOMPLISHED)
    if case.mission in extra_bosses.MISSIONS:
        observations=extra_bosses.prepare_and_hit(session,case.mission,snapshot,timeout,
            accomplished=case.kind is FlowKind.BOSS_ACCOMPLISHED)
    else:
        observations=rail_bosses.prepare_and_hit(session,case.mission,snapshot,timeout)
    if case.mission=='area-6':
        destination=session.wait(lambda state:state['game']==session.layout['GSTATE_PLAY'] and
            state['level']==session.layout['LEVEL_VENOM_2'] and state['play']==session.layout['PLAY_UPDATE'],timeout)
        assert destination['capacity']==3 and destination['missionNumber']==1,destination
        observations['continued']=destination
        return observations
    routes={
        'meteo':'PLANET_FORTUNA',
        'sector-y':'PLANET_AQUAS' if case.kind is FlowKind.BOSS_ACCOMPLISHED else 'PLANET_KATINA',
        'sector-x':'PLANET_MACBETH',
        'solar':'PLANET_MACBETH',
        'zoness':'PLANET_SECTOR_Z',
        'aquas':'PLANET_ZONESS',
    }
    mapped=session.wait(lambda state:state['game']==session.layout['GSTATE_MAP'] and
                         state['missionNumber']>=1,timeout)
    status='MISSION_ACCOMPLISHED' if case.kind is FlowKind.BOSS_ACCOMPLISHED else 'MISSION_COMPLETE'
    assert mapped['missionStatus']==session.layout[status] and mapped['nextPlanet']==session.layout[routes[case.mission]],mapped
    assert mapped['capacity']==(1 if case.mission=='aquas' else 3),mapped
    observations['map']=mapped
    return observations


def objective_complete(session,case,snapshot,timeout):
    outcome='success' if case.kind is FlowKind.OBJECTIVE_SUCCESS else 'failure'
    expectation=next(row for row in objectives.SCENARIOS if (row.mission,row.outcome)==(case.mission,outcome))
    observations=objectives.prepare_and_resolve(session,case.mission,outcome,snapshot,timeout)
    mapped=session.wait(lambda state:state['game']==session.layout['GSTATE_MAP'] and state['missionNumber']>=1,timeout)
    assert mapped['missionStatus']==session.layout[expectation.status],mapped
    assert mapped['nextPlanet']==session.layout[expectation.next_planet] and mapped['capacity']==3,mapped
    observations['map']=mapped
    return observations


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--native-build',type=Path,default=ROOT/'build-cmake')
    parser.add_argument('--runtime-inputs',type=Path)
    parser.add_argument('--output',type=Path,default=ROOT/'build/mission-flow')
    parser.add_argument('--level',action='append',choices=[case.name for case in MISSIONS])
    parser.add_argument('--scenario',choices=[kind.value for kind in FlowKind])
    parser.add_argument('--timeout',type=float,default=180)
    args=parser.parse_args()
    build,output=args.native_build.resolve(),args.output.resolve()
    output.mkdir(parents=True,exist_ok=True)
    selected=[case for case in scenarios() if (not args.level or case.mission in args.level) and
              (not args.scenario or case.kind.value==args.scenario)]
    if not selected:
        parser.error('No matching mission scenarios')
    if any((output/(case.mission+'-'+case.kind.value)).exists() for case in selected):
        parser.error('Use a fresh output directory')
    layout=native_layout(build,output,extra_fields={**FIELDS, **{typ:tuple(dict.fromkeys((*FIELDS.get(typ,()),*names))) for typ,names in extra_bosses.FIELDS.items()}},extra_constants=CONSTANTS+extra_bosses.CONSTANTS+rail_bosses.CONSTANTS+objectives.CONSTANTS+final_missions.CONSTANTS+finale.CONSTANTS,extra_headers=('fox_co.h','fox_map.h')+extra_bosses.HEADERS)
    snapshot,manifest=freeze_inputs(build,output,args.runtime_inputs)
    reports=[]
    def interrupted(signum,frame):
        raise KeyboardInterrupt()
    signal.signal(signal.SIGTERM,interrupted)
    with (output/'xvfb.log').open('w') as log:
        server=subprocess.Popen(['Xvfb','-displayfd','1','-screen','0','640x480x24','-nolisten','tcp'],
                                stdout=subprocess.PIPE,stderr=log,text=True)
        try:
            display=':'+server.stdout.readline().strip()
            for case in selected:
                name=case.mission+'-'+case.kind.value
                directory=output/name
                directory.mkdir()
                print('Checking '+name,flush=True)
                session=FlowSession(snapshot,directory/'runtime',layout,display)
                report=dict(scenario=name,mission=case.mission,result='incomplete',naturalPlaythrough=False)
                try:
                    report['entry']=session.launch(case.mission,args.timeout)
                    if case.kind is FlowKind.CHECKPOINT_RETRY:
                        report['observations']=checkpoint_retry(session,case.mission,snapshot,args.timeout)
                    elif case.kind is FlowKind.GRANGA_COMPLETE:
                        report['observations']=granga_complete(session,snapshot,args.timeout)
                    elif case.kind is FlowKind.WARP_ROUTE:
                        report['observations']=meteo_warp(session,snapshot,args.timeout)
                    elif case.kind is FlowKind.FINALE_LAST_LIFE:
                        report["observations"]=finale.gameover(session,snapshot,args.timeout)
                    elif case.kind is FlowKind.FINALE_COMPLETE:
                        report["observations"]=finale.run(session,snapshot,args.timeout)
                    elif case.kind is FlowKind.LAST_LIFE:
                        report['observations']=run_last_life(session,snapshot,args.timeout)
                    elif case.kind is FlowKind.STATION_COMPLETE:
                        report['observations']=extra_bosses.prepare_bolse(session,snapshot,args.timeout)
                    elif case.kind in (FlowKind.OBJECTIVE_SUCCESS,FlowKind.OBJECTIVE_FAILURE):
                        report['observations']=objective_complete(session,case,snapshot,args.timeout)
                    else:
                        report['observations']=boss_complete(session,case,snapshot,args.timeout)
                    session.capture(directory/'result.png')
                    report['result']='pass'
                except (AssertionError,RuntimeError,OSError,ValueError,StopIteration,subprocess.SubprocessError) as error:
                    report['result']='fail'
                    report['error']=str(error) or repr(error)
                    report['lastState']=session.samples[-1] if session.samples else None
                finally:
                    session.close()
                    report['events']=session.events
                    (directory/'result.json').write_text(json.dumps(report,indent=2)+'\n')
                    reports.append(report)
                    status='fail' if any(row['result']!='pass' for row in reports) else (
                        'pass' if len(reports)==len(selected) else 'incomplete')
                    (output/'result.json').write_text(json.dumps(dict(status=status,results=reports,
                        requestedScenarios=[c.mission+'-'+c.kind.value for c in selected],
                        inputSha256=manifest,fixtureAssisted=True),indent=2)+'\n')
                print(report['result'].upper()+': '+name+(': '+report['error'] if 'error' in report else ''),flush=True)
        finally:
            server.terminate()
            server.wait(timeout=5)
    return int(any(report['result']!='pass' for report in reports))


if __name__=='__main__':
    raise SystemExit(main())
