"""Controlled encounters for campaign boss and alternate-route checks."""
import zipfile

from level_tool import check_resource

CONSTANTS = ('OBJ_BOSS_ME_CRUSHER', 'OBJ_BOSS_SY_SHOGUN')
FIELDS = {
    'Player': ('vel', 'boostSpeed', 'sfx'),
    'PlayerSfx': ('brake', 'boost'),
    'BolseStationDockPad': ('x', 'y', 'z', 'angle'),
}
HEADERS = ('bolse_station.h',)
MISSIONS = ('meteo', 'sector-y')

ENCOUNTERS = {
    'meteo': ('ast_meteo/D_ME_6026CC4', 'OBJ_BOSS_ME_CRUSHER'),
    'sector-y': ('ast_sector_y/D_SY_602E4F4', 'OBJ_BOSS_SY_SHOGUN'),
}


def prepare_and_hit(session, mission, snapshot, timeout, accomplished=False):
    resource, boss_constant = ENCOUNTERS[mission]
    boss_id = session.layout[boss_constant]
    with zipfile.ZipFile(snapshot/'sf64.o2r') as archive:
        records = check_resource(archive.read(resource))
    index = next(i for i, row in enumerate(records) if row['objectId'] == boss_id)
    if mission == 'meteo':
        session.extra_values['crusherRightCore'] = ('d', f'{{short}}((char*)&gBosses+{session.layout["Boss.swork"]}+16)')
    session.act('Load stock '+mission+' boss encounter', [
        'call (void)CVarSetInteger("gSixDofFlight",1)',
        'call (void)Multilock_Upgrade()', 'call (void)Multilock_Upgrade()',
        f'set $flowExtraBoss=(char*)ResourceGetDataByName("{resource}")+{index}*{session.layout["ObjectInit.size"]}',
        'call (void)Boss_Load((void*)&gBosses,(void*)$flowExtraBoss)',
    ], 'fixture preparation; engine owns initialization and any all-range transition')
    encounter = session.wait(lambda state: state['bossId'] == boss_id and
                             state['bossStatus'] == session.layout['OBJ_ACTIVE'] and
                             state['player'] == session.layout['PLAYERSTATE_ACTIVE'] and
                             (state.get('crusherRightCore', 0) > 0 if mission == 'meteo' else
                              state['mode'] == session.layout['LEVELMODE_ALL_RANGE'] and state['bossHealth'] > 0),
                             timeout)
    if mission == 'meteo':
        prerequisites = [
            session.write('Boss', 'state', 9, 'short'),
            session.write('Boss', 'swork', 0, 'short', offset=14),
            session.write('Boss', 'swork', 1, 'short', offset=16),
            session.write('Boss', 'fwork', 1, offset=4*23),
        ]
        part = 7
    else:
        prerequisites = [session.write('Boss', 'health', 1, 'short'),
                         f'set {{int}}&gHitCount={100 if accomplished else 50}']
        part = 1
    session.act('Prepare vulnerable final boss component', prerequisites,
                'fixture preparation; boss remains alive and the final damage has not occurred')
    session.act('Deliver final vulnerable-component beam hit', [
        session.write('Boss', 'dmgPart', part, 'short'),
        session.write('Boss', 'damage', 1, 'short'),
        session.write('Boss', 'dmgType', session.layout['DMG_BEAM'], 'signed char'),
    ], 'incoming damage result; engine boss update owns defeat and completion')
    defeated = session.wait(lambda state: state['player'] == session.layout['PLAYERSTATE_LEVEL_COMPLETE'], timeout)
    return dict(encounter=encounter, defeated=defeated, fixtureResource=resource, fixtureRecord=index,
                evidence='real boss initialization, final damage and completion after controlled vulnerability and prior progress')


