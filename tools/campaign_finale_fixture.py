"""Verify the real Pigma Gorgon finale and native retry/ending."""
from campaign_allrange_fixtures import observe
CONSTANTS = ('PLAYERSTATE_LEVEL_INTRO','SURFACE_WATER','SAVE_SLOT_VENOM_1','SAVE_SLOT_VENOM_2','offsetof(SaveFile, save.data.planet)')

def status(session):
    output=session.debug(['printf "FINALE %d %d\\n", (int)(unsigned char)Finale_Completed(), (int)CVarGetInteger("gSixDofFlight",0)'])
    row=next(line.split()[1:] for line in output.splitlines() if line.startswith('FINALE '))
    return dict(zip(('completed','sixDofPreference'),map(int,row)))

def active(session,s):
    c=session.layout
    return (s['game']==c['GSTATE_PLAY'] and s['play']==c['PLAY_UPDATE'] and s['level']==c['LEVEL_CORNERIA']
        and s['levelPhase']==1 and s['player']==c['PLAYERSTATE_ACTIVE'] and s['bossId']==c['OBJ_BOSS_A6_GORGON']
        and s['bossStatus']==c['OBJ_ACTIVE'] and s['bossHealth']==780)

def run(session,snapshot,timeout):
    c=session.layout
    session.extra_values.update({
        'gorgonFrame':('d','{int}&gBossFrameCount'),
        'gorgonDeathFrame':('d','{int}&gA6GorgonCsFrameCount'),
        'groundSurface':('d','{int}&gGroundSurface'),
        'openingClear':('d','{int}&gLeveLClearStatus'),
        'bannerTimer':('d','{int}&gLevelClearScreenTimer'),
    })
    observe(session,'armor','Boss','swork','short',offset=2*25)
    for i in range(3):
        observe(session,f'limbHealth{i}','Boss','swork','short',offset=2*(15+i))
        observe(session,f'armState{i}','Boss','swork','short',offset=2*(18+i))
        observe(session,f'armReach{i}','Boss','fwork','float',offset=4*(22+i))
    session.act('Enter finale through the shared campaign handoff',[
        'call (void)CVarSetInteger("gSixDofFlight",1)',
        'call (void)CVarSetInteger("gInvincible",1)',
        'call (void)Multilock_Upgrade()','call (void)Multilock_Upgrade()',
        'call (void)Finale_Queue()',
    ],'real queue and normal game transition own finale initialization')
    arrival=session.wait(lambda s:s['levelPhase']==1 and s['player']==c['PLAYERSTATE_LEVEL_INTRO'] and s['gorgonFrame']>=100,timeout,interval=.1)
    session.capture(session.directory.parent/'pigma-arrival.png')
    encounter=session.wait(lambda s:active(session,s),timeout)
    assert encounter['capacity']==3 and encounter['groundSurface']==c['SURFACE_WATER'],encounter
    assert encounter['form']==c['FORM_ARWING'] and encounter['armor']==3,encounter
    assert all(encounter[f'limbHealth{i}']==40 for i in range(3)),encounter
    controls=session.upgrade_probe()
    assert controls['uses6dof']==controls['preference']==1,controls
    assert status(session)['completed']==0
    attacking=session.wait(lambda s:active(session,s) and
        any(s[f'armState{i}']==2 and s[f'armReach{i}']>1 for i in range(3)),timeout,interval=.1)
    session.capture(session.directory.parent/'finale-attack.png')
    session.keyboard.key('a',True)
    try:
        steered=session.frames(12)
    finally:
        session.keyboard.key('a',False)
    assert abs(steered['roll']-attacking['roll'])>1,steered

    assert attacking['lives']>0,attacking
    session.act('Apply fatal incoming damage during the live encounter',[
        'call (void)CVarSetInteger("gInvincible",0)',
        session.write('Player','heal',0,'int'),session.write('Player','shields',1,'int'),
        session.write('Player','mercyTimer',0,'int'),'set {int}&gHasShield=0',
        f'call (void)Player_ApplyDamage((void*){session.player()},0,8)',
    ],'real incoming damage owns player death and automatic retry')
    down=session.wait(lambda s:s['player'] in (c['PLAYERSTATE_DOWN'],c['PLAYERSTATE_NEXT']) or
        s['lives']<attacking['lives'],15)
    retried=session.wait(lambda s:active(session,s) and s['lives']==attacking['lives']-1,timeout)
    assert retried['capacity']==1 and retried['savedIndex']==0 and retried['armor']==3,retried
    assert all(retried[f'limbHealth{i}']==40 for i in range(3)),retried
    assert retried['gorgonFrame']<attacking['gorgonFrame'],retried
    controls=session.upgrade_probe()
    assert controls['uses6dof']==controls['preference']==1,controls
    session.act('Expose the living final core and deliver its last beam hit',[
        'call (void)CVarSetInteger("gInvincible",1)',
        session.write('Boss','health',1,'short'),session.write('Boss','swork',0,'short',offset=2*25),
        session.write('Boss','fwork',10),session.write('Boss','fwork',0,offset=4*29),
        session.write('Boss','dmgPart',0,'short'),session.write('Boss','damage',1,'short'),
        session.write('Boss','dmgType',c['DMG_BEAM'],'signed char'),
    ],'controlled living vulnerability; normal boss update owns final damage')
    dying=session.wait(lambda s:s['bossHealth']==0 and s['bossState']==11,15,interval=.1)
    complete=session.wait(lambda s:s['player']==c['PLAYERSTATE_LEVEL_COMPLETE'] and s['bossHealth']==0,timeout,interval=.1)
    assert complete['gorgonDeathFrame']>=10 and complete['groundSurface']==c['SURFACE_WATER'],complete
    banner=session.wait(lambda s:s['bannerTimer']>0,timeout,interval=.1)
    session.capture(session.directory.parent/'finale-banner.png')
    session.wait(lambda s:s['cutscene']>=700,timeout)
    session.capture(session.directory.parent/'finale-victory.png')
    ending=session.wait(lambda s:s['game']==c['GSTATE_ENDING'],timeout)
    finished=status(session)
    assert finished==dict(completed=1,sixDofPreference=1),finished
    assert ending['openingClear']==encounter['openingClear'],ending
    return dict(encounter=encounter,attacking=attacking,down=down,retried=retried,dying=dying,
        complete=complete,banner=banner,ending=ending,finished=finished)


