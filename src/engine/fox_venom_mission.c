#include "global.h"
#include "campaign.h"
#include "i1.h"
#include "venom_mission.h"
#include "assets/ast_venom_1.h"
#include <stdlib.h>
#include <stdio.h>

#define VENOM_ARRIVAL_FRAMES 250
enum {
    VENOM_WINGMAN_LAST = ARRAY_COUNT(gActors) - 1,
    VENOM_WINGMAN_FIRST = ARRAY_COUNT(gActors) - 3,
};

VenomMissionPhase gVenomMissionPhase;
f32 gVenomEscapeLength;
s32 gVenomEscapeObjectCount;
static ObjectInit sEscapeObjects[2048];

static const ALIGN_ASSET(2) char sStarFoxArwingDL[] =
    "__OTR__venom_starfox/ast_enmy_planet/D_ENMY_PLANET_40018A0";

extern Vec3f sStarWolfSpawnPos[4];
extern f32 sStarWolfVE2SpawnRot[4];
extern void ActorAllRange_SpawnStarWolf(void);
extern void Venom1_80198414(void);
extern void Camera_UpdateArwingOnRails(Player*);
extern void HUD_ShieldGaugeBars_Draw(f32, f32, f32, f32, f32);

bool VenomMission_IsArena(void) {
    return Campaign_IsReverse() && (gCurrentLevel == LEVEL_VENOM_2) && (gLevelPhase == 0);
}

bool VenomMission_IsEscape(void) {
    return Campaign_IsReverse() && (gCurrentLevel == LEVEL_VENOM_1) && (gLevelPhase == VENOM_ESCAPE_LEVEL_PHASE);
}

static void VenomMission_EntryPose(s32 ship, s32 frame, Vec3f* pos, Vec3f* rot) {
    static const Vec3f landing[4] = {
        { 0.0f, 650.0f, 3500.0f }, { -600.0f, 730.0f, 3900.0f },
        { 600.0f, 800.0f, 4100.0f }, { 0.0f, 920.0f, 4300.0f },
    };
    f32 settle = (frame - 180.0f) / 70.0f;
    if (settle < 0.0f) settle = 0.0f;
    if (settle > 1.0f) settle = 1.0f;
    settle = settle * settle * (3.0f - 2.0f * settle);

    /* Original Wolfen II entry: 40 units/frame, heading 225, descending 20 degrees. */
    pos->x = sStarWolfSpawnPos[ship].x + SIN_DEG(225.0f) * COS_DEG(20.0f) * 40.0f * frame;
    pos->y = sStarWolfSpawnPos[ship].y - SIN_DEG(20.0f) * 40.0f * frame;
    pos->z = sStarWolfSpawnPos[ship].z + COS_DEG(225.0f) * COS_DEG(20.0f) * 40.0f * frame;
    pos->x += (landing[ship].x - pos->x) * settle;
    pos->y += (landing[ship].y - pos->y) * settle;
    pos->z += (landing[ship].z - pos->z) * settle;
    rot->x = 20.0f * (1.0f - settle);
    rot->y = 225.0f + 135.0f * settle;
    rot->z = sStarWolfVE2SpawnRot[ship];
    if (rot->z > 180.0f) rot->z -= 360.0f;
    rot->z *= 1.0f - (f32) frame / VENOM_ARRIVAL_FRAMES;
}

