"""Prepare all-range objectives and let normal engine updates resolve them."""
from dataclasses import dataclass
from functools import cache
from pathlib import Path
import re

@dataclass(frozen=True)
class AllRangeScenario:
    mission: str
    outcome: str
    status: str
    next_planet: str

SCENARIOS=(
    AllRangeScenario('fortuna','success','MISSION_ACCOMPLISHED','PLANET_SOLAR'),
    AllRangeScenario('fortuna','failure','MISSION_COMPLETE','PLANET_SECTOR_X'),
    AllRangeScenario('katina','success','MISSION_ACCOMPLISHED','PLANET_SOLAR'),
    AllRangeScenario('katina','failure','MISSION_COMPLETE','PLANET_SECTOR_X'),
    AllRangeScenario('sector-z','success','MISSION_ACCOMPLISHED','PLANET_AREA_6'),
    AllRangeScenario('sector-z','failure','MISSION_COMPLETE','PLANET_BOLSE'),
)
FIELDS={'Actor':('aiType','dmgSource')}
CONSTANTS=('AI360_FOX','AI360_WOLF','AI360_ENEMY','AI360_MISSILE','OBJ_BOSS_KA_SAUCERER',
           'PLANET_SOLAR','PLANET_SECTOR_X','PLANET_AREA_6','PLANET_BOLSE')
HEADERS=()

@cache
def katina_constants():
    source=(Path(__file__).resolve().parents[1]/'src/overlays/ovl_i4/fox_ka.c').read_text()
    source=re.sub(r'/\*.*?\*/|//[^\n]*','',source,flags=re.S)
    constants={}
    for enum in ('KaBosses','KaBossSwork','KaBossFwork','KaKaSaucererStates'):
        match=re.search(r'\btypedef\s+enum\s+'+enum+r'\s*\{([^}]+)\}',source)
        if match is None:
            raise ValueError('Cannot find Katina enum '+enum)
        value=-1
        for item in match.group(1).split(','):
            item=item.strip()
            if not item:
                continue
            declaration=re.fullmatch(r'([A-Z][A-Z0-9_]*)(?:\s*=\s*(-?\d+))?',item)
            if declaration is None:
                raise ValueError('Unsupported Katina enum declaration '+item)
            name,explicit=declaration.groups()
            value=int(explicit) if explicit is not None else value+1
            constants[name]=value
    return constants

def observe(session,name,typ,field,kind,index=0,offset=0):
    array='gActors' if typ=='Actor' else 'gBosses'
    address=index*session.layout[typ+'.size']+session.layout[typ+'.'+field]+offset
    session.extra_values[name]=('f' if kind=='float' else 'd',f'{{{kind}}}((char*)&{array}+{address})')

def fortuna(session,outcome,timeout):
    c=session.layout
    wolf=c['AI360_WOLF']
    observe(session,'eventState','Actor','state','short')
    observe(session,'targetHealth','Actor','health','short',wolf)
    observe(session,'targetStatus','Actor','obj','unsigned char',wolf,c['Object.status'])
    for i in range(4):
        session.extra_values[f'wolf{i}']=('d',f'{{int}}((char*)&gStarWolfTeamAlive+4*{i})')
    initial=session.state()
    assert initial['eventState']==2 and initial['wolf0']!=0,initial
    session.act('Prepare a live final Fortuna rival after three prior defeats',[
        *(f'set {{int}}((char*)&gStarWolfTeamAlive+4*{i})=0' for i in range(1,4)),
        'set {int}&gAllRangeEventTimer=8000','call (void)ActorAllRange_SpawnStarWolf()',
        session.write('Actor','health',1 if outcome=='success' else 100,'short',wolf),
        session.write('Actor','fwork',0,index=wolf,offset=23*4),
    ],'fixture prerequisites; final rival remains alive')
    encounter=session.wait(lambda s:s['targetStatus']==c['OBJ_ACTIVE'] and s['targetHealth']>0 and s['wolf0']!=0,timeout)
    if outcome=='success':
        session.act('Deliver final Fortuna rival beam damage',[
            session.write('Actor','dmgSource',c['AI360_FOX']+1,'short',wolf),
            session.write('Actor','damage',2,'unsigned short',wolf),
            session.write('Actor','dmgType',c['DMG_BEAM'],'signed char',wolf),
        ],'incoming damage result; actual rival death owns the surviving-rival flag')
        defeated=session.wait(lambda s:s['player']==c['PLAYERSTATE_LEVEL_COMPLETE'] and
            all(s[f'wolf{i}']==0 for i in range(4)) and s['missionStatus']==c['MISSION_ACCOMPLISHED'],timeout)
    else:
        session.act('Approach the Fortuna bomb deadline with a living rival',[
            'set {int}&gAllRangeEventTimer=10099',
        ],'near-expiry prerequisite; normal timer update owns mission outcome')
        defeated=session.wait(lambda s:s['player']==c['PLAYERSTATE_LEVEL_COMPLETE'] and
            s['wolf0']!=0 and s['missionStatus']==c['MISSION_COMPLETE'],timeout)
    return dict(encounter=encounter,defeated=defeated,evidence='real final rival damage or real bomb deadline expiry')

