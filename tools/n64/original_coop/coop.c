#include "global.h"
#include "fox_option.h"

void* memset(void*, int, size_t);
_Static_assert(sizeof(Player) == 0x4E0, "original cartridge player layout");

/* The cartridge still owns mission scripts. Only the leader advances them. */
extern volatile u32 gOriginalCoopProof[];
extern s32 sMainMenuState, sVsMenuCursor, sMenuEntryState;
extern bool sDrawCursor, sMainMenuFromCancel;
extern f32 sOverheadCamDist;
void Coop_OriginalMenuUpdate(void);
void Coop_OriginalMenuDraw(void);
void OriginalCoop_OriginalInitializePlayers(void);
void OriginalCoop_OriginalCameraUpdate(Player*);
void OriginalCoop_OriginalShotCollision(PlayerShot*);
void OriginalCoop_OriginalBombUpdate(PlayerShot*);
void OriginalCoop_OriginalExplosionDamage(PlayerShot*, s32);
void OriginalCoop_OriginalStatusDraw(void);
void OriginalCoop_OriginalBombCounterDraw(f32, f32);
void HUD_PauseScreen_Update(void);
void OriginalCoop_OriginalGameDraw(s32);
void OriginalCoop_OriginalGameState(void);
void OriginalCoop_OriginalEnemyLaser(Effect*);
void ML_Player_Update(void*);
void ML_Player_Down(void*);
s32 ML_GetCapacity(s32);
void ML_PlayerShot_ApplyDamageToActor(PlayerShot*, Actor*, s32);
void OriginalCoop_OriginalRadioDraw(void);
void OriginalCoop_InstallHooks(void);
extern u8 aVsBombIconTex[];
extern u16 aVsBombIconTLUT[];
extern s32 D_hud_80161708;
extern u8 sCoopShieldTex[];
extern u16 sCoopShieldTLUT[];
extern Gfx* sCoopCrewMarkDLs[];
void Coop_TextureRectCI8(Gfx**, u8*, u16*, u32, u32, f32, f32, f32, f32, f32, f32);
void OriginalCoop_OriginalPlayerSfx(Player*);
static bool drawingPlayers;
static Vec3f teammateView[4];
u32 gCoopMarkerMask[4];
#define COOP_DEPTH_SPACING 400.0f

s32 gCoopPlayers, gCoopRequested;
static Player players[4];
static s32 initialized[4], respawn[4], topology[4], equipped[4];
static s32 cursor, selection = 2, repeat, lobby;
typedef struct {
    u32 magic, version;
    u8 pilotIds[4];
} CoopPilotPreset;
_Static_assert(sizeof(CoopPilotPreset) == 12, "browser pilot preset ABI");
__attribute__((used)) volatile CoopPilotPreset gCoopPilotPreset = {0x4350494C, 1, {0,1,2,3}};
static const u8 pilotColors[4][3] = {{255,30,0},{90,90,255},{0,220,160},{255,220,0}};
u8 gCoopPilotIds[4] = {0,1,2,3};
u8 gCoopPilotColors[4][3] = {{255,30,0},{90,90,255},{0,220,160},{255,220,0}};
static u16 markerPalettes[4][16] __attribute__((aligned(8)));

void Coop_ApplyPilotPreset(void) {
    u32 used = 0, seen = 0;
    bool valid = gCoopPilotPreset.magic == 0x4350494C && gCoopPilotPreset.version == 1;
    for (s32 slot = 0; slot < 4; slot++) {
        u32 pilot = valid ? gCoopPilotPreset.pilotIds[slot] : slot;
        if (pilot >= 4) pilot = slot;
        gCoopPilotIds[slot] = pilot;
        used |= 1 << pilot;
    }
    for (s32 slot = 0; slot < 4; slot++) {
        u32 pilot = gCoopPilotIds[slot], color = pilot;
        /* Reserve each selected pilot's base hue before assigning duplicate hues. */
        if (seen & (1 << pilot)) {
            do { color = (color + 1) % 4; } while (used & (1 << color));
            used |= 1 << color;
        }
        seen |= 1 << pilot;
        for (s32 channel = 0; channel < 3; channel++)
            gCoopPilotColors[slot][channel] = pilotColors[color][channel];
    }
}