static bool VenomMission_CloudOpening(Player* player) {
    static const Vec3f closeupEyeOffset = { -200.0f, 100.0f, -300.0f };
    if (player->csState == 0) {
        player->pos.x = player->pos.z = player->trueZpos = player->camDist = 0.0f;
        player->rot.x = player->rot.y = player->rot.z = player->yRot_114 = player->bankAngle = 0.0f;
        player->baseSpeed = 0.0f;
        player->vel.x = player->vel.y = player->vel.z = 0.0f;
        player->wingPosition = 1;
        player->camRoll = 0.0f;
        gProjectFar = 51200.0f;
        AUDIO_PLAY_BGM(NA_BGM_START_DEMO);
    } else if ((gCsFrameCount > 60) && (gControllerPress[gMainController].button & START_BUTTON)) {
        player->csState = 9;
        player->csTimer = 0;
        Audio_ClearVoice();
    }
    if (!Cutscene_CloudOpening(player, VENOM_WINGMAN_FIRST, 6000.0f + VENOM_CLOUD_ALTITUDE_OFFSET,
                               &closeupEyeOffset, false)) return true;

    for (s32 i = VENOM_WINGMAN_FIRST; i <= VENOM_WINGMAN_LAST; i++) {
        Object_Kill(&gActors[i].obj, gActors[i].sfxSource);
    }
    for (s32 i = 0; i < ARRAY_COUNT(gEffects); i++) {
        if (gEffects[i].obj.id == OBJ_EFFECT_CLOUDS) Object_Kill(&gEffects[i].obj, gEffects[i].sfxSource);
    }
    gVenomMissionPhase = VENOM_ARRIVAL;
    gProjectFar = 12800.0f;
    gCsFrameCount = player->csState = player->csTimer = 0;
    player->camRoll = player->camDist = player->yBob = player->rockAngle = 0.0f;
    player->wingPosition = 0;
    player->arwing.wingsZrot = player->arwing.teamFaceXrot = 0.0f;
    player->arwing.upperRightFlapYrot = player->arwing.upperLeftFlapYrot = 0.0f;
    player->arwing.bottomRightFlapYrot = player->arwing.bottomLeftFlapYrot = 0.0f;
    player->unk_190 = player->unk_194 = 0.0f;
    D_ctx_80177950 = 1.0f;
    for (s32 i = 0; i < ARRAY_COUNT(gPlayerGlareAlphas); i++) gPlayerGlareAlphas[i] = 0;
    Audio_ClearVoice();
    return false;
}


typedef enum RivalRadioEvent {
    RIVAL_ATTACK,
    RIVAL_HIT,
    RIVAL_RETREAT,
    RIVAL_THANKS,
    RIVAL_FRIENDLY_FIRE,
    RIVAL_VICTORY,
} RivalRadioEvent;

static s32 sRivalIntroLine;
static s32 sRivalNextIntroFrame;

static s32 VenomMission_EnemyPilot(s32 character) {
    switch (character & ~1) {
        case RCID_WOLF: case RCID_WOLF_2: return 0;
        case RCID_LEON: case RCID_LEON_2: return 1;
        // Fichina's script pairs Pigma with Peppy and Andrew with Slippy.
        // The opening Venom arena instead uses the HUD's pilot order.
        case RCID_PIGMA: case RCID_PIGMA_2: return Campaign_IsFichinaRematch() ? 3 : 2;
        case RCID_ANDREW: case RCID_ANDREW_2: return Campaign_IsFichinaRematch() ? 2 : 3;
        default: return -1;
    }
}

const char* VenomMission_RadioName(s32 character) {
    static const char* names[] = { "FOX", "FALCO", "SLIPPY", "PEPPY" };
    s32 pilot = VenomMission_EnemyPilot(character);
    return pilot >= 0 && (VenomMission_IsArena() || Campaign_IsFichinaRematch()) ? names[pilot] : NULL;
}

u16* VenomMission_RadioPortrait(s32 character) {
    static const ALIGN_ASSET(2) char portraits[4][2][96] = {
        { "__OTR__venom_starfox/ast_common/aFoxPortraitTex", "__OTR__venom_starfox/ast_common/D_1006000" },
        { "__OTR__venom_starfox/ast_common/aFalcoPortraitTex", "__OTR__venom_starfox/ast_common/D_10041C0" },
        { "__OTR__venom_starfox/ast_common/aSlippyPortraitTex", "__OTR__venom_starfox/ast_common/D_100E820" },
        { "__OTR__venom_starfox/ast_common/aPeppyPortraitTex", "__OTR__venom_starfox/ast_common/D_100C9E0" },
    };
    s32 pilot = VenomMission_EnemyPilot(character);
    static const char* const rematch[4][2] = {
        { "fichina/fox_closed", "fichina/fox_talking" },
        { "fichina/falco_closed", "fichina/falco_talking" },
        { "fichina/slippy_closed", "fichina/slippy_talking" },
        { "fichina/peppy_closed", "fichina/peppy_talking" },
    };
    if (pilot < 0) return NULL;
    if (Campaign_IsFichinaRematch()) return ResourceGetDataByName(rematch[pilot][character & 1]);
    if (!VenomMission_IsArena()) return NULL;
    return (u16*) portraits[pilot][character & 1];
}

