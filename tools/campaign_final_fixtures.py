"""Resolve remaining missions through their native final encounter and arena handoff."""
from bisect import bisect_left
import json
import zipfile

from campaign_allrange_fixtures import observe
from level_tool import check_resource

MISSIONS=('titania','macbeth','venom-1','venom-2')
CONSTANTS=('OBJ_BOSS_TI_GORAS','OBJ_ACTOR_MA_LOCOMOTIVE','OBJ_ACTOR_207',
    'OBJ_ACTOR_MA_RAILWAY_SIGNAL','OBJ_BOSS_VE1_GOLEMECH','ARRAY_COUNT(gActors)',
    'ARRAY_COUNT(gBosses)')
FIELDS={'Actor':('animFrame',)}
HEADERS=()

def find_object(session,typ,object_id):
    count=session.layout['ARRAY_COUNT(gActors)' if typ=='Actor' else 'ARRAY_COUNT(gBosses)']
    array='gActors' if typ=='Actor' else 'gBosses'
    layout=session.layout
    commands=['set $flowIndex=0',f'while $flowIndex<{count}',
        f'set $flowObject=(char*)&{array}+$flowIndex*{layout[typ+".size"]}+{layout[typ+".obj"]}',
        f'if {{unsigned char}}($flowObject+{layout["Object.status"]})!={layout["OBJ_FREE"]} && {{unsigned short}}($flowObject+{layout["Object.id"]})=={object_id}',
        'printf "FOUND %d %f %f %f\\n", $flowIndex, '+', '.join(
            f'{{float}}($flowObject+{layout["Object.pos"]+axis*4})' for axis in range(3)),
        'end','set $flowIndex=$flowIndex+1','end']
    rows=[line[6:].split() for line in session.debug(commands).splitlines() if line.startswith('FOUND ')]
    if not rows:
        return None
    row=rows[0]
    return dict(index=int(row[0]),x=float(row[1]),y=float(row[2]),z=float(row[3]))

def stock_record(snapshot,resource,object_id):
    with zipfile.ZipFile(snapshot/'sf64.o2r') as archive:
        records=check_resource(archive.read(resource))
    index,row=next((i,row) for i,row in enumerate(records) if row['objectId']==object_id)
    return records,index,row

def load_boss(session,snapshot,resource,constant,near=True):
    c=session.layout
    object_id=c[constant]
    existing=find_object(session,'Boss',object_id)
    if existing:
        index=existing['index']
    else:
        _,record_index,_=stock_record(snapshot,resource,object_id)
        initial=session.state()
        commands=[f'set $flowStockBoss=(char*)ResourceGetDataByName("{resource}")+{record_index}*{c["ObjectInit.size"]}',
                  'call (void)Boss_Load((void*)&gBosses,(void*)$flowStockBoss)']
        if near:
            commands.extend(session.write('Boss','obj',v,offset=c['Object.pos']+4*axis)
                            for axis,v in enumerate((initial['x'],0,initial['trueZpos']-1500)))
        session.act('Prepare stock final encounter',commands,
                    'stock resource and controlled approach; normal initializer owns encounter setup')
        index=0
    for name,field,kind,offset in (
        ('targetHealth','health','short',0),('targetState','state','short',0),
        ('targetStatus','obj','unsigned char',c['Object.status']),
    ):
        observe(session,name,'Boss',field,kind,index,offset)
    return index

def upgrades(session):
    session.act('Prepare shared gameplay upgrades',[
        'call (void)CVarSetInteger("gSixDofFlight",1)',
        'call (void)Multilock_Upgrade()','call (void)Multilock_Upgrade()',
    ],'fixture prerequisites; mission remains unresolved')

def titania(session,snapshot,timeout):
    c=session.layout
    index=load_boss(session,snapshot,'ast_titania/D_TI_6006C60','OBJ_BOSS_TI_GORAS')
    observe(session,'heartHealth','Boss','swork','short',index,2*21)
    session.extra_values['gorasInitialized']=('d','(*(void**)&D_i5_801BBEF0!=0 && *(void**)&D_i5_801BBEF4!=0)')
    encounter=session.wait(lambda s:s['targetStatus']==c['OBJ_ACTIVE'] and s['gorasInitialized'] and
                            s['heartHealth']>0,timeout)
    session.act('Expose Goras living final heart and deliver bomb damage',[
        session.write('Boss','state',7,'short',index),
        session.write('Boss','swork',7,'short',index,offset=2),
        session.write('Boss','swork',1,'short',index,offset=2*21),
        session.write('Boss','swork',1,'short',index,offset=2*29),
        'set {int}&gBossHealthBar=255',
        session.write('Boss','dmgPart',4,'short',index),
        session.write('Boss','damage',1,'short',index),
        session.write('Boss','dmgType',c['DMG_BOMB'],'signed char',index),
    ],'controlled exposed live heart; real bomb damage, rendering and dying callback own completion')
    complete=session.wait(lambda s:s['heartHealth']<=0 and s['player']==c['PLAYERSTATE_LEVEL_COMPLETE'],timeout)
    return dict(encounter=encounter,complete=complete)