bool Coop_Enabled(void) {
    return gCoopPlayers >= 2 && !gVersusMode && gCurrentLevel != LEVEL_VERSUS;
}
bool Coop_BeginCampaign(void) {
    if (gCoopRequested < 2 || gCoopRequested > 4) return false;
    Coop_ApplyPilotPreset();
    gCoopPlayers = gCoopRequested;
    gCoopRequested = 0;
    gOriginalCoopProof[4] = gCoopPlayers;
    memset(equipped, 0, sizeof(equipped));
    return true;
}
static void endCampaign(void) {
    gCoopPlayers = gCoopRequested = 0;
    gOriginalCoopProof[4] = 0;
}
static bool flying(void) {
    return gPlayer[0].state == PLAYERSTATE_ACTIVE || gPlayer[0].state == PLAYERSTATE_U_TURN;
}
static void text(f32 x, f32 y, char* label, s32 selected) {
    RCP_SetupDL(&gMasterDisp, SETUPDL_83);
    gDPSetPrimColor(gMasterDisp++, 0, 0, selected ? 255 : 175, selected ? 220 : 190, selected ? 0 : 210, 255);
    Graphics_DisplaySmallText(x, y, 1, 1, label);
}
void Coop_MenuUpdate(void) {
    OSContPad* press = &gControllerPress[gMainController];
    OSContPad* hold = &gControllerHold[gMainController];
    s32 step = 0;
    if (sMainMenuState == 0) {
        Coop_ApplyPilotPreset();
        OriginalCoop_InstallHooks();
        cursor = sVsMenuCursor; lobby = repeat = 0;
        endCampaign();
    }
    if (sMainMenuState != 1) { Coop_OriginalMenuUpdate(); return; }
    sDrawCursor = false;
    if (repeat) repeat--;
    if (hold->stick_y > 40 || (press->button & U_JPAD)) step = -1;
    if (hold->stick_y < -40 || (press->button & D_JPAD)) step = 1;
    if (lobby) {
        step = 0;
        if (hold->stick_x < -40 || (press->button & L_JPAD)) step = -1;
        if (hold->stick_x > 40 || (press->button & R_JPAD)) step = 1;
    }
    if (!step) repeat = 0;
    else if (!repeat) {
        if (lobby) selection = 2 + (selection - 2 + step + 3) % 3;
        else cursor = (cursor + step + 4) % 4;
        repeat = 12;
        AUDIO_PLAY_SFX(NA_SE_ARWING_CURSOR, gDefaultSfxSource, 4);
    }
    if (press->button & B_BUTTON) {
        if (lobby) { lobby = 0; return; }
        sMainMenuState = 0; sMenuEntryState = OPTION_MAIN_MENU;
        sMainMenuFromCancel = true; gDrawMode = DRAW_NONE;
        return;
    }
    if (!(press->button & (A_BUTTON | START_BUTTON))) return;
    if (cursor < 3) {
        sVsMenuCursor = cursor;
        OSContPad savedHold = *hold, savedPress = *press;
        hold->stick_x = hold->stick_y = 0;
        press->button &= ~(U_JPAD | D_JPAD | L_JPAD | R_JPAD);
        Coop_OriginalMenuUpdate();
        *hold = savedHold; *press = savedPress;
        return;
    }
    if (!lobby) { lobby = 1; repeat = 0; return; }
    for (s32 i = 0; i < selection; i++) if (!gControllerPlugged[i]) return;
    gCoopRequested = selection;
    gMainController = 0;
    gStarCount = 0; sMenuEntryState = 100;
    gGameState = GSTATE_MAP; gNextGameStateTimer = 2;
    gMapState = 0; gDrawMode = DRAW_NONE; gControllerLock = 3;
}
void Coop_MenuDraw(void) {
    static char* choices[] = {"POINT MATCH", "BATTLE ROYAL", "TIME TRIAL", "CO-OP CAMPAIGN"};
    if (sMainMenuState != 1) { Coop_OriginalMenuDraw(); return; }
    text(126, 35, "VERSUS", 1);
    if (!lobby) {
        for (s32 i = 0; i < 4; i++) {
            text(89, 78 + i * 30, choices[i], cursor == i);
            if (cursor == i) text(70, 78 + i * 30, ">", 1);
        }
        text(74, 215, "A SELECT    B BACK", 0);
        return;
    }
    text(87, 70, "CO-OP CAMPAIGN", 1);
    text(78, 99, "PLAYERS  <   >", 1);
    Graphics_DisplaySmallNumber(170, 99, selection);
    text(43, 125, "CONNECT CONTROLLERS 1 TO", 0);
    Graphics_DisplaySmallNumber(266, 125, selection);
    text(39, 147, "PLAYER 1 LEADS THE CAMPAIGN", 0);
    text(42, 165, "TEAMMATES REJOIN AFTER A KO", 0);
    text(67, 205, "A START    B BACK", 1);
}