def prepare_bolse(session, snapshot, timeout):
    import math

    session.extra_values['stationEngaged'] = ('d', '{unsigned char}&sStationEngaged')
    session.extra_values['secondBackpack'] = ('d', f'{{short}}((char*)&gBosses+{session.layout["Boss.size"]+session.layout["Boss.swork"]+2*session.layout["GRANGA_BACKPACK_HP"]})')
    session.act('Enter the existing Bolse station encounter', [
        'call (void)CVarSetInteger("gSixDofFlight",1)',
        'call (void)Multilock_Upgrade()', 'call (void)Multilock_Upgrade()',
        session.write('Player', 'pos', 0),
        session.write('Player', 'pos', 0, offset=4),
        session.write('Player', 'pos', 0, offset=8),
        session.write('Player', 'trueZpos', 0),
        f'call (void)Bolse_StationConstrain((void*){session.player()})',
    ], 'fixture-assisted interior approach; real station constraints activate the encounter')
    encounter=session.wait(lambda state: state['stationEngaged'] and state['backpackHealth']>0 and
                            state['secondBackpack']>0, timeout)
    session.act('Wound both live station robots', [
        session.write('Boss', 'swork', 1, 'short', index=index,
                      offset=2*session.layout['GRANGA_BACKPACK_HP']) for index in (0,1)
    ], 'fixture preparation; both robots remain alive')
    commands=[]
    for index in (0,1):
        commands.extend([
            session.write('Boss', 'dmgPart', session.layout['GRANGA_DMG_BACKPACK'], 'short', index=index),
            session.write('Boss', 'damage', 2, 'short', index=index),
            session.write('Boss', 'dmgType', session.layout['DMG_BEAM'], 'signed char', index=index),
        ])
    session.act('Deliver final beam damage to both robots', commands,
                'incoming damage results; normal robot updates own defeat')
    cleared=session.wait(lambda state: state['backpackHealth']<=0 and state['secondBackpack']<=0, timeout)
    assert cleared['player']==session.layout['PLAYERSTATE_ACTIVE'], cleared
    raw=session.debug(['set $flowDock=(void*)Bolse_StationGetDockPad(0)',
        'printf "DOCK %f %f %f %f\\n", '+', '.join(
            f'{{float}}((char*)$flowDock+{session.layout["BolseStationDockPad."+name]})'
            for name in ('x','y','z','angle'))])
    x,y,z,angle=map(float,next(line[5:] for line in raw.splitlines() if line.startswith('DOCK ')).split())
    radians=math.radians(angle)
    session.act('Brake at the assigned docking port', [
        'set scheduler-locking on',
        session.write('Player', 'pos', x-math.sin(radians)*300),
        session.write('Player', 'pos', y+math.cos(radians)*300, offset=4),
        session.write('Player', 'pos', z, offset=8),
        session.write('Player', 'trueZpos', z),
        session.write('Player', 'baseSpeed', 20),
        session.write('Player', 'boostSpeed', 0),
        session.write('Player', 'vel', 0),
        session.write('Player', 'vel', 0, offset=4),
        session.write('Player', 'vel', 20, offset=8),
        session.write('Player', 'sfx', 1, 'unsigned char', offset=session.layout['PlayerSfx.brake']),
        session.write('Player', 'sfx', 0, 'unsigned char', offset=session.layout['PlayerSfx.boost']),
        'set {unsigned short}*(void**)&gInputHold={unsigned short}&gBrakeButton',
        *[f'call (void)Bolse_StationConstrain((void*){session.player()})' for _ in range(8)],
        'set scheduler-locking off',
    ], 'helper-driven braked docking at the actual assigned port; station logic owns capture and completion')
    complete=session.wait(lambda state: state['player']==session.layout['PLAYERSTATE_LEVEL_COMPLETE'] and state['missionStatus']==session.layout['MISSION_ACCOMPLISHED'], 15)
    continued=session.wait(lambda state: state['game']==session.layout['GSTATE_PLAY'] and
                           state['level']==session.layout['LEVEL_VENOM_1'] and
                           state['play']==session.layout['PLAY_UPDATE'],timeout)
    assert continued['missionNumber']==encounter['missionNumber']+1 and continued['capacity']==3,continued
    return dict(encounter=encounter, cleared=cleared, complete=complete, continued=continued,
                evidence='real robot damage, docking helper capture, full landing/lift sequence and direct campaign continuation')
