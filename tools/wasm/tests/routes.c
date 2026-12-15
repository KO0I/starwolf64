#include "src/overlays/ovl_menu/fox_map.c"
#include <assert.h>
bool Campaign_IsReverse(void) { return true; }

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
    assert(sPaths[Map_DefaultRouteId(PLANET_VENOM, MISSION_COMPLETE)].end == PLANET_AREA_6);
    sPrevPlanetId = PLANET_VENOM;
    assert(!Map_HasRouteChoice());
    for (int i = 1; i < 6; ++i)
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
    return 0;
}