void OriginalCoop_InitializePlayers(void) {
    if (Coop_Enabled()) {
        gPlayer = players;
        memset(players, 0, sizeof(players));
        memset(initialized, 0, sizeof(initialized));
        memset(respawn, 0, sizeof(respawn));
        /* Retail allocation and mission setup remain a one-player operation. */
        gCamCount = 1;
        gNextVsViewScale = gVsViewScale = 1.5f;
    }
    OriginalCoop_OriginalInitializePlayers();
}
static void copyPath(Player* p) {
    Player* lead = &gPlayer[0];
    p->xPath = lead->xPath; p->yPath = lead->yPath;
    p->xPathTarget = lead->xPathTarget; p->yPathTarget = lead->yPathTarget;
    p->pathWidth = lead->pathWidth; p->pathHeight = lead->pathHeight; p->pathFloor = lead->pathFloor;
    p->pathStep = lead->pathStep; p->pathChangeTimer = lead->pathChangeTimer;
    p->pathChangeYaw = lead->pathChangeYaw; p->pathChangePitch = lead->pathChangePitch;
    p->xRot_120 = lead->xRot_120; p->yRot_114 = lead->yRot_114;
    /* The scene scroll is shared; each pilot retains their own depth and speed. */
    p->zPath = lead->zPath;
}
static void join(Player* p) {
    s32 slot = p - gPlayer;
    *p = gPlayer[0];
    p->num = slot;
    p->state = PLAYERSTATE_ACTIVE; p->draw = true;
    f32 side = slot == 1 ? -220 : slot == 2 ? 220 : 0;
    f32 depth = slot * COOP_DEPTH_SPACING;
    f32 yaw = gLevelMode == LEVELMODE_ON_RAILS ? 0 : p->rot.y + p->yRot_114;
    f32 z = COS_DEG(yaw) * depth - SIN_DEG(yaw) * side;
    p->pos.x += COS_DEG(yaw) * side + SIN_DEG(yaw) * depth;
    p->pos.z += z; p->trueZpos += z;
    if (gLevelMode == LEVELMODE_ON_RAILS) { p->cam.eye.z += z; p->cam.at.z += z; }
    p->basePos = p->pos;
    p->shields = 255; p->damage = p->heal = p->hitTimer = p->radioDamageTimer = 0;
    p->csState = p->csTimer = p->csEventTimer = 0;
    p->mercyTimer = 90; p->arwing.drawFace = false;
    p->arwing.leftWingState = p->arwing.rightWingState = WINGSTATE_INTACT;
    p->boostSpeed = p->boostMeter = 0; p->boostCooldown = false;
    p->sfx.srcPos = p->sfxSource; p->sfx.srcVel = p->sfxVel;
    gPlayerForms[slot] = p->form;
    if (!equipped[slot]) {
        gLaserStrength[slot] = LASERS_SINGLE; gBombCount[slot] = 3;
        equipped[slot] = 1;
    }
    gChargeTimers[slot] = 0;
    gLeftWingHealth[slot] = gRightWingHealth[slot] = gExpertMode ? 10 : 60;
    gShieldTimer[slot] = gHasShield[slot] = 0;
    gUturnDownTimers[slot] = gUturnBrakeTimers[slot] = gLoopDownTimers[slot] = gLoopBoostTimers[slot] = 0;
    Display_SetupPlayerSfxPos(p);
    Audio_StartPlayerNoise(slot);
    initialized[slot] = 1; topology[slot] = gLevelMode;
}
void Coop_PlayerUpdate(Player* p) {
    s32 slot = p->num, main = gMainController;
    if (!Coop_Enabled()) { ML_Player_Update(p); return; }
    if (slot == 0) {
        gCamCount = 1;
        ML_Player_Update(p);
        if (flying()) gCamCount = 4;
        else for (s32 i = 1; i < 4; i++) {
            if (initialized[i]) Audio_StopPlayerNoise(i);
            initialized[i] = 0; gPlayer[i].draw = false;
        }
        return;
    }
    if (slot >= gCoopPlayers || !gControllerPlugged[slot]) {
        if (initialized[slot]) {
            Audio_StopPlayerNoise(slot);
            Audio_KillSfxBySource(p->sfxSource);
        }
        initialized[slot] = respawn[slot] = gChargeTimers[slot] = 0;
        p->state = PLAYERSTATE_STANDBY;
        p->draw = false;
        return;
    }
    if (respawn[slot]) {
        p->draw = false;
        if (--respawn[slot] == 0) { equipped[slot] = 0; join(p); }
        return;
    }
    if (!initialized[slot] || topology[slot] != gLevelMode ||
        (p->state != PLAYERSTATE_ACTIVE && p->state != PLAYERSTATE_U_TURN)) join(p);
    if (gLevelMode == LEVELMODE_ON_RAILS) copyPath(p);
    f32 progress = gPathProgress, velocity = gPathVelZ, scroll = gPathTexScroll, ground = gPathGroundScroll;
    f32 pathX = gPathVelX, pathY = gPathVelY;
    gMainController = slot;
    gCamCount = 1;
    ML_Player_Update(p);
    gCamCount = 4;
    gMainController = main;
    gInputHold = &gControllerHold[main]; gInputPress = &gControllerPress[main];
    gControllerRumble = &gControllerRumbleFlags[main];
    gPathVelX = pathX; gPathVelY = pathY;
    gPathProgress = progress; gPathVelZ = velocity; gPathTexScroll = scroll; gPathGroundScroll = ground;
    if (gLevelMode == LEVELMODE_ON_RAILS) copyPath(p);
}
void Coop_PlayerDown(Player* p) {
    if (!Coop_Enabled() || p->num == 0) { ML_Player_Down(p); return; }
    Audio_StopPlayerNoise(p->num);
    p->state = PLAYERSTATE_DOWN; p->draw = false;
    respawn[p->num] = 90;
    gChargeTimers[p->num] = 0;
}
void OriginalCoop_CameraUpdate(Player* p) {
    if (!Coop_Enabled() || p->num == 0) { OriginalCoop_OriginalCameraUpdate(p); return; }
    if (!p->draw) { p->cam = gPlayer[0].cam; p->camRoll = gPlayer[0].camRoll; return; }
    f32 saved[6] = {gCsCamEyeX,gCsCamEyeY,gCsCamEyeZ,gCsCamAtX,gCsCamAtY,gCsCamAtZ};
    OSContPad *hold = gInputHold, *press = gInputPress;
    f32 overhead = sOverheadCamDist;
    gInputHold = &gControllerHold[p->num]; gInputPress = &gControllerPress[p->num];
    /* Retail rail cameras assume their pilot is at the scene's depth origin. */
    f32 depth = gLevelMode == LEVELMODE_ON_RAILS && p->state == PLAYERSTATE_ACTIVE
                    ? p->pos.z + gPathProgress : 0;
    p->pos.z -= depth; p->trueZpos -= depth;
    p->cam.eye.z -= depth; p->cam.at.z -= depth;
    OriginalCoop_OriginalCameraUpdate(p);
    p->pos.z += depth; p->trueZpos += depth;
    p->cam.eye.z += depth; p->cam.at.z += depth;
    gInputHold = hold; gInputPress = press; sOverheadCamDist = overhead;
    gCsCamEyeX=saved[0]; gCsCamEyeY=saved[1]; gCsCamEyeZ=saved[2];
    gCsCamAtX=saved[3]; gCsCamAtY=saved[4]; gCsCamAtZ=saved[5];
}
void OriginalCoop_ShotCollision(PlayerShot* shot) {
    s32 cameras = gCamCount, source = shot->sourceId;
    s32 strength = gLaserStrength[0];
    if (Coop_Enabled() && gCurrentLevel == LEVEL_KATINA && (u32)source < 4) {
        gLaserStrength[0] = gLaserStrength[source]; shot->sourceId = 0;
    }
    if (Coop_Enabled() && (u32)shot->sourceId < 4) gCamCount = 0;
    OriginalCoop_OriginalShotCollision(shot);
    shot->sourceId = source; gLaserStrength[0] = strength;
    gCamCount = cameras;
}
void Coop_ActorDamage(PlayerShot* shot, Actor* actor, s32 hit) {
    ML_PlayerShot_ApplyDamageToActor(shot, actor, hit);
    if (Coop_Enabled() && (u32)shot->sourceId < 4 && actor->dmgSource == shot->sourceId + 1)
        actor->dmgSource = 1;
}
void OriginalCoop_ExplosionDamage(PlayerShot* shot, s32 damage) {
    s32 source = shot->sourceId;
    if (Coop_Enabled() && (u32)source < 4) shot->sourceId = 0;
    OriginalCoop_OriginalExplosionDamage(shot, damage);
    shot->sourceId = source;
}
void OriginalCoop_BombUpdate(PlayerShot* shot) {
    s32 main = gMainController;
    if (Coop_Enabled() && (u32)shot->sourceId < 4) gMainController = shot->sourceId;
    OriginalCoop_OriginalBombUpdate(shot);
    gMainController = main;
}
void OriginalCoop_EnemyLaser(Effect* effect) {
    OriginalCoop_OriginalEnemyLaser(effect);
    if (!Coop_Enabled() || effect->obj.status == OBJ_FREE || !flying()) return;
    for (s32 i = 1; i < gCoopPlayers; i++) {
        Player* p = &gPlayer[i];
        if (p->draw && p->state == PLAYERSTATE_ACTIVE && !p->mercyTimer &&
            fabsf(p->trueZpos - effect->obj.pos.z) < 50 &&
            fabsf(p->pos.x - effect->obj.pos.x) < 30 && fabsf(p->pos.y - effect->obj.pos.y) < 30) {
            if (p->barrelRollAlpha) { effect->vel.x = -effect->vel.x; effect->vel.z = -effect->vel.z; p->deflectCount++; }
            else { Player_ApplyDamage(p, 0, effect->info.damage); Object_Kill(&effect->obj, effect->sfxSource); }
            return;
        }
    }
}
#include "../../../src/engine/charge_shot_hud.inc"

