#include "src/engine/fox_venom_mission.c"
#include <assert.h>

int main(void) {
    ObjectInit source[] = {
        {.zPos1=0, .id=127}, {.zPos1=800, .id=328},
        {.zPos1=6000, .id=1001, .xPos=20, .rot.y=90},
        {.zPos1=6000, .id=1002, .xPos=-20, .rot.y=270},
        {.zPos1=20000, .id=319}, {.zPos1=21000, .id=128, .rot.y=90},
        {.id=OBJ_INVALID}
    };
    ObjectInit* out = VenomMission_BuildCourse(source);
    assert(gVenomEscapeObjectCount == 4 && out[4].id == OBJ_INVALID);
    assert(out[0].id == 319 && CourseDistance(out) == 3000);
    assert(out[1].id == 1001 && out[2].id == 1002);
    assert(out[1].xPos == -20 && out[1].rot.y == 270 && CourseDistance(out+1) == 14000);
    assert(sCourseBranch[1] == 1 && sCourseBranch[2] == -1);
    assert(out[3].id == 127 && sTempleExit == 20000);
    assert(source[2].xPos == 20 && source[2].rot.y == 90);
    return 0;
}
