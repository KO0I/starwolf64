#include "global.h"
#include "campaign.h"
#include "finale.h"
#include "port/mods/PortEnhancements.h"

extern s32 D_ending_80196D00;

typedef enum {
    FINALE_DORMANT,
    FINALE_ARRIVAL,
    FINALE_BATTLE,
    FINALE_VICTORY,
    FINALE_FINISHED,
} FinaleState;

static FinaleState sFinaleState;
static bool sHardRoute;
static u16 sPigmaMessage[] = {
    MSGCHAR_PRI3,
    MSGCHAR_T, MSGCHAR_h, MSGCHAR_i, MSGCHAR_s, MSGCHAR_SPC,
    MSGCHAR_G, MSGCHAR_o, MSGCHAR_r, MSGCHAR_g, MSGCHAR_o, MSGCHAR_n, MSGCHAR_SPC,
    MSGCHAR_i, MSGCHAR_s, MSGCHAR_SPC, MSGCHAR_m, MSGCHAR_i, MSGCHAR_n, MSGCHAR_e, MSGCHAR_EXM,
    MSGCHAR_NWL,
    MSGCHAR_C, MSGCHAR_o, MSGCHAR_r, MSGCHAR_n, MSGCHAR_e, MSGCHAR_r, MSGCHAR_i, MSGCHAR_a,
    MSGCHAR_SPC, MSGCHAR_i, MSGCHAR_s, MSGCHAR_SPC, MSGCHAR_n, MSGCHAR_e, MSGCHAR_x, MSGCHAR_t,
    MSGCHAR_EXM, MSGCHAR_END,
};

bool Finale_IsActive(void) {
    return !Campaign_IsOriginal() && !gVersusMode && gCurrentLevel == LEVEL_CORNERIA && gLevelPhase == CORNERIA_PHASE_PIGMA_FINALE;
}

bool Finale_IsQueued(void) {
    return !Campaign_IsOriginal() && gNextLevel == LEVEL_CORNERIA && gNextLevelPhase == CORNERIA_PHASE_PIGMA_FINALE;
}

bool Finale_HardRoute(void) {
    return sHardRoute;
}

bool Finale_Completed(void) {
    return !Campaign_IsOriginal() && sFinaleState == FINALE_FINISHED;
}

void Finale_Reset(void) {
    sFinaleState = FINALE_DORMANT;
    sHardRoute = false;
}

void Finale_Queue(void) {
    if (Campaign_IsOriginal()) {
        gNextGameState = GSTATE_PLAY;
        gNextLevel = LEVEL_VENOM_ANDROSS;
        if (gLeveLClearStatus[gCurrentLevel] != 0) {
            gNextLevelPhase = 1;
        }
        return;
    }
    sHardRoute = gCurrentLevel == LEVEL_VENOM_2 && gLevelPhase != 2;
    sFinaleState = FINALE_ARRIVAL;
    gNextLevel = LEVEL_CORNERIA;
    gNextLevelPhase = CORNERIA_PHASE_PIGMA_FINALE;
    gNextGameState = GSTATE_PLAY;
}

void Finale_Start(Player* player) {
    Boss* boss = &gBosses[0];
    sFinaleState = FINALE_ARRIVAL;
    gLevelMode = LEVELMODE_ON_RAILS;
    gGroundSurface = gSavedGroundSurface = SURFACE_WATER;
    gSavedObjectLoadIndex = gObjectLoadIndex = 0;
    gSavedPathProgress = gPathProgress = player->zPath = 0.0f;
    player->pos.x = player->pos.z = player->trueZpos = 0.0f;
    player->pos.y = 450.0f;
    player->rot.x = player->rot.y = player->rot.z = 0.0f;
    player->cam.eye.x = player->cam.at.x = 0.0f;
    player->cam.eye.y = player->cam.at.y = 420.0f;
    player->cam.eye.z = 400.0f;
    player->cam.at.z = -1000.0f;
    player->state = PLAYERSTATE_LEVEL_INTRO;
    player->csState = 0;
    player->csTimer = 0;
    player->draw = true;
    player->wingPosition = 0;
    player->baseSpeed = 40.0f;
    gCsFrameCount = 0;
    gBossActive = false;
    gShowBossHealth = false;
    gLoadLevelObjects = false;
    gMissionStatus = MISSION_ACCOMPLISHED;
    Boss_Initialize(boss);
    boss->obj.status = OBJ_INIT;
    boss->obj.id = OBJ_BOSS_A6_GORGON;
    boss->obj.pos.y = 650.0f;
    boss->obj.pos.z = -4000.0f;
    Object_SetInfo(&boss->info, boss->obj.id);
}