void OriginalCoop_BombCounterDraw(f32 x, f32 y) {
    OriginalCoop_OriginalBombCounterDraw(x, y);
    if (gCamCount == 1) {
        s32 capacity = ML_GetCapacity(gPlayerNum);
        if (capacity != 0) {
            RCP_SetupDL(&gMasterDisp, SETUPDL_78);
            HUD_DrawChargeShotIcons(x, y, capacity, D_hud_80161708);
        }
    }
}

void Coop_DrawHUD(void) {
    s32 slot = gPlayerNum;
    f32 x = (slot & 1) * 160 + 8, y = (slot / 2) * 120 + 8;
    if (slot >= gCoopPlayers) { text(x, y, "CO-OP CAMPAIGN", 0); return; }
    RCP_SetupDL(&gMasterDisp, SETUPDL_83);
    gDPSetPrimColor(gMasterDisp++, 0, 0, gCoopPilotColors[slot][0], gCoopPilotColors[slot][1], gCoopPilotColors[slot][2], 255);
    if (!gControllerPlugged[slot]) {
        Graphics_DisplaySmallText(x, y + 25, 0.7f, 0.7f, "CONNECT CONTROLLER");
        return;
    }
    s32 maximum = gGoldRingCount[slot] >= 3 ? 511 : 255;
    s32 shield = gPlayer[slot].shields;
    if (shield < 0) shield = 0;
    if (shield > maximum) shield = maximum;
    Graphics_FillRectangle(&gMasterDisp, x, y + 13, x + 83, y + 21, 170, 180, 190, 255);
    Graphics_FillRectangle(&gMasterDisp, x + 1, y + 14, x + 82, y + 20, 15, 20, 25, 255);
    RCP_SetupDL(&gMasterDisp, SETUPDL_78);
    gDPSetPrimColor(gMasterDisp++, 0, 0, 255, 255, 255, 255);
    if (shield) Coop_TextureRectCI8(&gMasterDisp, sCoopShieldTex, sCoopShieldTLUT, 48, 4,
                                      x + 2, y + 15, 79.0f / 48, 1, 48.0f * shield / maximum, 4);
    for (s32 i = 0; i < gBombCount[slot] && i < 9; i++)
        Lib_TextureRect_CI4(&gMasterDisp, aVsBombIconTex, aVsBombIconTLUT, 16, 16, x + i * 10, y + 25, .6f, .6f);
    Graphics_FillRectangle(&gMasterDisp, x + 96, y + 15, x + 136, y + 19, 40, 40, 40, 180);
    s32 remaining = 40 - (s32)(gPlayer[slot].boostMeter * .4f);
    if (remaining > 0) Graphics_FillRectangle(&gMasterDisp, x + 96, y + 15, x + 96 + remaining, y + 19,
                                             gCoopPilotColors[slot][0], gCoopPilotColors[slot][1], gCoopPilotColors[slot][2], 255);
    RCP_SetupDL(&gMasterDisp, SETUPDL_83);
    gDPSetPrimColor(gMasterDisp++, 0, 0, 255, 255, 255, 255);
    if (respawn[slot]) Graphics_DisplaySmallText(x, y + 80, 0.8f, 0.8f, "REJOINING");
}
void OriginalCoop_StatusDraw(void) {
    if (Coop_Enabled() && gGameState == GSTATE_PLAY) gPlayerNum = 0;
    OriginalCoop_OriginalStatusDraw();
    if (Coop_Enabled() && gGameState == GSTATE_PLAY && gCamCount > 1) {
        s32 slot = gPlayerNum;
        gPlayerNum = 0;
        OriginalCoop_OriginalRadioDraw();
        HUD_PauseScreen_Update();
        gPlayerNum = slot;
    }
}