static s32 VenomMission_AllyPilot(RadioCharacterId character) {
    switch (character) {
        case RCID_FOX: case RCID_FOX_RED: case RCID_FOX_EXPERT: return 0;
        case RCID_FALCO: case RCID_FALCO_RED: return 1;
        case RCID_SLIPPY: case RCID_SLIPPY_RED: return 2;
        case RCID_PEPPY: case RCID_PEPPY_RED: return 3;
        default: return -1;
    }
}

static s32 VenomMission_AllyRadioEvent(s32 message) {
    switch (message) {
        case 9190: case 9200: case 9210: case 9211: case 9212: case 9213:
        case 20300: case 20301:
            return RIVAL_ATTACK;
        case 9100: case 9110: case 9120: case 9130: case 9140: case 9150:
        case 9151: case 9152: case 9153:
        case 19462: case 19463: case 19464: case 20310: case 20311: case 20312:
            return RIVAL_HIT;
        case 20220: case 20221: case 20222:
            return RIVAL_RETREAT;
        case 9160: case 9170: case 9180:
            return RIVAL_THANKS;
        case 20060: case 20070: case 20080: case 20190: case 20200: case 20210:
            return RIVAL_FRIENDLY_FIRE;
        case 9220: case 9230: case 9240:
            return RIVAL_VICTORY;
        default: return -1;
    }
}

void VenomMission_RouteRadio(u16** message, RadioCharacterId character, s32* voiceId) {
    /* Original Star Fox recordings follow the enemy roles. The playable crew
       keeps its own chatter voices while using Star Wolf's combat dialogue. */
    static const s16 enemyLines[4][3] = {
        { 19240, 19205, 20318 },
        { 9211, 20310, 20220 },
        { 9212, 20311, 20222 },
        { 9213, 20312, 20221 },
    };
    static const s16 enemyIntro[] = { 9285, 19463, 20300, 20304 };
    static const s16 allyLines[4][6] = {
        { 19454, 9369, 19458, 9434, 9369, 9431 },
        { 9340, 19459, 9366, 19455, 9369, 9432 },
        { 9360, 19461, 19461, 19457, 9369, 9434 },
        { 9350, 19460, 19460, 19456, 9369, 9434 },
    };
    char path[96];
    if (!VenomMission_IsArena() || gVenomMissionPhase != VENOM_STAR_FOX_BATTLE) return;
    s32 source = Message_RawId(*message);
    s32 target = source;
    s32 pilot = VenomMission_EnemyPilot(character);
    if (source < 0) return;
    if (pilot >= 0) {
        s32 event = 0;
        if ((source >= 19458 && source <= 19461) || (source >= 9365 && source <= 9368)) event = 2;
        else if ((source >= 19454 && source <= 19457) || source == 9369) event = 1;
        target = enemyLines[pilot][event];
        if (source >= 9250 && source <= 9285) target = enemyIntro[pilot];
        *voiceId = target;
    } else {
        pilot = VenomMission_AllyPilot(character);
        if (pilot < 0) return;
        s32 event = VenomMission_AllyRadioEvent(source);
        if (source != 9250 && source != 9260 && source != 9270 && source != 9280) {
            if (event < 0) return;
            target = allyLines[pilot][event];
        }
        *voiceId = 0;
    }
    snprintf(path, sizeof(path), "venom_starfox/ast_radio/gMsg_ID_%d", target);
    u16* replacement = ResourceGetDataByName(path);
    if (replacement) *message = replacement;
}