def macbeth(session,snapshot,timeout,accomplished):
    c=session.layout
    if accomplished:
        resource='ast_macbeth/D_MA_6031000'
        records,index,row=stock_record(snapshot,resource,c['OBJ_ACTOR_MA_RAILWAY_SIGNAL'])
        signal=find_object(session,'Actor',c['OBJ_ACTOR_MA_RAILWAY_SIGNAL'])
        slot=signal['index'] if signal else 58
        signal_z=-row['pathDistance']-3000+row['offset']['z']
        player_z=signal_z+1000
        load=max(index+1,bisect_left([r['pathDistance'] for r in records],-player_z))
        assert load>=5 and load+50<len(records)
        commands=['set {char}((char*)&D_i5_801BE308+'+str(i)+')=1' for i in range(8)]
        commands.extend([
            f'set {{int}}&gObjectLoadIndex={load}',f'set {{float}}&gPathProgress={-player_z}',
            session.write('Player','zPath',-player_z),
            session.write('Player','pos',row['offset']['x']),
            session.write('Player','pos',player_z,offset=8),
            session.write('Player','trueZpos',player_z),
        ])
        if not signal:
            commands.extend([
                f'set $flowSignal=(char*)ResourceGetDataByName("{resource}")+{index}*{c["ObjectInit.size"]}',
                f'call (void)Actor_Load((void*)((char*)&gActors+{slot}*{c["Actor.size"]}),(void*)$flowSignal)',
            ])
        session.act('Approach stock railway signal after eight prior switches',commands,
                    'prior switches and stock approach; signal initializer and normal animation expose final switch')
        observe(session,'signalState','Actor','state','short',slot)
        encounter=session.wait(lambda s:s['signalState']==5,timeout)
        session.act('Strike the final exposed railway switch',[
            session.write('Actor','dmgPart',3,'short',slot),
            session.write('Actor','dmgType',c['DMG_BEAM'],'signed char',slot),
        ],'incoming hit result; actual railway signal owns accomplished outcome and completion')
    else:
        loco=find_object(session,'Actor',c['OBJ_ACTOR_MA_LOCOMOTIVE'])
        boss=find_object(session,'Actor',c['OBJ_ACTOR_207'])
        if not loco or not boss:
            resource='ast_macbeth/D_MA_6035920'
            session.act('Load stock final train encounter',[
                f'set $flowTrain=(char*)ResourceGetDataByName("{resource}")',
                f'call (void)Actor_Load((void*)((char*)&gActors+58*{c["Actor.size"]}),(void*)$flowTrain)',
                f'call (void)Actor_Load((void*)((char*)&gActors+59*{c["Actor.size"]}),(void*)($flowTrain+{c["ObjectInit.size"]}))',
            ],'stock locomotive and boss initialization; final signal is untouched')
            session.frames(5)
            loco=find_object(session,'Actor',c['OBJ_ACTOR_MA_LOCOMOTIVE'])
            boss=find_object(session,'Actor',c['OBJ_ACTOR_207'])
        assert loco and boss,(loco,boss)
        slot=boss['index']
        session.extra_values['trainCore']=('d','{short}((char*)&D_i5_801BE320+2*29)')
        observe(session,'trainBossState','Actor','state','short',slot)
        encounter=session.state()
        session.act('Expose the living train boss core and apply final damage',[
            session.write('Actor','state',8,'short',slot),
            'set {short}((char*)&D_i5_801BE320+2*4)=120',
            'set {short}((char*)&D_i5_801BE320+2*29)=1',
            *(session.write('Actor','obj',f'({{float}}((char*)&D_i5_801BE368+4*{i+4})+{delta})',
                            index=slot,offset=c['Object.pos']+4*i)
              for i,delta in enumerate((0,100,50))),
            session.write('Actor','damage',1,'unsigned short',slot),
            session.write('Actor','dmgType',c['DMG_BEAM'],'signed char',slot),
        ],'live exposed core and falling approach; real boss death emits train signal, locomotive owns completion')
    if not accomplished:
        session.wait(lambda s:s['trainCore']<=0,15)
    complete=session.wait(lambda s:s['player']==c['PLAYERSTATE_LEVEL_COMPLETE'],timeout)
    return dict(encounter=encounter,complete=complete)