void OriginalCoop_GameDraw(s32 slot) {
    if (Coop_Enabled() && gDrawMode == DRAW_PLAY && gCamCount > 1 && slot >= gCoopPlayers) {
        s32 x = (slot & 1) * 160, y = (slot / 2) * 120;
        Graphics_FillRectangle(&gMasterDisp, x, y, x + 159, y + 119, 0, 0, 0, 255);
        gPlayerNum = slot;
        Coop_DrawHUD();
        return;
    }
    drawingPlayers = true;
    OriginalCoop_OriginalGameDraw(slot);
    drawingPlayers = false;
    if (Coop_Enabled() && gDrawMode == DRAW_PLAY && gCamCount > 1 && !gPlayer[slot].draw) Coop_DrawHUD();
}

void OriginalCoop_GameState(void) {
    s32 destination = gNextGameState != GSTATE_NONE ? gNextGameState : gGameState;
    bool leaving = destination == GSTATE_TITLE || destination == GSTATE_MENU ||
                   destination == GSTATE_VS_INIT || destination == GSTATE_ENDING;
    if (Coop_Enabled() && (gNextGameState != GSTATE_NONE || leaving) && gPlayer == players) {
        for (s32 i = 0; i < gCoopPlayers; i++) {
            if (players[i].sfx.srcPos) {
                Audio_StopPlayerNoise(i);
                Audio_KillSfxBySource(players[i].sfxSource);
            }
        }
    }
    if (Coop_Enabled() && (leaving || (gNextGameState != GSTATE_NONE && gNextGameState != GSTATE_PLAY))) {
        gCamCount = 1;
        gNextVsViewScale = 0;
    }
    if (leaving) endCampaign();
    OriginalCoop_OriginalGameState();
}

