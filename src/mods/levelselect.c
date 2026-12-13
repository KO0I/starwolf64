#include "global.h"
#include "fox_map.h"
#include "mods.h"

static const LevelId sLevelSelectCourses[][3] = {
    { LEVEL_CORNERIA, LEVEL_CORNERIA, LEVEL_CORNERIA },
    { LEVEL_METEO, LEVEL_METEO, LEVEL_SECTOR_Y },
    { LEVEL_FORTUNA, LEVEL_KATINA, LEVEL_AQUAS },
    { LEVEL_SECTOR_X, LEVEL_SOLAR, LEVEL_ZONESS },
    { LEVEL_TITANIA, LEVEL_MACBETH, LEVEL_SECTOR_Z },
    { LEVEL_BOLSE, LEVEL_BOLSE, LEVEL_AREA_6 },
    { LEVEL_VENOM_1, LEVEL_VENOM_1, LEVEL_VENOM_2 },
};
static s32 sLevelSelectRoute;
static bool sLevelSelectAlternate;

static LevelId Map_SelectedCourse(void) {
    return sLevelSelectCourses[sLevelSelectMission][sLevelSelectRoute];
}

static const char* Map_AlternateStartName(LevelId level) {
    switch (level) {
        case LEVEL_SECTOR_X:
        case LEVEL_METEO:
            return "WARP ZONE";
        case LEVEL_VENOM_1:
        case LEVEL_VENOM_2:
            return "ANDROSS";
        case LEVEL_AREA_6:
            return "BETA SB";
        default:
            return NULL;
    }
}

static void Map_LevelSelect_Draw(void) {
    static const char* const names[PLANET_MAX] = {
        "METEO", "AREA 6", "BOLSE", "SECTOR Z", "SECTOR X", "SECTOR Y", "KATINA", "MACBETH",
        "ZONESS", "CORNERIA", "TITANIA", "AQUAS", "FORTUNA", "VENOM 1", "SOLAR",
    };
    LevelId level = Map_SelectedCourse();
    RCP_SetupDL(&gMasterDisp, SETUPDL_83_OPTIONAL);
    gDPSetPrimColor(gMasterDisp++, 0, 0, 255, 255, 0, 255);
    Graphics_DisplaySmallText(20, 210, 1.0f, 1.0f, level == LEVEL_VENOM_2 ? "VENOM 2" : names[sCurrentPlanetId]);
    if (sLevelSelectAlternate) {
        Graphics_DisplaySmallText(102, 210, 1.0f, 1.0f, Map_AlternateStartName(level));
    }
    gDPSetPrimColor(gMasterDisp++, 0, 0, 255, 255, 255, 255);
    Graphics_DisplaySmallText(20, 223, 0.8f, 1.0f, "LEFT-RIGHT MISSION   UP-DOWN ROUTE   A START");
}

static void Map_SetSelectedRoute(void) {
    PlanetId planned = gMissionPlanet[gMissionNumber];
    if (sCurrentPlanetId == planned) {
        return;
    }
    PlanetId from = gMissionNumber > 0 ? gMissionPlanet[gMissionNumber - 1] : PLANET_NONE;
    s32 path = Map_GetPathId(from, sCurrentPlanetId);
    if (path == ARRAY_COUNT(sPaths)) {
        // Start an independent route when there is no map edge from the previous mission.
        Map_ResetRoute(sCurrentPlanetId);
        return;
    }
    s32 oldPath = Map_GetPathId(from, planned);
    if (oldPath < ARRAY_COUNT(sPaths)) {
        gPlanetPathStatus[oldPath] = 0;
    }
    gMissionPlanet[gMissionNumber] = sCurrentPlanetId;
    gPlanetPathStatus[path] = (sPaths[path].type == PL_WARP_YLW || sPaths[path].type == PL_WARP_RED) ? 6 : 3;
}

static void Map_LaunchSelectedCourse(LevelId level) {
    Map_SetSelectedRoute();
    for (s32 i = 0; i < TEAM_ID_MAX; i++) {
        D_ctx_80177C58[i] = gTeamShields[i];
    }
    gCurrentLevel = level;
    sLevelSelectMission = -1;
    if (!sLevelSelectAlternate && sCurrentPlanetId != PLANET_VENOM && !CVarGetInteger("gSkipBriefing", 0)) {
        Map_SetState_ZoomPlanet();
        return;
    }

    if (sLevelSelectAlternate && sCurrentPlanetId == PLANET_VENOM) {
        gCurrentLevel = LEVEL_VENOM_ANDROSS;
    } else if (sLevelSelectAlternate && level == LEVEL_AREA_6) {
        gCurrentLevel = LEVEL_UNK_4;
    }
    Map_LevelStart_AudioSpecSetup(level);
    Map_PlayLevel();
    if (sLevelSelectAlternate && (level == LEVEL_METEO || level == LEVEL_SECTOR_X || level == LEVEL_VENOM_2)) {
        gLevelPhase = 1;
    }
}

void Map_LevelSelect(void) {
    u16 pressed = gControllerPress[gMainController].button;
    if (sLevelSelectMission < 0) {
        Audio_KillSfxById(NA_SE_MAP_MOVE);
        Audio_KillSfxById(NA_SE_MAP_ROLL);
        D_menu_801CF010 = D_menu_801CF014 = 0;
        sLevelSelectAlternate = false;
        for (s32 mission = 0; mission < ARRAY_COUNT(sLevelSelectCourses); mission++) {
            for (s32 route = 0; route < ARRAY_COUNT(sLevelSelectCourses[mission]); route++) {
                if (sLevelSelectCourses[mission][route] == gCurrentLevel) {
                    sLevelSelectMission = mission;
                    sLevelSelectRoute = route;
                    return;
                }
            }
        }
        return;
    }
    if (gControllerHold[gMainController].button == sLevelSelectButtons) {
        return;
    }
    if ((pressed & B_BUTTON) && sLevelSelectShortcut && !CVarGetInteger("gLevelSelector", 0)) {
        sLevelSelectShortcut = false;
        sLevelSelectMission = -1;
        sCurrentPlanetId = Map_GetPlanetId(gCurrentLevel);
        Map_PositionCursor();
        return;
    }

    LevelId previous = Map_SelectedCourse();
    s32 missions = ARRAY_COUNT(sLevelSelectCourses);
    s32 routes = ARRAY_COUNT(sLevelSelectCourses[0]);
    if (pressed & L_JPAD) {
        sLevelSelectMission = (sLevelSelectMission + missions - 1) % missions;
    } else if (pressed & R_JPAD) {
        sLevelSelectMission = (sLevelSelectMission + 1) % missions;
    } else if ((pressed & (U_JPAD | D_JPAD)) && sLevelSelectMission != 0) {
        s32 step = (pressed & U_JPAD) ? 1 : routes - 1;
        do {
            sLevelSelectRoute = (sLevelSelectRoute + step) % routes;
        } while (Map_SelectedCourse() == previous);
    }
    LevelId level = Map_SelectedCourse();
    if (level != previous) {
        sLevelSelectAlternate = false;
        sCurrentPlanetId = Map_GetPlanetId(level);
        Map_PositionCursor();
        AUDIO_PLAY_SFX(NA_SE_CURSOR, gDefaultSfxSource, 4);
    }
    if ((pressed & L_TRIG) && !(gControllerHold[gMainController].button & R_TRIG) && Map_AlternateStartName(level)) {
        sLevelSelectAlternate = !sLevelSelectAlternate;
    }
    if (pressed & A_BUTTON) {
        Map_LaunchSelectedCourse(level);
    }
}