static void VenomMission_PlayRivalIntroductions(void) {
    static u16* messages[] = { gMsg_ID_9250, gMsg_ID_9285, gMsg_ID_9260, gMsg_ID_9280, gMsg_ID_9270 };
    static const RadioCharacterId speakers[] = { RCID_FOX, RCID_WOLF, RCID_FALCO, RCID_SLIPPY, RCID_PEPPY };
    if (sRivalIntroLine >= ARRAY_COUNT(messages) || gRadioState != 0 ||
        gAllRangeFrameCount < sRivalNextIntroFrame) return;
    RadioCharacterId speaker = speakers[sRivalIntroLine];
    s32 enemy = VenomMission_EnemyPilot(speaker);
    s32 ally = VenomMission_AllyPilot(speaker);
    if ((enemy >= 0 && gStarWolfTeamAlive[enemy] == 0) || (ally > 0 && gTeamShields[ally] <= 0)) {
        sRivalIntroLine++;
        return;
    }
    Radio_PlayMessage(messages[sRivalIntroLine], speaker);
    sRivalIntroLine++;
    sRivalNextIntroFrame = gAllRangeFrameCount + 45;
}

void VenomMission_Intro(Player* player) {
    if ((gVenomMissionPhase == VENOM_CLOUD_OPENING) && VenomMission_CloudOpening(player)) return;
    Vec3f rot;
    s32 frame = gCsFrameCount;
    f32 follow;
    if ((frame > 60) && (gControllerPress[gMainController].button & START_BUTTON)) {
        frame = gCsFrameCount = VENOM_ARRIVAL_FRAMES;
    }
    if (frame > VENOM_ARRIVAL_FRAMES) frame = VENOM_ARRIVAL_FRAMES;
    VenomMission_EntryPose(0, frame, &player->pos, &rot);
    player->trueZpos = player->pos.z;
    player->rot.x = -rot.x;
    player->rot.y = 0.0f;
    player->yRot_114 = rot.y - 180.0f;
    player->rot.z = player->bankAngle = rot.z;
    player->baseSpeed = 0.0f;
    player->vel.x = player->vel.y = player->vel.z = 0.0f;
    player->arwing.drawFace = true;
    follow = frame > 45 ? (frame - 45.0f) / 65.0f : 0.0f;
    if (follow > 1.0f) follow = 1.0f;
    f32 settle = frame > 180 ? (frame - 180.0f) / 70.0f : 0.0f;
    player->cam.eye.x = 4500.0f * (1.0f - follow) + (player->pos.x + 900.0f * (1.0f - settle)) * follow;
    player->cam.eye.y = 2500.0f * (1.0f - follow) + (player->pos.y + 300.0f - 130.0f * settle) * follow;
    player->cam.eye.z = 5000.0f * (1.0f - follow) + (player->pos.z + 500.0f - 1700.0f * settle) * follow;
    player->cam.at = player->pos;
    player->camRoll = 20.0f * (1.0f - follow);
    gFillScreenAlphaTarget = 0;
    gFillScreenAlphaStep = 16;
}

static void VenomMission_StartBattle(Actor* event) {
    ActorAllRange_SpawnStarWolf();
    for (s32 i = 0; i < 4; i++) {
        Actor* enemy = &gActors[AI360_WOLF + i];
        enemy->obj.pos.x = (i - 1.5f) * 950.0f;
        enemy->obj.pos.y = 600.0f + i * 90.0f;
        enemy->obj.pos.z = 9500.0f + (i & 1) * 800.0f;
        enemy->obj.rot.x = enemy->obj.rot.z = 0.0f;
        enemy->obj.rot.y = enemy->rot_0F4.y = 180.0f;
        enemy->rot_0F4.x = 0.0f;
        enemy->state = 2;
        enemy->timer_0BC = 30;
        enemy->health = 100;
        enemy->iwork[11] = 1;
        enemy->fwork[0] = enemy->fwork[1] = 40.0f;
        if (i > 0) {
            gActors[i].aiIndex = AI360_WOLF + i;
            gActors[i].rot_0F4.y = 0.0f;
        }
    }
    sRivalIntroLine = 0;
    sRivalNextIntroFrame = 20;
    gVenomMissionPhase = VENOM_STAR_FOX_BATTLE;
    event->state = 2;
    gPlayer[0].state = PLAYERSTATE_ACTIVE;
    gPlayer[0].csState = 0;
    gPlayer[0].baseSpeed = gArwingSpeed;
    gPlayer[0].camRoll = 0.0f;
    gPlayer[0].arwing.drawFace = false;
    gLevelStartStatusScreenTimer = 80;
    Camera_Update360(&gPlayer[0], true);
    AUDIO_PLAY_BGM(NA_BGM_STARWOLF);
}