void OriginalCoop_OriginalReticle(Player*);
void OriginalCoop_OriginalArwingCharge(Player*);
void OriginalCoop_OriginalTankCharge(Player*);
void ML_Display_LockOnIndicator(void);
void Original_Display_LockOnIndicator(void);
extern Vec3f D_display_801613E0[2];
extern Gfx D_1024F60[];
static f32 reticleScale[4] = {1,1,1,1};

static void tintCommands(Gfx* first, s32 slot, bool environmentOnly) {
    u32 rgb = (gCoopPilotColors[slot][0] << 24) | (gCoopPilotColors[slot][1] << 16) | (gCoopPilotColors[slot][2] << 8);
    for (; first < gMasterDisp; first++) {
        u32 op = first->words.w0 >> 24;
        if (op == G_SETENVCOLOR || (!environmentOnly && op == G_SETPRIMCOLOR))
            first->words.w1 = rgb | (first->words.w1 & 255);
    }
}
void OriginalCoop_Reticle(Player* p) {
    if (!Coop_Enabled()) { OriginalCoop_OriginalReticle(p); return; }
    if (gPlayerNum != p->num || !p->draw ||
        (p->form != FORM_ARWING && p->form != FORM_LANDMASTER) ||
        !((gGameState == GSTATE_PLAY && p->state == PLAYERSTATE_ACTIVE) || gGameState == GSTATE_MENU)) return;
    s32 slot = p->num;
    for (s32 i = 0; i < 2; i++) {
        Vec3f* at = &D_display_801613E0[i];
        Matrix_Push(&gGfxMatrix);
        Matrix_Translate(gGfxMatrix, at->x, at->y, at->z, MTXF_APPLY);
        RCP_SetupDL(&gMasterDisp, SETUPDL_63);
        gDPSetPrimColor(gMasterDisp++, 0, 0, gCoopPilotColors[slot][0], gCoopPilotColors[slot][1], gCoopPilotColors[slot][2], 255);
        gDPSetEnvColor(gMasterDisp++, gCoopPilotColors[slot][0], gCoopPilotColors[slot][1], gCoopPilotColors[slot][2], 255);
        if (i == 1) {
            Math_SmoothStepToF(&reticleScale[slot], gChargeTimers[slot] >= 20 ? 2 : 1, 1, .4f, 0);
            Matrix_Scale(gGfxMatrix, reticleScale[slot], reticleScale[slot], 1, MTXF_APPLY);
        }
        Matrix_Scale(gGfxMatrix, 4, 4, 4, MTXF_APPLY);
        Matrix_SetGfxMtx(&gMasterDisp);
        gSPDisplayList(gMasterDisp++, D_1024F60);
        Matrix_Pop(&gGfxMatrix);
    }
}
void OriginalCoop_PlayerSfx(Player* p) {
    OriginalCoop_OriginalPlayerSfx(p);
    if (Coop_Enabled() && drawingPlayers && gCamCount > 1) {
        Vec3f position = {p->pos.x, p->pos.y, p->trueZpos + p->zPath};
        Matrix_MultVec3f(gGfxMatrix, &position, &teammateView[p->num]);
    }
}
static void drawCrewMark(s32 slot) {
    static const s32 crewSlot[] = {0, 3, 2, 1};
    Gfx* source = SEGMENTED_TO_VIRTUAL(sCoopCrewMarkDLs[crewSlot[gCoopPilotIds[slot]]]);
    for (s32 index = 0; index < 32 && (source[index].words.w0 >> 24) != (u8)G_ENDDL; index++) {
        Gfx command = source[index];
        if (command.words.w0 == 0xFD100000) {
            u16* palette = SEGMENTED_TO_VIRTUAL(command.words.w1);
            for (s32 color = 0; color < 16; color++) markerPalettes[slot][color] = palette[color];
            u8* rgb = gCoopPilotColors[slot];
            markerPalettes[slot][0] = ((rgb[0] >> 3) << 11) | ((rgb[1] >> 3) << 6) | ((rgb[2] >> 3) << 1) | 1;
            command.words.w1 = (u32)markerPalettes[slot];
        }
        *gMasterDisp++ = command;
    }
}
static void drawTeammateMarks(void) {
    gCoopMarkerMask[gPlayerNum] = 0;
    if (!Coop_Enabled() || gCamCount == 1 || (gGameFrameCount & 4)) return;
    RCP_SetupDL_40();
    for (s32 i = 0; i < gCoopPlayers; i++) {
        Vec3f* at = &teammateView[i];
        if (i == gPlayerNum || !gPlayer[i].draw || !gControllerPlugged[i] || at->z >= 0) continue;
        f32 scale = __builtin_sqrtf(at->x * at->x + at->y * at->y + at->z * at->z) * .0015f;
        if (scale > 100) scale = 100;
        if (scale < 1) scale = 1;
        Matrix_Push(&gGfxMatrix);
        Matrix_Translate(gGfxMatrix, at->x, at->y, at->z, MTXF_APPLY);
        Matrix_Scale(gGfxMatrix, scale * .25f, scale * .25f, 1, MTXF_APPLY);
        Matrix_Translate(gGfxMatrix, 0, 150, 0, MTXF_APPLY);
        Matrix_SetGfxMtx(&gMasterDisp);
        gDPSetTextureFilter(gMasterDisp++, G_TF_POINT);
        drawCrewMark(i);
        Matrix_Pop(&gGfxMatrix);
        gCoopMarkerMask[gPlayerNum] |= 1 << i;
    }
    gDPSetTextureFilter(gMasterDisp++, G_TF_BILERP);
}
void Coop_LockIndicator(void) {
    Gfx* first = gMasterDisp;
    if (Coop_Enabled() && gPlayerNum > 0) Original_Display_LockOnIndicator();
    else ML_Display_LockOnIndicator();
    tintCommands(first, gPlayerNum, false);
    drawTeammateMarks();
}
void OriginalCoop_ArwingCharge(Player* p) {
    Gfx* first = gMasterDisp;
    OriginalCoop_OriginalArwingCharge(p);
    tintCommands(first, p->num, true);
}
void OriginalCoop_TankCharge(Player* p) {
    Gfx* first = gMasterDisp;
    OriginalCoop_OriginalTankCharge(p);
    tintCommands(first, p->num, true);
}

