// Native adaptation of rom/reverse-story's local co-op. The mission owns one
// scroll position, route and cutscene timeline. Pilots own their motion and input.
#include "campaign_coop.h"
#include "sf64net.h"
#include "crew_roster.h"
#include "venom_mission.h"
#include <string.h>

extern f32 sOverheadCamDist;
void Player_Update(Player*);
void Camera_Update(Player*);
void HUD_VS_ShieldGaugeTex_Draw(f32, f32, f32, f32, f32);
void HUD_VS_BombIcon_Draw(f32, f32, f32, f32);
void HUD_PauseScreen_Update(void);
#define COOP_DEPTH_SPACING 400.0f
static s32 gCoopPlayers;
static s32 initialized[4], respawn[4], topology[4], equipped[4];

bool Coop_Enabled(void) {
    return gCoopPlayers >= 2 && !gVersusMode && gCurrentLevel != LEVEL_VERSUS;
}

void Coop_Init(void) {
    s32 requested = CVarGetInteger("gCampaignPlayers", 1);
    gCoopPlayers = !Net_Enabled() && !gVersusMode && gCurrentLevel != LEVEL_TRAINING && requested >= 2 && requested <= 4 ? requested : 1;
    if (!Coop_Enabled()) return;
    memset(gPlayer, 0, 4 * sizeof(*gPlayer));
    memset(initialized, 0, sizeof(initialized));
    memset(respawn, 0, sizeof(respawn));
    if (!gMissionNumber && !gSavedObjectLoadIndex && !VenomMission_IsEscape()) memset(equipped, 0, sizeof(equipped));
    gNextVsViewScale = gVsViewScale = 1.5f;
}

void Coop_Leave(void) {
    if (!Coop_Enabled()) return;
    for (s32 i = 1; i < gCoopPlayers; ++i) {
        if (!initialized[i]) continue;
        Audio_StopPlayerNoise(i);
        Audio_KillSfxBySource(gPlayer[i].sfxSource);
    }
    gCoopPlayers = gCamCount = 1;
    gPlayerNum = 0;
    gNextVsViewScale = gVsViewScale = 0;
}

static bool flying(void) {
    return gPlayer[0].state == PLAYERSTATE_ACTIVE || gPlayer[0].state == PLAYERSTATE_U_TURN;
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
    if (!Coop_Enabled()) { Player_Update(p); return; }
    if (slot == 0) {
        gCamCount = 1;
        Player_Update(p);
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
    Player_Update(p);
    gCamCount = 4;
    gMainController = main;
    gInputHold = &gControllerHold[main]; gInputPress = &gControllerPress[main];
    gControllerRumble = &gControllerRumbleFlags[main];
    gPathVelX = pathX; gPathVelY = pathY;
    gPathProgress = progress; gPathVelZ = velocity; gPathTexScroll = scroll; gPathGroundScroll = ground;
    if (gLevelMode == LEVELMODE_ON_RAILS) copyPath(p);
}
bool Coop_Down(Player* p) {
    if (!Coop_Enabled() || p->num == 0) return false;
    Audio_StopPlayerNoise(p->num);
    p->state = PLAYERSTATE_DOWN; p->draw = false;
    respawn[p->num] = 90;
    gChargeTimers[p->num] = 0;
    return true;
}
void Coop_CameraUpdate(Player* p) {
    if (!Coop_Enabled() || p->num == 0) { Camera_Update(p); return; }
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
    Camera_Update(p);
    p->pos.z += depth; p->trueZpos += depth;
    p->cam.eye.z += depth; p->cam.at.z += depth;
    gInputHold = hold; gInputPress = press; sOverheadCamDist = overhead;
    gCsCamEyeX=saved[0]; gCsCamEyeY=saved[1]; gCsCamEyeZ=saved[2];
    gCsCamAtX=saved[3]; gCsCamAtY=saved[4]; gCsCamAtZ=saved[5];
}
void Coop_EnemyLaser(Effect* effect) {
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

bool Coop_DrawView(s32 slot) {
    return !Coop_Enabled() || gCamCount == 1 || (slot < gCoopPlayers && gPlayer[slot].draw);
}

const u8* Coop_Color(s32 slot) {
    static const u8 colors[][3] = {
        {255,65,40}, {255,220,0}, {100,135,255}, {0,220,160},
        {155,185,88}, {204,147,233}, {239,155,101},
        {101,181,121}, {230,143,185}, {231,128,208}
    };
    _Static_assert(ARRAY_COUNT(colors) == CREW_ROSTER_PILOTS, "Each co-op pilot needs a HUD color");
    static u8 tinted[4][3];
    int role = CrewRoster_PlayerSlot(slot);
    const u8* base = colors[CrewRoster_Pilot(role)];
    int hue = CrewRoster_Hue(role);
    for (int c = 0; c < 3; ++c) {
        tinted[slot][c] = hue == 3 ? 255 - base[c] : base[(c + hue) % 3];
    }
    return tinted[slot];
}

void Coop_DrawHUD(void) {
    for (s32 i = 0; i < 4; ++i) {
        f32 x = (i & 1) * 160 + 8, y = (i / 2) * 120 + 8;
        if (!Coop_DrawView(i)) Graphics_FillRectangle(&gMasterDisp,x-8,y-8,x+151,y+111,0,0,0,255);
        if (i >= gCoopPlayers) continue;
        const u8* color = Coop_Color(i);
        RCP_SetupDL(&gMasterDisp, SETUPDL_83);
        gDPSetPrimColor(gMasterDisp++, 0, 0, color[0], color[1], color[2], 255);
        Graphics_DisplaySmallNumber(x, y, i+1);
        Graphics_DisplaySmallText(x+13,y,0.8f,0.8f,(char*)CrewRoster_Name(CrewRoster_PlayerSlot(i)));
        if (!Coop_DrawView(i)) {
            Graphics_DisplaySmallText(x,y+40,0.7f,0.7f,respawn[i] ? "REJOINING" : "CONNECT CONTROLLER");
            continue;
        }
        f32 health = gPlayer[i].shields / (gGoldRingCount[i] >= 3 ? 511.0f : 255.0f);
        Graphics_FillRectangle(&gMasterDisp,x,y+13,x+82,y+20,15,20,25,255);
        RCP_SetupDL(&gMasterDisp, SETUPDL_78);
        gDPSetPrimColor(gMasterDisp++, 0, 0, 255, 255, 255, 255);
        if (health > 0) HUD_VS_ShieldGaugeTex_Draw(x+1,y+15,1.65f,1,health > 1 ? 1 : health);
        for (s32 b = 0; b < gBombCount[i] && b < 9; ++b)
            HUD_VS_BombIcon_Draw(x+b*10,y+25,0.6f,0.6f);
        s32 remaining = 40 - (s32)(gPlayer[i].boostMeter * 0.4f);
        Graphics_FillRectangle(&gMasterDisp,x+96,y+15,x+136,y+19,40,40,40,180);
        if (remaining > 0) Graphics_FillRectangle(&gMasterDisp,x+96,y+15,x+96+remaining,y+19,
                                                  color[0],color[1],color[2],255);
    }
    Radio_Draw();
    HUD_PauseScreen_Update();
}