void VenomMission_ArenaEvents(Actor* event) {
    if (event->state == 0) {
        if (gLaserStrength[0] < LASERS_TWIN) gLaserStrength[0] = LASERS_TWIN;
        gPlayer[0].arwing.laserGunsYpos = -10.0f;
        gVenomMissionPhase = VENOM_CLOUD_OPENING;
        gPlayer[0].csState = 0;
        gAllRangeFrameCount = gStarWolfMsgTimer = 0;
        gCsFrameCount = 0;
        for (s32 i = 0; i < 4; i++) gStarWolfTeamAlive[i] = 1;
        event->state = 1;
        gPlayer[0].state = PLAYERSTATE_LEVEL_INTRO;
    }
    if (gVenomMissionPhase == VENOM_CLOUD_OPENING) {
        for (s32 i = 1; i <= 3; i++) {
            gActors[i].obj.pos.y = -10000.0f;
            gActors[i].vel.x = gActors[i].vel.y = gActors[i].vel.z = 0.0f;
        }
    } else if (gVenomMissionPhase == VENOM_ARRIVAL) {
        for (s32 i = 1; i <= 3; i++) {
            Actor* ally = &gActors[i];
            if (ally->obj.status == OBJ_FREE) continue;
            VenomMission_EntryPose(i, gCsFrameCount, &ally->obj.pos, &ally->obj.rot);
            ally->iwork[TEAM_FACE] = i + 1;
            ally->vel.x = ally->vel.y = ally->vel.z = 0.0f;
        }
        if (gCsFrameCount >= VENOM_ARRIVAL_FRAMES) VenomMission_StartBattle(event);
    } else if (gVenomMissionPhase == VENOM_STAR_FOX_BATTLE) {
        bool alive = false;
        gAllRangeFrameCount++;
        for (s32 i = AI360_WOLF; i <= AI360_ANDREW; i++) {
            if (gActors[i].obj.status != OBJ_FREE) alive = true;
        }
        if (alive) VenomMission_PlayRivalIntroductions();
        if (!alive && (gPlayer[0].state == PLAYERSTATE_ACTIVE)) {
            gVenomMissionPhase = VENOM_DEPARTURE;
            gCsFrameCount = 0;
            gPlayer[0].state = PLAYERSTATE_LEVEL_COMPLETE;
            gPlayer[0].csState = 0;
            gPlayer[0].camRoll = 0.0f;
            Audio_ClearVoice();
            AUDIO_PLAY_BGM(NA_BGM_COURSE_CLEAR);
        }
    }
}

void VenomMission_Departure(Player* player) {
    player->baseSpeed = 60.0f;
    player->pos.y += 3.0f;
    player->pos.z += 60.0f;
    player->trueZpos = player->pos.z;
    player->yRot_114 = 180.0f;
    player->rot.x = player->rot.y = player->rot.z = player->bankAngle = 0.0f;
    player->cam.eye.x = player->pos.x + 400.0f;
    player->cam.eye.y = player->pos.y + 180.0f;
    player->cam.eye.z = player->pos.z - 600.0f;
    player->cam.at = player->pos;
    if (gCsFrameCount > 55) {
        gFillScreenAlphaTarget = 255;
        gFillScreenAlphaStep = 16;
    }
    if ((gCsFrameCount > 75) && (gFillScreenAlpha == 255)) {
        D_ctx_80177C9C = player->shields + 1;
        D_ctx_80177C94 = gSavedGoldRingCount[0] = gGoldRingCount[0];
        D_ctx_80177CA4 = gSavedHitCount = gHitCount;
        D_ctx_80177CAC = player->arwing.rightWingState;
        D_ctx_80177CB4 = player->arwing.leftWingState;
        D_ctx_80177CBC = gRightWingHealth[0];
        D_ctx_80177CC4 = gLeftWingHealth[0];
        for (s32 i = 1; i < TEAM_ID_MAX; i++) gSavedTeamShields[i] = gTeamShields[i];
        gVenomMissionPhase = VENOM_ESCAPE;
        gNextGameState = GSTATE_PLAY;
        gNextLevel = LEVEL_VENOM_1;
        gNextLevelPhase = VENOM_ESCAPE_LEVEL_PHASE;
        Audio_FadeOutAll(10);
    }
}