void ML_Actor_DrawOnRails(Actor*);
void ML_Actor_DrawAllRange(Actor*);
void Original_Actor_DrawOnRails(Actor*);
void Original_Actor_DrawAllRange(Actor*);
void Coop_DrawOnRails(Actor* actor) {
    if (Coop_Enabled() && gPlayerNum != 0) Original_Actor_DrawOnRails(actor);
    else ML_Actor_DrawOnRails(actor);
}
void Coop_DrawAllRange(Actor* actor) {
    if (Coop_Enabled() && gPlayerNum != 0) Original_Actor_DrawAllRange(actor);
    else ML_Actor_DrawAllRange(actor);
}

static Vtx sCoopLaserVertices[] = {
    VTX(-6,0,-150,0,0,255,255,255,255), VTX(6,0,-150,0,0,255,255,255,255),
    VTX(6,0,150,0,0,255,255,255,255), VTX(-6,0,150,0,0,255,255,255,255),
    VTX(0,-6,-150,0,0,255,255,255,255), VTX(0,6,-150,0,0,255,255,255,255),
    VTX(0,6,150,0,0,255,255,255,255), VTX(0,-6,150,0,0,255,255,255,255),
};
static Gfx sCoopLaserMesh[] = {
    gsSPVertex(sCoopLaserVertices,8,0),
    gsSP2Triangles(0,1,2,0,0,2,3,0), gsSP2Triangles(4,5,6,0,4,6,7,0), gsSPEndDisplayList(),
};
bool Coop_DrawLaser(PlayerShot* shot) {
    s32 slot = shot->sourceId;
    if (!Coop_Enabled() || (u32)slot >= 4) return false;
    s32 twin = gLaserStrength[slot] > LASERS_SINGLE;
    RCP_SetupDL(&gMasterDisp, SETUPDL_29);
    gSPClearGeometryMode(gMasterDisp++, G_LIGHTING | G_CULL_BACK | G_FOG);
    gSPTexture(gMasterDisp++, 0, 0, 0, G_TX_RENDERTILE, G_OFF);
    gDPSetCycleType(gMasterDisp++, G_CYC_1CYCLE);
    gDPSetRenderMode(gMasterDisp++, G_RM_AA_ZB_OPA_SURF, G_RM_AA_ZB_OPA_SURF2);
    gDPSetCombineMode(gMasterDisp++, G_CC_PRIMITIVE, G_CC_PRIMITIVE);
    for (s32 i = 0; i <= twin; i++) {
        Matrix_Push(&gGfxMatrix);
        Matrix_Translate(gGfxMatrix, twin ? (i ? -36 : 36) : 0, 0, 0, MTXF_APPLY);
        if (gLaserStrength[slot] == LASERS_HYPER) Matrix_Scale(gGfxMatrix, 1.5f, 1.5f, 1, MTXF_APPLY);
        gDPSetPrimColor(gMasterDisp++, 0, 0, gCoopPilotColors[slot][0], gCoopPilotColors[slot][1], gCoopPilotColors[slot][2], 255);
        Matrix_SetGfxMtx(&gMasterDisp);
        gSPDisplayList(gMasterDisp++, sCoopLaserMesh);
        Matrix_Scale(gGfxMatrix, .3f, .3f, 1, MTXF_APPLY);
        gDPSetPrimColor(gMasterDisp++, 0, 0, 255, 255, 255, 255);
        Matrix_SetGfxMtx(&gMasterDisp);
        gSPDisplayList(gMasterDisp++, sCoopLaserMesh);
        Matrix_Pop(&gGfxMatrix);
    }
    return true;
}
void OriginalCoop_OriginalShotDraw(PlayerShot*);
void OriginalCoop_ShotDraw(PlayerShot* shot) {
    if (!Coop_Enabled()) { OriginalCoop_OriginalShotDraw(shot); return; }
    Gfx* first = gMasterDisp;
    s32 timer = shot->timer;
    /* One pilot's view cannot cull a projectile another pilot can still see. */
    if (timer < 10) shot->timer = 10;
    OriginalCoop_OriginalShotDraw(shot);
    shot->timer = timer;
    if ((u32)shot->sourceId < 4)
        tintCommands(first, shot->sourceId, shot->obj.id != PLAYERSHOT_TANK && shot->obj.id != PLAYERSHOT_ON_FOOT);
}