def gameover(session,snapshot,timeout):
    from campaign_gameover_fixture import run_last_life
    c=session.layout
    offset=c['offsetof(SaveFile, save.data.planet)']
    for name in ('SAVE_SLOT_VENOM_1','SAVE_SLOT_VENOM_2'):
        session.extra_values[name]=('d',f'{{unsigned char}}((char*)&gSaveFile+{offset+c[name]})')
    route=session.state()['level']==c['LEVEL_VENOM_2']
    session.act('Queue finale after controlled prior mission completion',[
        *(f'set {{unsigned char}}((char*)&gSaveFile+{offset+c[name]})=0'
          for name in ('SAVE_SLOT_VENOM_1','SAVE_SLOT_VENOM_2')),
        'call (void)Finale_Queue()',
    ],'private fixture clears only its two Venom save bytes; real queue retains easy/hard origin')
    encounter=session.wait(lambda s:active(session,s),timeout)
    observations=run_last_life(session,snapshot,timeout)
    mapped=session.wait(lambda s:s['game']==c['GSTATE_MAP'] and s['mapMode']==c['MAP_GAME_OVER'],timeout)
    marked='SAVE_SLOT_VENOM_2' if route else 'SAVE_SLOT_VENOM_1'
    untouched='SAVE_SLOT_VENOM_1' if route else 'SAVE_SLOT_VENOM_2'
    assert mapped[marked]!=0 and mapped[untouched]==0,mapped
    observations.update(encounter=encounter,map=mapped,route='hard' if route else 'easy')
    return observations