bool VenomMission_UpdateActor(Actor* actor) {
    if (VenomMission_IsArena() &&
        ((gVenomMissionPhase == VENOM_CLOUD_OPENING) || (gVenomMissionPhase == VENOM_ARRIVAL)) &&
        (actor->aiType >= AI360_FALCO) && (actor->aiType <= AI360_PEPPY)) {
        return true;
    }
    if (VenomMission_IsEscape() && (actor->obj.id == OBJ_ACTOR_CUTSCENE) &&
        (actor->index >= VENOM_WINGMAN_FIRST) && (actor->index <= VENOM_WINGMAN_LAST)) {
        s32 team = actor->index - VENOM_WINGMAN_FIRST;
        if (gTeamShields[team + 1] <= 0) {
            Object_Kill(&actor->obj, actor->sfxSource);
            return true;
        }
        actor->obj.pos.x = gPlayer[0].pos.x + (team - 1) * 500.0f;
        actor->obj.pos.y = gPlayer[0].pos.y + 90.0f + team * 45.0f;
        actor->obj.pos.z = gPlayer[0].trueZpos - 850.0f - team * 180.0f;
        actor->obj.rot.x = actor->obj.rot.y = actor->obj.rot.z = 0.0f;
        actor->vel.x = actor->vel.y = actor->vel.z = 0.0f;
        return true;
    }
    return false;
}

bool VenomMission_DrawEnemyLaser(PlayerShot* shot) {
    static const ALIGN_ASSET(2) char greenLaser[] = "__OTR__venom_starfox/ast_common/D_101AED0";
    if (!(VenomMission_IsArena() || Campaign_IsFichinaRematch()) || (shot->unk_58 == 0) ||
        (shot->sourceId < NPC_SHOT_ID + AI360_WOLF) || (shot->sourceId > NPC_SHOT_ID + AI360_ANDREW)) return false;
    RCP_SetupDL_21();
    Matrix_Scale(gGfxMatrix, 2.0f, 2.0f, 10.0f, MTXF_APPLY);
    Matrix_RotateY(gGfxMatrix, M_PI, MTXF_APPLY);
    Matrix_SetGfxMtx(&gMasterDisp);
    gSPDisplayList(gMasterDisp++, greenLaser);
    return true;
}

bool VenomMission_DrawEnemy(Actor* actor) {
    if (!(VenomMission_IsArena() || Campaign_IsFichinaRematch()) || (actor->aiType < AI360_WOLF) || (actor->aiType > AI360_ANDREW)) return false;
    gSPDisplayList(gMasterDisp++, sStarFoxArwingDL);
    Actor_DrawEngineAndContrails(actor);
    return true;
}

