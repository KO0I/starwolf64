#include "global.h"
#include "venom_mission.h"
#include "reverse_fleet.h"
#include "src/engine/reverse_fleet.inc"
#include "src/port/FleetPalette.h"
#include <assert.h>

LevelId gCurrentLevel;
Player* gPlayer;
static bool city;
bool VenomMission_IsEscape(void) { return city; }

static void checkRoles(void) {
    static Player player;
    gPlayer = &player;
    Actor actor = {0};
    actor.obj.id = OBJ_ACTOR_EVENT;
    const int painted[] = { EVID_GAMMA_ON, EVID_GAMMA_OFF, EVID_SPY_EYE, EVID_FIREBIRD, EVID_SPIDER,
        EVID_ME_FLIP_BOT, EVID_ATTACKER_3, EVID_A6_HARLOCK_FRIGATE, EVID_VENOM_TANK, EVID_ZO_PATROL_BOAT };
    for (int i = 0; i < ARRAY_COUNT(painted); ++i) {
        actor.eventType = painted[i];
        assert(Reverse_ActorPaint(&actor) == FLEET_CORNERIA);
    }
    actor.eventType = EVID_GRANGA_FIGHTER_2;
    assert(Reverse_ActorPaint(&actor) == FLEET_FIGHTERS);
    actor.eventType = EVID_TRIPOD;
    assert(Reverse_ActorPaint(&actor) == FLEET_TRIPOD);
    actor.eventType = EVID_BILL;
    assert(Reverse_ActorPaint(&actor) == FLEET_LEON);
    actor.eventType = EVID_TEAMMATE;
    assert(Reverse_ActorPaint(&actor) == FLEET_NORMAL);

    actor.obj.id = OBJ_ACTOR_ALLRANGE;
    gCurrentLevel = LEVEL_KATINA;
    actor.aiType = AI360_BILL;
    assert(Reverse_ActorPaint(&actor) == FLEET_LEON);
    actor.aiType = AI360_ENEMY;
    assert(Reverse_ActorPaint(&actor) == FLEET_FIGHTERS);
    actor.aiType = AI360_FALCO;
    assert(Reverse_ActorPaint(&actor) == FLEET_NORMAL);
    actor.aiType = AI360_MISSILE;
    assert(Reverse_ActorPaint(&actor) == FLEET_CORNERIA);
    actor.obj.id = OBJ_ACTOR_CUTSCENE;
    actor.animFrame = ACTOR_CS_SY_ROBOT;
    assert(Reverse_ActorPaint(&actor) == FLEET_CORNERIA);
    actor.animFrame = ACTOR_CS_CORNERIAN_FIGHTER;
    actor.index = 4;
    player.state = PLAYERSTATE_LEVEL_INTRO;
    assert(Reverse_ActorPaint(&actor) == FLEET_LEON);
    actor.index = 5;
    assert(Reverse_ActorPaint(&actor) == FLEET_FIGHTERS);
    actor.obj.id = OBJ_ACTOR_MA_LOCOMOTIVE;
    assert(Reverse_ActorPaint(&actor) == FLEET_CORNERIA);
    actor.obj.id = OBJ_ACTOR_AQ_SQUID;
    assert(Reverse_ActorPaint(&actor) == FLEET_NORMAL);

    Boss boss = {0};
    boss.obj.id = OBJ_BOSS_TI_GORAS;
    assert(Reverse_BossPaint(&boss) == FLEET_NORMAL);
    boss.obj.id = OBJ_BOSS_CO_CARRIER_LEFT;
    assert(Reverse_BossPaint(&boss) == FLEET_CORNERIA);
    boss.obj.id = OBJ_BOSS_SZ_GREAT_FOX;
    assert(Reverse_BossPaint(&boss) == FLEET_NORMAL);
    assert(Reverse_SceneryPaint(OBJ_SCENERY_SY_SHIP_4) == FLEET_CORNERIA);
    assert(Reverse_SceneryPaint(OBJ_SCENERY_CO_BUILDING_1) == FLEET_NORMAL);
    city = true;
    assert(Reverse_SceneryPaint(OBJ_SCENERY_CO_BUILDING_1) == FLEET_CITY);
}

int main(void) {
    checkRoles();
    for (int rgb = 0; rgb < 65536; ++rgb) {
        uint16_t trim = Fleet_CornerianPixel(rgb, 16, 1);
        assert((trim & 1) == (rgb & 1));
        assert(((trim >> 1) & 31) > ((trim >> 6) & 31));
        assert((Fleet_CornerianPixel(rgb, 16, 0) & 1) == (rgb & 1));
    }
    uint16_t hull = Fleet_CornerianPixel(0x8421, 20, 0);
    assert((hull >> 11) >= 21 && ((hull >> 1) & 31) - (hull >> 11) <= 2);
    assert(Fleet_CornerianPixel(0x4201, 20, 0) < hull);
    uint16_t orange = Fleet_CornerianPixel(0xfa01, 16, 0);
    assert(((orange >> 1) & 31) > 2 * (orange >> 11));
    return 0;
}