void Finale_Intro(Player* player) {
    bool skip = (gControllerPress[gMainController].button & START_BUTTON) != 0;
    if (gCsFrameCount >= 180 || skip) {
        sFinaleState = FINALE_BATTLE;
        player->state = PLAYERSTATE_ACTIVE;
        player->csState = 0;
        player->csTimer = 0;
        gLoadLevelObjects = true;
        gLevelStartStatusScreenTimer = 0;
        gPauseEnabled = !skip;
    }
}

void Finale_Complete(Player* player) {
    if (sFinaleState != FINALE_VICTORY) {
        sFinaleState = FINALE_VICTORY;
        Boss_CompleteLevel(player, gBosses[0].obj.pos.x, gBosses[0].obj.pos.y, gBosses[0].obj.pos.z);
        D_ctx_80177950 = 1.0f;
        gRadioState = 0;
        Audio_ClearVoice();
    }
}

void Finale_Finish(void) {
    sFinaleState = FINALE_FINISHED;
    gVenomHardClear = sHardRoute;
    gLeveLClearStatus[LEVEL_VENOM_ANDROSS] = Play_CheckMedalStatus(200) + 1;
    gNextGameState = GSTATE_ENDING;
    D_ending_80196D00 = 0;
    AUDIO_SET_SPEC(SFXCHAN_0, AUDIOSPEC_27);
}

void Finale_DrawHUD(void) {
    if (!Finale_IsActive() || !gShowHud) {
        return;
    }
    RCP_SetupDL(&gMasterDisp, SETUPDL_76_OPTIONAL);
    gDPSetPrimColor(gMasterDisp++, 0, 0, 255, 230, 170, 255);
    Graphics_DisplaySmallText(100.0f, 20.0f, 1.0f, 1.0f,
                             sFinaleState == FINALE_VICTORY ? "CORNERIA SECURED" : "PIGMA'S GORGON");
}

static void Finale_PigmaPortrait(s32 portrait, f32 x, f32 y) {
    RCP_SetupDL(&gMasterDisp, SETUPDL_76_OPTIONAL);
    gDPSetPrimColor(gMasterDisp++, 0, 0, 255, 255, 255, 255);
    u16* texture = ResourceGetDataByName((gGameFrameCount & 8) ?
                                       "roster/pigma/v0/portrait-open" : "roster/pigma/v0/portrait");
    Lib_TextureRect_RGBA16(&gMasterDisp, texture, 44, 44, x, y, 1.0f, 1.0f);
}

bool Finale_DrawRadio(void) {
    static const RadioCustomMessage dialogue = { "PIGMA", sPigmaMessage, RCID_PIGMA, Finale_PigmaPortrait, 0.0f };
    if (!Finale_IsActive() || (sFinaleState != FINALE_ARRIVAL && sFinaleState != FINALE_BATTLE) ||
        gPlayState == PLAY_PAUSE || gBossFrameCount < 45 || gBossFrameCount >= 270) {
        return false;
    }
    Radio_DrawCustomDialogue(&dialogue, (gBossFrameCount - 45) / 2);
    return true;
}