def venom1(session,snapshot,timeout):
    c=session.layout
    index=load_boss(session,snapshot,'ast_venom_1/D_VE1_6007E74','OBJ_BOSS_VE1_GOLEMECH')
    encounter=session.wait(lambda s:s['targetStatus']==c['OBJ_ACTIVE'] and s['targetHealth']>0,timeout)
    initial=session.state()
    session.act('Expose the living Golemech core and deliver beam damage',[
        session.write('Boss','state',2,'short',index),
        session.write('Boss','health',1,'short',index),
        session.write('Boss','swork',0,'short',index,offset=2),
        session.write('Boss','obj',0,index=index,offset=c['Object.pos']+4),
        session.write('Boss','obj',initial['trueZpos']-2000,index=index,offset=c['Object.pos']+8),
        session.write('Boss','dmgPart',27,'short',index),
        session.write('Boss','damage',1,'short',index),
        session.write('Boss','dmgType',c['DMG_BEAM'],'signed char',index),
    ],'controlled live exposed core; actual damage and Golemech dying callback own phase handoff')
    interim=session.wait(lambda s:s['level']==c['LEVEL_VENOM_2'] and s['levelPhase']==2,timeout)
    arena=session.wait(lambda s:s['game']==c['GSTATE_PLAY'] and s['level']==c['LEVEL_CORNERIA'] and
                        s['levelPhase']==1 and s['play']==c['PLAY_UPDATE'] and
                        s['player']==c['PLAYERSTATE_ACTIVE'] and s['bossId']==c['OBJ_BOSS_A6_GORGON'] and
                        s['bossStatus']==c['OBJ_ACTIVE'] and s['bossHealth']==780,timeout)
    assert arena['capacity']==3,arena
    controls=session.upgrade_probe()
    assert controls['uses6dof']==controls['preference']==1,controls
    return dict(encounter=encounter,interim=interim,finalArena=arena)

def venom2(session,snapshot,timeout):
    c=session.layout
    wolf=c['AI360_WOLF']
    observe(session,'rivalStatus','Actor','obj','unsigned char',wolf,c['Object.status'])
    observe(session,'rivalHealth','Actor','health','short',wolf)
    session.extra_values['lastRivalAlive']=('d','{int}&gStarWolfTeamAlive')
    encounter=session.wait(lambda s:s['player']==c['PLAYERSTATE_ACTIVE'] and s['rivalStatus']==c['OBJ_ACTIVE'] and
        s['rivalHealth']>0 and s['eventTimer']>s['spawnEvent']+100,timeout)
    session.act('Prepare three prior rival defeats and deliver the final live rival hit',[
        *(f'set {{int}}((char*)&gStarWolfTeamAlive+4*{i})=0' for i in range(1,4)),
        *(session.write('Actor','obj',c['OBJ_FREE'],'unsigned char',wolf+i,offset=c['Object.status']) for i in range(1,4)),
        session.write('Actor','fwork',0,index=wolf,offset=4*23),
        session.write('Actor','animFrame',0,'short',wolf),
        session.write('Actor','dmgSource',c['AI360_FOX']+1,'short',wolf),
        session.write('Actor','damage',100,'unsigned short',wolf),
        session.write('Actor','dmgType',c['DMG_BEAM'],'signed char',wolf),
    ],'three prior defeats are prerequisites; actual final rival damage and event controller own completion')
    complete=session.wait(lambda s:s['player']==c['PLAYERSTATE_LEVEL_COMPLETE'] and s['lastRivalAlive']==0,timeout)
    arena=session.wait(lambda s:s['game']==c['GSTATE_PLAY'] and s['level']==c['LEVEL_CORNERIA'] and
        s['levelPhase']==1 and s['play']==c['PLAY_UPDATE'] and
        s['player']==c['PLAYERSTATE_ACTIVE'] and s['bossId']==c['OBJ_BOSS_A6_GORGON'] and
        s['bossStatus']==c['OBJ_ACTIVE'] and s['bossHealth']==780,timeout)
    assert arena['capacity']==3,arena
    controls=session.upgrade_probe()
    assert controls['uses6dof']==controls['preference']==1,controls
    return dict(encounter=encounter,complete=complete,finalArena=arena)

def resolve(session,mission,snapshot,timeout,accomplished=False):
    upgrades(session)
    if mission=='titania':
        observations=titania(session,snapshot,timeout)
    elif mission=='macbeth':
        observations=macbeth(session,snapshot,timeout,accomplished)
    elif mission=='venom-1':
        return venom1(session,snapshot,timeout)
    else:
        return venom2(session,snapshot,timeout)
    c=session.layout
    mapped=session.wait(lambda s:s['game']==c['GSTATE_MAP'] and s['missionNumber']>=1,timeout)
    status='MISSION_ACCOMPLISHED' if accomplished else 'MISSION_COMPLETE'
    planet='PLANET_AREA_6' if accomplished else 'PLANET_BOLSE'
    assert mapped['missionStatus']==c[status] and mapped['nextPlanet']==c[planet] and mapped['capacity']==3,mapped
    observations['map']=mapped
    return observations