void VenomMission_DrawHUD(void) {
    static char* names[] = { "FOX", "FALCO", "SLIPPY", "PEPPY" };
    if (!VenomMission_IsArena() || (gVenomMissionPhase != VENOM_STAR_FOX_BATTLE) || (gLevelStartStatusScreenTimer != 0)) return;
    RCP_SetupDL(&gMasterDisp, SETUPDL_76);
    gDPSetPrimColor(gMasterDisp++, 0, 0, 120, 255, 160, 255);
    Graphics_DisplaySmallText(12, 74, 1.0f, 1.0f, "STAR FOX");
    for (s32 i = 0; i < 4; i++) {
        s32 health = gActors[AI360_WOLF + i].health;
        if ((gActors[AI360_WOLF + i].obj.status == OBJ_FREE) || (health < 0)) health = 0;
        Graphics_DisplaySmallText(12, 86 + i * 12, 0.8f, 0.8f, names[i]);
        HUD_ShieldGaugeBars_Draw(62, 88 + i * 12, 0.65f, 0.45f, (f32) health / 100.0f);
    }
}

typedef struct {
    f32 end;
    s16 incoming, left, middle, right;
} ReverseJunction;

/* Original forward endpoints, then mirrored lane centers. Straight exits are
   retained where a merge had an existing center lane. */
static const ReverseJunction sJunctions[] = {
    {145000.203125f, 0, -4200, 0, 4200},
    {122282.5f, 0, -1400, -1400, 1400},
    {117455.5f, -4200, -2800, -2800, -2800},
    {117455.5f, -1400, -2800, -2800, 0},
    {117455.5f, 1400, 2800, 2800, 2800},
    {117455.5f, 4200, 2800, 2800, 2800},
    {102333.5f, -2800, -4200, -4200, -1400},
    {102333.5f, 0, -1400, -1400, -1400},
    {102333.5f, 2800, 1400, 1400, 4200},
    {90376.5f, -4200, -2800, -2800, -2800},
    {90376.5f, -1400, -2800, -2800, 0},
    {90376.5f, 1400, 0, 0, 0},
    {90376.5f, 4200, 2800, 2800, 2800},
    {78427.5f, -2800, -1400, -1400, -1400},
    {78427.5f, 0, -1400, -1400, 1400},
    {78427.5f, 2800, 1400, 1400, 1400},
    {67878.5f, -1400, 0, 0, 0},
    {67878.5f, 1400, 0, 0, 0},
};
static s32 sJunction;


// Transform the player's extracted stage in memory. Stable ordering matters
// when multiple event actors enter the loading window on the same frame.
static s8 sCourseBranch[ARRAY_COUNT(sEscapeObjects)];
static f32 sEndpoint, sTempleExit;

static f32 CourseDistance(const ObjectInit* o) {
    return o->zPos1 + 3000.0f - o->zPos2;
}

static ObjectInit* VenomMission_BuildCourse(const ObjectInit* source);

ObjectInit* VenomMission_EscapeObjects(void) {
    if (gVenomEscapeObjectCount) return sEscapeObjects;
    return VenomMission_BuildCourse(LOAD_ASSET(D_VE1_6007E74));
}

static ObjectInit* VenomMission_BuildCourse(const ObjectInit* source) {
    sEndpoint = 0;
    gVenomEscapeObjectCount = 0;
    s32 count = 0;
    while (count < ARRAY_COUNT(sEscapeObjects) - 1 && source[count].id > OBJ_INVALID) count++;
    while (count && source[count-1].id == 128 && source[count-1].rot.y == 90) count--;
    f32 entrance = 0;
    for (s32 i = 0; i < count; i++) {
        f32 distance = CourseDistance(&source[i]);
        if (distance > sEndpoint) sEndpoint = distance;
        if (source[i].id == OBJ_SCENERY_VE1_TEMPLE_ENTRANCE) entrance = distance;
    }
    sTempleExit = sEndpoint - entrance;
    for (s32 i = 0; i < count; i++) {
        ObjectInit obj = source[i];
        if (obj.id >= 328 && obj.id <= 330) continue; // Replaced by the reverse junctions.
        s8 branch = obj.id >= 1000 ? (obj.rot.y < 180) - (obj.rot.y > 180) : 0;
        f32 distance = sEndpoint - CourseDistance(&obj);
        if (obj.id == 319) { distance = 3000; obj.rot.y = 0; }
        obj.xPos = -obj.xPos;
        obj.rot.y = (obj.rot.y + 540) % 360;
        obj.zPos1 = distance > 8000 ? distance - 8000 : 0;
        obj.zPos2 = (s16)(obj.zPos1 + 3000 - distance);
        s32 j = gVenomEscapeObjectCount++;
        while (j && sEscapeObjects[j-1].zPos1 > obj.zPos1) {
            sEscapeObjects[j] = sEscapeObjects[j-1];
            sCourseBranch[j] = sCourseBranch[j-1];
            j--;
        }
        sEscapeObjects[j] = obj;
        sCourseBranch[j] = branch;
    }
    sEscapeObjects[gVenomEscapeObjectCount].id = OBJ_INVALID;
    gVenomEscapeLength = sEndpoint + 6000;
    return sEscapeObjects;
}