/* The retail pools were sized for one campaign scene or four small arenas.
   This builder reserves both frame pools in Expansion Pak RAM. */
typedef struct {
    Gfx commands[0x3000];
    Mtx matrices[0x1000];
    Lightsn lights[0x200];
} CoopGraphics;
_Static_assert(sizeof(CoopGraphics) * 2 <= 0xF0000, "co-op graphics reservation");
s32 gCoopGraphicsUsage[3];
void OriginalCoop_OriginalGameUpdate(void);
void OriginalCoop_GameUpdate(void) {
    if (!Coop_Enabled()) { OriginalCoop_OriginalGameUpdate(); return; }
    CoopGraphics* frames = (CoopGraphics*)0x80510000;
    CoopGraphics* frame = &frames[gGfxPool == &gGfxPools[1]];
    Gfx* resume = gMasterDisp;
    gSPDisplayList(resume++, frame->commands);
    gMasterDisp = frame->commands;
    gGfxMtx = frame->matrices;
    gLight = frame->lights;
    OriginalCoop_OriginalGameUpdate();
    gSPEndDisplayList(gMasterDisp++);
    s32 usage[3] = {gMasterDisp - frame->commands, gGfxMtx - frame->matrices, gLight - frame->lights};
    for (s32 i = 0; i < 3; i++) if (usage[i] > gCoopGraphicsUsage[i]) gCoopGraphicsUsage[i] = usage[i];
    /* The retail task still submits its short root list and its normal sync. */
    gMasterDisp = resume;
}

void OriginalCoop_OriginalSearchLock(PlayerShot*);
bool ML_PlayerShot_FindLockTarget(PlayerShot*);
extern f32 D_display_801615A8[4], D_display_801615B8[4];
void OriginalCoop_SearchLock(PlayerShot* shot) {
    s32 main = gMainController;
    if (Coop_Enabled() && (u32)shot->sourceId < 4) gMainController = shot->sourceId;
    OriginalCoop_OriginalSearchLock(shot);
    gMainController = main;
}
bool Coop_FindLockTarget(PlayerShot* shot) {
    s32 slot = shot->sourceId;
    if (!Coop_Enabled() || slot == 0 || (u32)slot >= 4) return ML_PlayerShot_FindLockTarget(shot);
    f32 range = gLevelMode == LEVELMODE_ON_RAILS ? 300 : 200;
    for (s32 i = 0; i < ARRAY_COUNT(gActors); i++) {
        Actor* actor = &gActors[i];
        if (actor->obj.status != OBJ_ACTIVE || actor->info.targetOffset == 0 || actor->lockOnTimers[slot] ||
            fabsf(shot->obj.pos.x - actor->obj.pos.x) > range ||
            fabsf(shot->obj.pos.y - actor->obj.pos.y - actor->info.targetOffset) > range ||
            fabsf(shot->obj.pos.z - actor->obj.pos.z) > range) continue;
        actor->lockOnTimers[slot] = 20;
        Object_PlayerSfx(gPlayer[slot].sfxSource, NA_SE_LOCK_ON, slot);
        for (s32 j = 0; j < ARRAY_COUNT(gPlayerShots); j++)
            if (gPlayerShots[j].obj.id == PLAYERSHOT_LOCK_SEARCH && gPlayerShots[j].sourceId == slot)
                Object_Kill(&gPlayerShots[j].obj, gPlayerShots[j].sfxSource);
        D_display_801615B8[slot] = 3;
        D_display_801615A8[slot] = 300;
        return true;
    }
    return false;
}