def katina(session,outcome,timeout):
    c,k=session.layout,katina_constants()
    boss=k['KA_BOSS_SAUCERER']
    for name,field,kind,offset in (
        ('targetState','state','short',0),('targetTimer','timer_050','short',0),
        ('targetId','obj','unsigned short',c['Object.id']),
        ('targetStatus','obj','unsigned char',c['Object.status']),
        ('coreHp','swork','short',2*k['BOSS_CORE_HP']),
    ):
        observe(session,name,'Boss',field,kind,boss,offset)
    session.wait(lambda s:s['targetStatus']==c['OBJ_ACTIVE'] and s['targetId']==c['OBJ_BOSS_KA_SAUCERER'] and s['coreHp']>0,timeout)
    session.act('Prepare the exposed live Katina core and charging encounter',[
        *(session.write('Boss','swork',0,'short',boss,offset=2*k[f'BOSS_HATCH_{i}_HP']) for i in range(1,5)),
        session.write('Boss','swork',4,'short',boss,offset=2*k['BOSS_HATCH_DESTROY_COUNT']),
        session.write('Boss','state',k['SAUCERER_CS_LASER_CHARGE_END'],'short',boss),
        session.write('Boss','timer_050',1800,'short',boss),
        session.write('Boss','swork',1 if outcome=='success' else 400,'short',boss,offset=2*k['BOSS_CORE_HP']),
        session.write('Boss','fwork',200,index=boss,offset=4*k['BOSS_CORE_LEVEL']),
        session.write('Boss','fwork',200,index=boss,offset=4*k['BOSS_CORE_TARGET_LEVEL']),
        *(session.write('Boss','obj',v,index=boss,offset=c['Object.pos']+4*i) for i,v in enumerate((0,3500,0))),
    ],'fixture prerequisites; prior hatch destruction and exposed live core')
    encounter=session.state()
    assert encounter['coreHp']>0 and encounter['player']==c['PLAYERSTATE_ACTIVE'],encounter
    if outcome=='success':
        session.act('Deliver final Katina core beam damage',[
            session.write('Boss','dmgPart',4,'short',boss),
            session.write('Boss','damage',1,'short',boss),
            session.write('Boss','dmgType',c['DMG_BEAM'],'signed char',boss),
        ],'incoming damage result; actual core damage owns destruction and defeat timer')
        defeated=session.wait(lambda s:s['coreHp']<=0 and s['player']==c['PLAYERSTATE_LEVEL_COMPLETE'] and
            s['missionStatus']==c['MISSION_ACCOMPLISHED'],timeout)
    else:
        session.act('Approach the Katina charging deadline',[
            session.write('Boss','timer_050',1,'short',boss),
        ],'near-expiry prerequisite; engine starts base destruction')
        defeated=session.wait(lambda s:s['coreHp']>0 and s['player']==c['PLAYERSTATE_LEVEL_COMPLETE'],timeout)
    return dict(encounter=encounter,defeated=defeated,localConstants=k,
                evidence='real final core damage or real charge timeout and base destruction')

def sector_z(session,outcome,timeout):
    c=session.layout
    missile=c['AI360_ENEMY']
    for name,field,kind in (('targetHealth','health','short'),('targetAi','aiType','short'),('targetState','state','short')):
        observe(session,name,'Actor',field,kind,missile)
    observe(session,'targetStatus','Actor','obj','unsigned char',missile,c['Object.status'])
    session.extra_values.update(missilesDestroyed=('d','{int}&sMissileDestroyCount'),
                                greatFoxIntact=('d','{unsigned char}&gGreatFoxIntact'))
    commands=[f'call (void)SectorZ_SpawnMissile((void*)((char*)&gActors+{missile}*{c["Actor.size"]}),0)']
    if outcome=='success':
        commands+=['set {int}&sMissileDestroyCount=5',session.write('Actor','health',1,'short',missile)]
    session.act('Prepare final Sector Z missile',commands,
                'stock missile spawn; success fixture seeds five prior interceptions')
    encounter=session.wait(lambda s:s['targetStatus']==c['OBJ_ACTIVE'] and s['targetAi']==c['AI360_MISSILE'] and
                            s['targetHealth']>0 and s['greatFoxIntact']!=0,timeout)
    if outcome=='success':
        commands=[session.write('Actor','dmgSource',c['AI360_FOX']+1,'short',missile),
                  session.write('Actor','damage',2,'unsigned short',missile),
                  session.write('Actor','dmgType',c['DMG_BEAM'],'signed char',missile)]
        session.act('Deliver final Sector Z missile beam damage',commands,
                    'actual damage handler owns sixth interception and mission completion')
        defeated=session.wait(lambda s:s['missilesDestroyed']==6 and s['greatFoxIntact']!=0 and
                                s['player']==c['PLAYERSTATE_LEVEL_COMPLETE'],timeout)
    else:
        commands=[]
        for axis,displacement in enumerate((400,100,0)):
            offset=c['Boss.obj']+c['Object.pos']+4*axis
            value=f'({{float}}((char*)&gBosses+{offset})+{displacement})'
            commands.append(session.write('Actor','obj',value,index=missile,offset=c['Object.pos']+4*axis))
        session.act('Place living Sector Z missile on its final approach',commands,
                    'position prerequisite; missile update owns impact and Great Fox damage')
        defeated=session.wait(lambda s:s['greatFoxIntact']==0 and s['player']==c['PLAYERSTATE_LEVEL_COMPLETE'],timeout)
        assert defeated['missilesDestroyed']==encounter['missilesDestroyed'],defeated
    return dict(encounter=encounter,defeated=defeated,evidence='actual missile damage or impact resolves the objective')

RESOLVERS={'fortuna':fortuna,'katina':katina,'sector-z':sector_z}

def prepare_and_resolve(session,mission,outcome,snapshot,timeout):
    if not any((s.mission,s.outcome)==(mission,outcome) for s in SCENARIOS):
        raise ValueError(f'Unsupported objective {mission}/{outcome}')
    session.act('Prepare shared gameplay upgrades',[
        'call (void)CVarSetInteger("gSixDofFlight",1)',
        'call (void)Multilock_Upgrade()','call (void)Multilock_Upgrade()',
    ],'shared upgrade setup; objective remains unresolved')
    return RESOLVERS[mission](session,outcome,timeout)
