"""Stock boss encounters with controlled vulnerability and incoming damage."""
from dataclasses import dataclass
import zipfile
from level_tool import check_resource

@dataclass(frozen=True)
class BossFixture:
    resource: str
    object_id: str
    health: int
    writes: tuple
    globals: tuple
    part: int
    damage: int = 1
    damage_type: str = 'DMG_BEAM'

FIXTURES = {
    'area-6': BossFixture('ast_area_6/D_A6_6023F64','OBJ_BOSS_A6_GORGON',780,
        (('health',1,'short',0),('swork',0,'short',50),('fwork',10,'float',0),('fwork',0,'float',116)),(),0),
    'sector-x': BossFixture('ast_sector_x/D_SX_602A164','OBJ_BOSS_SX_SPYBORG',300,
        (('health',1,'short',0),('swork',2,'short',0)),(),0),
    'solar': BossFixture('ast_solar/D_SO_601F234','OBJ_BOSS_SO_VULKAIN',600,
        (('health',1,'short',0),('swork',0,'short',4),('swork',0,'short',6),('swork',1,'short',0)),(),8),
    'zoness': BossFixture('ast_zoness/D_ZO_6026714','OBJ_BOSS_ZO_SARUMARINE',300,
        (('health',1,'short',0),('state',3,'short',0)),
        tuple(f'set {{int}}((char*)&sZoSwork+4*{i})=0' for i in range(9,14)),6,1,'DMG_BOMB'),
    'aquas': BossFixture('ast_aquas/D_AQ_602E5C8','OBJ_BOSS_AQ_BACOON',150,
        (('health',31,'short',0),('state',15,'short',0),('swork',0,'short',2),('swork',0,'short',24)),
        ('set {int}((char*)&D_i3_801C42A0+4*23)=0',
         'set {float}((char*)&D_i3_801C4308+4*10)=10',
         'set {float}((char*)&D_i3_801C4308+4*79)=10'),18,31),
}
CONSTANTS=tuple(row.object_id for row in FIXTURES.values())+('DMG_BOMB',)
FIELDS={}
HEADERS=()

def prepare_and_hit(session,mission,snapshot,timeout):
    fixture=FIXTURES[mission]
    object_id=session.layout[fixture.object_id]
    with zipfile.ZipFile(snapshot/'sf64.o2r') as archive:
        records=check_resource(archive.read(fixture.resource))
    indices=[i for i,row in enumerate(records) if row['objectId']==object_id]
    assert len(indices)==1,(mission,indices)
    index=indices[0]
    session.act('Load stock '+mission+' boss encounter',[
        'call (void)CVarSetInteger("gSixDofFlight",1)',
        'call (void)Multilock_Upgrade()', 'call (void)Multilock_Upgrade()',
        f'set $flowBossList=(char*)ResourceGetDataByName("{fixture.resource}")',
        f'call (void)Boss_Load((void*)&gBosses,(void*)($flowBossList+{index}*{session.layout["ObjectInit.size"]}))',
    ],'fixture preparation; normal Boss_Update performs initialization')
    encounter=session.wait(lambda s:s['bossId']==object_id and
        s['bossStatus']==session.layout['OBJ_ACTIVE'] and s['bossHealth']==fixture.health and
        s['player']==session.layout['PLAYERSTATE_ACTIVE'],timeout)
    commands=[session.write('Boss',field,value,kind,offset=offset)
              for field,value,kind,offset in fixture.writes]
    commands+=list(fixture.globals)
    commands+=[
        session.write('Boss','dmgPart',fixture.part,'short'),
        session.write('Boss','damage',fixture.damage,'short'),
        session.write('Boss','dmgType',session.layout[fixture.damage_type],'signed char'),
    ]
    session.act('Prepare live vulnerable component and deliver final hit',commands,
        'controlled prior vulnerability and low health; incoming damage result; normal boss update owns defeat')
    defeated=session.wait(lambda s:s['bossHealth']<=0 and
        s['player']==session.layout['PLAYERSTATE_LEVEL_COMPLETE'],timeout)
    return dict(encounter=encounter,defeated=defeated,fixtureResource=fixture.resource,
        fixtureRecord=index,evidence='real stock initialization, damage and engine completion after controlled prerequisites')