void VenomMission_InitEscape(Player* player) {
    gVenomMissionPhase = VENOM_ESCAPE;
    VenomMission_EscapeObjects();
    sJunction = 0;
    player->state = PLAYERSTATE_ACTIVE;
    player->pos.x = player->xPath = player->xPathTarget = player->yRot_114 = 0;
    player->pos.y = 350;
    player->pos.z = player->trueZpos = player->zPath = gPathProgress = 0;
    player->rot.x = player->rot.y = player->rot.z = 0;
    player->baseSpeed = gArwingSpeed;
    player->mercyTimer = 90;
    gLoadLevelObjects = true;
    gDrawGround = gDrawBackdrop = false;
    gGroundClipMode = 1;
    gFillScreenAlphaTarget = 0;
    gFillScreenAlphaStep = 16;
    gSavedPathProgress = 0;
    gSavedObjectLoadIndex = gObjectLoadIndex = 0;
    gLevelStartStatusScreenTimer = 0;
    Camera_UpdateArwingOnRails(player);
}

void VenomMission_LoadObjects(void) {
    gLevelObjects = sEscapeObjects;
    while (gObjectLoadIndex < gVenomEscapeObjectCount) {
        s32 index = gObjectLoadIndex;
        ObjectInit* obj = &sEscapeObjects[index];
        if (obj->zPos1 > gPathProgress + 200) break;
        gObjectLoadIndex++;
        /* Branch metadata is separate from the rotated actor orientation. */
        s32 branch = sCourseBranch[index];
        if ((branch > 0 && obj->xPos <= gPlayer[0].xPath) ||
            (branch < 0 && obj->xPos >= gPlayer[0].xPath)) continue;
        f32 side = gPlayer[0].pathChangeTimer ? 10000 : 3500;
        Object_Load(obj, side, -side, 3500, -3500);
    }
}

void VenomMission_UpdateEscape(void) {
    if (!VenomMission_IsEscape() || gPlayer[0].state != PLAYERSTATE_ACTIVE) return;
    Player* p = &gPlayer[0];
    bool outside = gPathProgress >= sTempleExit;
    gDrawGround = gDrawBackdrop = outside;
    gGroundClipMode = outside ? 0 : 1;
    while (sJunction < ARRAY_COUNT(sJunctions) &&
           gPathProgress >= sEndpoint - sJunctions[sJunction].end) {
        f32 endpoint = sJunctions[sJunction].end;
        s32 selected = -1;
        for (; sJunction < ARRAY_COUNT(sJunctions) && sJunctions[sJunction].end == endpoint; sJunction++) {
            if (fabsf(p->xPathTarget - sJunctions[sJunction].incoming) < 100) selected = sJunction;
        }
        if (selected >= 0) {
            const ReverseJunction* j = &sJunctions[selected];
            f32 offset = p->pos.x - p->xPath;
            f32 target = offset < -100 ? j->left : offset > 100 ? j->right : j->middle;
            f32 delta = target - p->xPath;
            p->xPathTarget = target;
            p->pathStep = 0;
            p->pathChangeTimer = fabsf(delta) * .05f;
            p->pathChangeYaw = delta > 0 ? -30 : delta < 0 ? 30 : 0;
        }
    }
    if (gPathProgress >= gVenomEscapeLength && !gBossActive) {
        gVenomMissionPhase = VENOM_CLEAR;
        Venom1_80198414();
    }
}
