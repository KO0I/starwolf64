#include "src/engine/fox_venom_mission.c"
#include "src/engine/reverse_radio.inc"
#include <assert.h>

bool gVersusMode;
LevelId gCurrentLevel;
s32 gLevelPhase;
f32 gPathProgress;
Player* gPlayer;
static bool reverse;
static int loaded;

bool Campaign_IsReverse(void) { return reverse; }
void Object_Load(ObjectInit* obj, f32 right, f32 left, f32 top, f32 bottom) {
    assert(obj->id == OBJ_SCENERY_CO_BUILDING_1);
    loaded++;
}

int main(void) {
    Player player = {0};
    gPlayer = &player;
    gCurrentLevel = LEVEL_CORNERIA;
    gLevelPhase = VENOM_ESCAPE_LEVEL_PHASE;
    assert(!VenomMission_IsEscape());
    reverse = true;
    assert(VenomMission_IsEscape());
    ObjectInit source[] = {
        {.zPos1 = 100, .id = 1050},
        {.zPos1 = 41000, .zPos2 = -200, .id = OBJ_SCENERY_CO_BUILDING_1},
        {.zPos1 = 42500, .id = 1045},
        {.id = OBJ_INVALID},
    };
    assert(VenomMission_PrimeCity(source, 42500) == 2 && loaded == 1);
    gPathProgress = 175267;
    player.xPath = 1800;
    assert(!VenomMission_Sunset());
    gPathProgress++;
    assert(VenomMission_Sunset());
    player.xPath = 0;
    assert(!VenomMission_Sunset());
    assert(!strcmp(VenomMission_RadioName(RCID_BOSS_CORNERIA), "RUCKER"));
    assert(!strcmp(VenomMission_RadioName(RCID_BOSS_CORNERIA2), "PEPPER"));
    assert(!strcmp(VenomMission_RadioName(RCID_BILL), "LEON"));
    assert(Reverse_EncodeRadio(Reverse_RadioLine(18050, RCID_BILL), 2)[0] == MSGCHAR_PRI2);
    gLevelPhase = 1;
    assert(!VenomMission_IsEscape());
    assert(!VenomMission_RadioName(RCID_BOSS_CORNERIA));
    gCurrentLevel = LEVEL_VENOM_2;
    gLevelPhase = 0;
    assert(VenomMission_IsArena() && !VenomMission_IsEscape());
    assert(!strcmp(VenomMission_RadioName(RCID_LEON), "FALCO"));
    gVersusMode = true;
    assert(!VenomMission_IsArena() && !VenomMission_RadioName(RCID_BILL));
    return 0;
}
