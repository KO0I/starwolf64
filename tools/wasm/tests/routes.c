#include "src/overlays/ovl_menu/fox_map.c"
#include <assert.h>

s32 gTotalHits;
s32 gHitCount;
s32 gMissionNumber;
s32 gMissionHitCount[7];
s32 gMissionMedal[7];
s32 gMissionTeamStatus[7];
PlanetId gMissionPlanet[7];
s32 gPlanetPathStatus[ARRAY_COUNT(sPaths)];
TexturedLine gTexturedLines[100];

bool Campaign_IsReverse(void) { return true; }

static void checkLevelSelectRoute(void) {
    Map_ResetRoute(PLANET_VENOM);
    gMissionNumber = 1;
    gMissionPlanet[1] = PLANET_BOLSE;
    gTotalHits = gMissionHitCount[0] = 42;
    sCurrentPlanetId = PLANET_AREA_6;
    Map_SetSelectedRoute();
    assert(gMissionNumber == 1 && gMissionPlanet[0] == PLANET_VENOM && gMissionPlanet[1] == PLANET_AREA_6);
    assert(gTotalHits == 42 && gMissionHitCount[0] == 42);

    sCurrentPlanetId = PLANET_METEO;
    Map_SetSelectedRoute();
    assert(gMissionNumber == 0 && gMissionPlanet[0] == PLANET_METEO && gMissionPlanet[1] == PLANET_NONE);
    assert(gTotalHits == 0 && gMissionHitCount[0] == 0);
}

int main(void) {
    PlanetPath forward[24];
    memcpy(forward, sPaths, sizeof(forward));
    Map_SetDirection(true);
    Map_SetDirection(true);
    for (int i = 0; i < 24; ++i) {
        assert(sPaths[i].start == forward[i].end && sPaths[i].end == forward[i].start);
        assert(sPaths[i].type == forward[i].type);
    }
    PlanetId route[] = { PLANET_VENOM, PLANET_BOLSE, PLANET_TITANIA, PLANET_SECTOR_X,
                         PLANET_FORTUNA, PLANET_METEO, PLANET_CORNERIA };
    for (int i = 0; i < 6; ++i)
        assert(sPaths[Map_DefaultRouteId(route[i], MISSION_COMPLETE)].end == route[i+1]);
    assert(Map_GetRouteCount(PLANET_CORNERIA) == 0);
    assert(Map_GetRouteCount(PLANET_VENOM) == 2);
    int first = Map_DefaultRouteId(PLANET_VENOM, MISSION_ACCOMPLISHED);
    assert(sPaths[first].end == PLANET_BOLSE);
    assert(sPaths[Map_NextRouteId(PLANET_VENOM, first)].end == PLANET_AREA_6);
    assert(Map_PathIsWarp(Map_DefaultRouteId(PLANET_KATINA, MISSION_WARP)));
    assert(Map_PathIsWarp(Map_DefaultRouteId(PLANET_SECTOR_Z, MISSION_WARP)));
    Map_SetDirection(false);
    assert(!memcmp(forward, sPaths, sizeof(forward)));
    Map_SetDirection(true);
    checkLevelSelectRoute();
    return 0;
}
