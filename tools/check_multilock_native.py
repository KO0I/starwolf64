#!/usr/bin/env python3
"""Exercise production lock search, firing, upgrade and drop behavior with native game types."""
import json
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
HARNESS = r'''
#define INIT_EVENT_IDS
#include "src/engine/fox_play.c"
#include "src/engine/fox_beam.c"
#include "src/engine/fox_multilock.c"
#define Object_SetInfo Unused_Object_SetInfo
#include "src/engine/fox_enmy.c"
#undef Object_SetInfo
#include <stdio.h>

OSContPad gControllerHold[4], gControllerPress[4];
s32 gPlayerInactive[4];
f32 D_display_801615A8[4], D_display_801615B8[4];
static Player players[4];
static Scenery360 spawnPoints[5];
static OSContPad hold, press;
static float randomValue;
static int rapidFire, lToCharge, sixDof;
static bool stationSixDof = true;
int CrewRoster_PlayerSlot(int playerNum) { return playerNum; }
bool CrewRoster_IsVitzyShip(int slot) { return false; }
void Object_SetInfo(ObjectInfo* info, u32 objId) {}
void Effect_Effect393_Spawn(f32 x, f32 y, f32 z, f32 scale) {}
int Net_IsCampaign(void) { return false; }
bool BolseInterior_Active(void) { return false; }
void BolseInterior_ItemPosition(int index, Vec3f* position) {}
LevelId CampaignArena_Level(VsStage stage) { return LEVEL_VERSUS; }
bool Bolse_StationIsActive(void) { return gCurrentLevel == LEVEL_BOLSE; }
bool Bolse_StationUses6DOF(void) { return stationSixDof; }
f32 gDefaultMod = 1.0f, gDefaultSfxSource[3];
s8 gDefaultReverb;
static f32 lastLockPitch;
static f32* firstLockPitch;
void Audio_PlaySfx(u32 id, f32* source, u8 token, f32* frequency, f32* volume, s8* reverb) {
    if (id == NA_SE_LOCK_ON) {
        lastLockPitch = *frequency;
        if (firstLockPitch == NULL) firstLockPitch = frequency;
    }
}
int32_t CVarGetInteger(const char* name, int32_t fallback) {
    if (!strcmp(name, "gRapidFire")) return rapidFire;
    if (!strcmp(name, "gLtoCharge")) return lToCharge;
    if (!strcmp(name, "gSixDofFlight")) return sixDof;
    return fallback;
}
f32 Rand_ZeroOne(void) { return randomValue; }
void Audio_KillSfxBySource(f32* source) {}
void Audio_InitBombSfx(u8 player, u8 type) {}
void Audio_PlayBombFlightSfx(u8 player, f32* source) {}
void EventSystem_CallEvent(EventID id, void* event) {}
void FrameInterpolation_RecordMatrixRotate1Coord(Matrix* matrix, u32 coord, f32 angle, u8 mode) {}
void FrameInterpolation_RecordMatrixTranslate(Matrix* matrix, f32 x, f32 y, f32 z, u8 mode) {}
void FrameInterpolation_RecordMatrixMultVec3f(Matrix* matrix, Vec3f src, Vec3f dst) {}
void FrameInterpolation_RecordMatrixMultVec3fNoTranslate(Matrix* matrix, Vec3f src, Vec3f dst) {}
float __sinf(float angle) { return sinf(angle); }
float __cosf(float angle) { return cosf(angle); }
f32 Math_ModF(f32 value, f32 divisor) { return fmodf(value, divisor); }

#define CHECK(test) do { if (!(test)) { fprintf(stderr, "FAIL line %d: %s\n", __LINE__, #test); return 1; } } while (0)

static void fresh(void) {
    memset(gActors, 0, sizeof(gActors));
    memset(gPlayerShots, 0, sizeof(gPlayerShots));
    memset(players, 0, sizeof(players));
    memset(gPlayerInactive, 0, sizeof(gPlayerInactive));
    memset(gItems, 0, sizeof(gItems));
    memset(gVsLockOnTimers, 0, sizeof(gVsLockOnTimers));
    gScenery360 = spawnPoints;
    memset(&hold, 0, sizeof(hold));
    memset(&press, 0, sizeof(press));
    gPlayer = players;
    gInputHold = &hold;
    gInputPress = &press;
    gCurrentLevel = LEVEL_CORNERIA;
    gLevelMode = LEVELMODE_ON_RAILS;
    gVersusMode = false;
    gCamCount = 1;
    gMainController = 0;
    gPlayer[0].form = FORM_ARWING;
    gPlayer[0].state = PLAYERSTATE_ACTIVE;
    gPlayer[0].pos.y = 350.0f;
    gBombCount[0] = 5;
    rapidFire = lToCharge = sixDof = 0;
    stationSixDof = true;
    gCalcMatrix = &sCalcMatrixStack[0];
    Multilock_Reset();
}

static void enemy(s32 index) {
    Actor* actor = &gActors[index];
    memset(actor, 0, sizeof(*actor));
    Multilock_ActorInitialized(actor);
    actor->obj.status = OBJ_ACTIVE;
    actor->obj.id = OBJ_ACTOR_ALLRANGE;
    actor->info.targetOffset = 20.0f;
    actor->obj.pos.x = index * 1000.0f;
    actor->obj.pos.y = 350.0f;
    actor->obj.pos.z = -2000.0f;
}

static bool acquire(s32 index) {
    PlayerShot search = {0};
    search.sourceId = 0;
    search.obj.pos = gActors[index].obj.pos;
    return PlayerShot_FindLockTarget(&search);
}

static bool trace_lock(bool enabled, LevelMode mode, f32 distance, f32 lateral, f32* speed, s32* lifetime) {
    fresh();
    sixDof = enabled;
    gLevelMode = mode;
    enemy(1);
    gActors[1].obj.pos = (Vec3f){lateral,325,-distance};
    hold.button = A_BUTTON;
    gChargeTimers[0] = 21;
    gGameFrameCount = 4;
    Player_UpdateLockOn(&gPlayer[0]);
    PlayerShot* search = &gPlayerShots[0];
    *speed = VEC3F_MAG(&search->vel);
    *lifetime = search->timer;
    if (search->obj.id != PLAYERSHOT_LOCK_SEARCH) return false;
    for (s32 tick = 0; tick < *lifetime; tick++) {
        search->obj.pos.x += search->vel.x;
        search->obj.pos.y += search->vel.y;
        search->obj.pos.z += search->vel.z;
        if (PlayerShot_FindLockTarget(search)) return true;
    }
    return false;
}

static bool trace_direction(Vec3f angles) {
    fresh(); sixDof=1; gLevelMode=LEVELMODE_ALL_RANGE;
    gPlayer[0].rot.x=angles.x;
    gPlayer[0].yRot_114=angles.y;
    gPlayer[0].bankAngle=angles.z;
    enemy(1);
    Player_SetupArwingShot(&gPlayer[0],&gPlayerShots[0],0,0,PLAYERSHOT_LOCK_SEARCH,400);
    PlayerShot* search=&gPlayerShots[0];
    f32 distance=22000/VEC3F_MAG(&search->vel);
    gActors[1].obj.pos=(Vec3f){search->obj.pos.x+search->vel.x*distance,
        search->obj.pos.y+search->vel.y*distance-20,search->obj.pos.z+search->vel.z*distance};
    s32 lifetime=search->timer;
    for (s32 tick=0;tick<lifetime;tick++) {
        search->obj.pos.x+=search->vel.x;
        search->obj.pos.y+=search->vel.y;
        search->obj.pos.z+=search->vel.z;
        if(PlayerShot_FindLockTarget(search)) return true;
    }
    return false;
}

static bool tracks_actor(s32 slot, s32 target) {
    Vec3f pos;
    Actor* actor = &gActors[target];
    return Multilock_GetShotTarget(&gPlayerShots[slot], &pos) &&
           pos.x == actor->obj.pos.x && pos.y == actor->obj.pos.y + actor->info.targetOffset &&
           pos.z == actor->obj.pos.z;
}

int main(void) {
    Vec3f targetPos;
    s32 targets[3];
    fresh();
    enemy(1); enemy(2); enemy(3); enemy(4);
    CHECK(Multilock_GetCapacity(0) == 1 && Multilock_GetCapacity(1) == 0 && Player_CanLockOn(0));
    CHECK(acquire(1) && !Player_CanLockOn(0));
    CHECK(gActors[2].lockOnTimers[0] == 0);
    Multilock_Upgrade(0);
    CHECK(Multilock_GetCapacity(0) == 2 && Multilock_GetTargets(0, targets) == 1 && targets[0] == 1);
    CHECK(Player_CanLockOn(0));
    CHECK(!acquire(1) && acquire(2) && !Player_CanLockOn(0));
    CHECK(!acquire(3) && Multilock_GetTargets(0, NULL) == 2);
    Multilock_Upgrade(0); Multilock_Upgrade(0);
    CHECK(Multilock_GetCapacity(0) == 3);
    gActors[1].obj.status = OBJ_FREE;
    CHECK(Multilock_GetTargets(0, targets) == 1 && targets[0] == 2);
    CHECK(acquire(3) && acquire(4));
    CHECK(Multilock_GetTargets(0, targets) == 3 && targets[0] == 2 && targets[1] == 3 && targets[2] == 4);
    CHECK(Multilock_FireVolley(&gPlayer[0]));
    CHECK(Multilock_GetTargets(0, NULL) == 0 && gMultilockCapacity == 3);
    for (int i = 0; i < 3; i++) {
        CHECK(gPlayerShots[i].obj.status == SHOT_ACTIVE && gPlayerShots[i].obj.id == PLAYERSHOT_LOCK_ON);
        CHECK(tracks_actor(i, i + 2));
    }
    enemy(2);
    CHECK(!Multilock_GetShotTarget(&gPlayerShots[0], &targetPos));
    CHECK(tracks_actor(1, 3));
    gActors[4].obj.status = OBJ_FREE;
    CHECK(!Multilock_GetShotTarget(&gPlayerShots[2], &targetPos));
    puts("PASS: stock single lock, stacking cap, distinct targets, ordered refund, independent volley, recycled enemy identity");

    fresh();
    Multilock_Upgrade(0); Multilock_Upgrade(0);
    enemy(5); enemy(1); enemy(3);
    CHECK(acquire(5) && acquire(1) && acquire(3));
    CHECK(Multilock_FireBomb(&gPlayer[0]));
    CHECK(gBombCount[0] == 4 && tracks_actor(15, 3));
    CHECK(Multilock_GetTargets(0, NULL) == 0 && !Multilock_FireBomb(&gPlayer[0]));
    CHECK(gPlayerShots[0].obj.status == SHOT_FREE);
    CHECK(acquire(1));
    CHECK(!Multilock_FireBomb(&gPlayer[0]) && Multilock_GetTargets(0, NULL) == 1 && gBombCount[0] == 4);
    puts("PASS: one bomb to last acquired target, lock consumption, no repeated targeted bomb, busy bomb retains locks");

    fresh();
    Multilock_Upgrade(0); Multilock_Upgrade(0);
    enemy(1); enemy(2); enemy(3);
    CHECK(acquire(1) && acquire(2) && acquire(3));
    for (int i = 0; i < 15; i++) {
        gPlayerShots[i].obj.status = SHOT_ACTIVE;
        gPlayerShots[i].obj.id = PLAYERSHOT_SINGLE_LASER;
    }
    gPlayerShots[14].obj.status = SHOT_FREE;
    CHECK(!Multilock_FireVolley(&gPlayer[0]) && Multilock_GetTargets(0, NULL) == 3);
    CHECK(gPlayerShots[14].obj.status == SHOT_FREE);
    gPlayerShots[0].obj.status = gPlayerShots[1].obj.status = SHOT_FREE;
    CHECK(Multilock_FireVolley(&gPlayer[0]) && Multilock_GetTargets(0, NULL) == 0);
    puts("PASS: full-volley reservation retains all marks under projectile pressure");

    fresh();
    Multilock_Upgrade(0);
    enemy(1); enemy(2);
    CHECK(acquire(1));
    hold.button = A_BUTTON;
    press.button = 0;
    gGameFrameCount = 4;
    gChargeTimers[0] = 0;
    CHECK(Player_UpdateLockOn(&gPlayer[0]));
    CHECK(gPlayerShots[0].obj.id == PLAYERSHOT_LOCK_SEARCH);
    CHECK(gChargeTimers[0] == 1);
    CHECK(acquire(2));
    press.button = A_BUTTON;
    CHECK(Player_UpdateLockOn(&gPlayer[0]));
    CHECK(Multilock_GetTargets(0, NULL) == 0);
    CHECK(gPlayerShots[0].isMultilockShot && gPlayerShots[1].isMultilockShot);
    CHECK(gPlayerShots[0].multilockTargetIndex == 1 && gPlayerShots[1].multilockTargetIndex == 2);
    puts("PASS: continue sweeping without recharge and fire through the stock input path");

    fresh();
    Item item = {0};
    randomValue = 0.19999f;
    item.obj.id = OBJ_ITEM_SILVER_RING;
    Multilock_ConvertDrop(&item);
    CHECK(item.isMultilock && item.obj.id == OBJ_ITEM_BOMB);
    item = (Item){0}; item.obj.id = OBJ_ITEM_SILVER_RING; randomValue = 0.2f;
    Multilock_ConvertDrop(&item);
    CHECK(!item.isMultilock && item.obj.id == OBJ_ITEM_SILVER_RING);
    item = (Item){0}; item.obj.id = OBJ_ITEM_LASERS; gLaserStrength[0] = LASERS_TWIN;
    Multilock_ConvertDrop(&item); CHECK(!item.isMultilock);
    gLaserStrength[0] = LASERS_HYPER;
    Multilock_ConvertDrop(&item); CHECK(item.isMultilock);
    Multilock_Upgrade(0); Multilock_Upgrade(0);
    item = (Item){0}; item.obj.id = OBJ_ITEM_LASERS;
    Multilock_ConvertDrop(&item); CHECK(!item.isMultilock && item.obj.id == OBJ_ITEM_LASERS);
    Multilock_ClearLocks(); CHECK(gMultilockCapacity == 3);
    Multilock_Reset(); CHECK(gMultilockCapacity == 1);
    for (int form = FORM_ARWING; form <= FORM_LANDMASTER; form++) {
        gPlayer[0].form = form; gLevelMode = LEVELMODE_ALL_RANGE;
        CHECK(Multilock_CanUpgrade(0) && Multilock_GetCapacity(0) == 1);
    }
    gVersusMode = false; gCurrentLevel = LEVEL_AQUAS; CHECK(!Multilock_CanUpgrade(0) && Multilock_GetCapacity(0) == 0);
    gCurrentLevel = LEVEL_CORNERIA; gLevelMode = LEVELMODE_TURRET;
    CHECK(!Multilock_CanUpgrade(0) && Multilock_GetCapacity(0) == 0);
    puts("PASS: 20 percent boundary, hyper-laser conversion, cap preserves drops, stage clear preserves upgrades, reset and scope");
    fresh();
    enemy(1);
    CHECK(acquire(1));
    Player_SetupArwingShot(&gPlayer[0], &gPlayerShots[14], 0, 0, PLAYERSHOT_LOCK_ON, 70);
    Multilock_Upgrade(0);
    CHECK(gPlayerShots[14].isMultilockShot);
    CHECK(tracks_actor(14, 1));
    CHECK(Multilock_GetTargets(0, NULL) == 0 && gActors[1].lockOnTimers[0] == 0);
    fresh();
    enemy(1);
    CHECK(acquire(1));
    Multilock_Upgrade(0);
    CHECK(gChargeTimers[0] == 21);
    gActors[1].obj.status = OBJ_FREE;
    hold.button = A_BUTTON;
    press.button = 0;
    gGameFrameCount = 4;
    CHECK(Player_UpdateLockOn(&gPlayer[0]));
    CHECK(gPlayerShots[0].obj.id == PLAYERSHOT_LOCK_SEARCH);
    CHECK(gChargeTimers[0] == 21);
    fresh();
    Multilock_Upgrade(0);
    gChargeTimers[0] = 15;
    press.button = hold.button = A_BUTTON;
    gGameFrameCount = 1;
    CHECK(Player_UpdateLockOn(&gPlayer[0]));
    CHECK(gPlayerShots[14].isMultilockShot && gPlayerShots[14].unk_60 != 0);
    puts("PASS: pickup during flight preserves the old shot target and free charge shots never steal later locks");
    fresh();
    gPlayer[0].form = FORM_LANDMASTER;
    gLevelMode = LEVELMODE_ALL_RANGE;
    Multilock_Upgrade(0); Multilock_Upgrade(0);
    enemy(3); enemy(1); enemy(2);
    CHECK(acquire(3) && acquire(1) && acquire(2));
    CHECK(Multilock_FireVolley(&gPlayer[0]));
    CHECK(gPlayerShots[0].multilockTargetIndex == 3);
    CHECK(gPlayerShots[1].multilockTargetIndex == 1);
    CHECK(gPlayerShots[2].multilockTargetIndex == 2);
    CHECK(gPlayerShots[0].isMultilockShot && gPlayerShots[1].isMultilockShot && gPlayerShots[2].isMultilockShot);
    fresh();
    rapidFire = lToCharge = 1;
    Multilock_Upgrade(0);
    enemy(1); enemy(2);
    CHECK(acquire(1) && acquire(2));
    press.button = hold.button = L_TRIG;
    CHECK(Player_UpdateLockOn(&gPlayer[0]) && Multilock_GetTargets(0, NULL) == 0);
    CHECK(gPlayerShots[0].multilockTargetIndex == 1 && gPlayerShots[1].multilockTargetIndex == 2);
    puts("PASS: Landmaster all-range volley and the existing L-to-charge firing control");
    fresh();
    Multilock_Upgrade(0); Multilock_Upgrade(0);
    enemy(1); enemy(2); enemy(3);
    firstLockPitch = NULL;
    CHECK(acquire(1) && fabsf(lastLockPitch - 1.0f) < 0.00001f);
    CHECK(acquire(2) && fabsf(12.0f * log2f(lastLockPitch) - 3.0f) < 0.00001f);
    CHECK(acquire(3) && fabsf(12.0f * log2f(lastLockPitch) - 7.0f) < 0.00001f);
    CHECK(*firstLockPitch == 1.0f);
    puts("PASS: lock tones at base, +3 and +7 semitones with stable independent pitch values");
    f32 searchSpeed;
    s32 searchLifetime;
    CHECK(trace_lock(false,LEVELMODE_ALL_RANGE,14000,0,&searchSpeed,&searchLifetime));
    CHECK(fabsf(searchSpeed-400)<.01f && searchLifetime==38);
    CHECK(!trace_lock(false,LEVELMODE_ALL_RANGE,22000,0,&searchSpeed,&searchLifetime));
    CHECK(trace_lock(true,LEVELMODE_ALL_RANGE,22000,0,&searchSpeed,&searchLifetime));
    CHECK(fabsf(searchSpeed-800)<.01f && searchLifetime==30);
    CHECK(!trace_lock(true,LEVELMODE_ALL_RANGE,26000,0,&searchSpeed,&searchLifetime));
    CHECK(trace_lock(true,LEVELMODE_ALL_RANGE,22000,350,&searchSpeed,&searchLifetime));
    CHECK(!trace_lock(true,LEVELMODE_ALL_RANGE,22000,401,&searchSpeed,&searchLifetime));
    CHECK(!trace_lock(false,LEVELMODE_ALL_RANGE,8000,350,&searchSpeed,&searchLifetime));
    CHECK(trace_lock(true,LEVELMODE_ON_RAILS,12000,550,&searchSpeed,&searchLifetime));
    CHECK(!trace_lock(false,LEVELMODE_ON_RAILS,12000,550,&searchSpeed,&searchLifetime));
    puts("PASS: 6DOF 24,000-unit search, doubled capture width, stock reach and width unchanged when disabled");
    const Vec3f directions[]={{0,90,0},{0,180,0},{0,270,0},{90,0,0},{-90,0,0},{35,75,130},{-65,-120,-170}};
    for(s32 i=0;i<ARRAY_COUNT(directions);i++) CHECK(trace_direction(directions[i]));
    puts("PASS: long-distance locks at side, rear, vertical and rolled 6DOF headings");


    fresh(); sixDof=1; gLevelMode=LEVELMODE_ALL_RANGE;
    enemy(1);
    gActors[1].obj.pos=(Vec3f){0,565.6854f-20,0};
    PlayerShot diagonal={0};
    diagonal.obj.pos=(Vec3f){565.6854f,565.6854f,0};
    diagonal.vel=(Vec3f){565.6854f,565.6854f,0};
    CHECK(PlayerShot_FindLockTarget(&diagonal));
    gActors[1].lockOnTimers[0]=0;
    sixDof=0;
    CHECK(!PlayerShot_FindLockTarget(&diagonal));
    sixDof=1;
    gActors[1].obj.pos.x=1000;
    CHECK(!PlayerShot_FindLockTarget(&diagonal));
    gActors[1].info.targetOffset=0;
    diagonal.obj.pos=gActors[1].obj.pos; diagonal.vel=(Vec3f){0,0,0};
    CHECK(!PlayerShot_FindLockTarget(&diagonal));
    puts("PASS: tilted search sweeps between samples, rejects near misses and preserves non-lockable allies");

    fresh(); gCurrentLevel=LEVEL_BOLSE; gLevelMode=LEVELMODE_ALL_RANGE;
    CHECK(Player_Uses6DOF(&gPlayer[0]));
    Player_SetupArwingShot(&gPlayer[0],&gPlayerShots[0],0,0,PLAYERSHOT_LOCK_SEARCH,400);
    CHECK(fabsf(VEC3F_MAG(&gPlayerShots[0].vel)-800)<.01f && gPlayerShots[0].timer==30);
    stationSixDof=false;
    Player_SetupArwingShot(&gPlayer[0],&gPlayerShots[0],0,0,PLAYERSHOT_LOCK_SEARCH,400);
    CHECK(fabsf(VEC3F_MAG(&gPlayerShots[0].vel)-400)<.01f && gPlayerShots[0].timer==38);
    fresh(); sixDof=1; gLevelMode=LEVELMODE_ALL_RANGE;
    Multilock_Upgrade(0); enemy(1); enemy(2);
    CHECK(acquire(1) && acquire(2) && Multilock_FireVolley(&gPlayer[0]));
    CHECK(fabsf(VEC3F_MAG(&gPlayerShots[0].vel)-70)<.01f);
    CHECK(fabsf(VEC3F_MAG(&gPlayerShots[1].vel)-70)<.01f);
    CHECK(acquire(1) && Multilock_FireBomb(&gPlayer[0]));
    CHECK(fabsf(VEC3F_MAG(&gPlayerShots[15].vel)-60)<.01f);
    puts("PASS: Bolse mode toggle scopes the assist, multi-target volley and homing bomb speeds preserved");
    fresh();
    gVersusMode = true;
    gCurrentLevel = LEVEL_VERSUS;
    gLevelMode = LEVELMODE_ALL_RANGE;
    gCamCount = 4;
    for (s32 i = 0; i < gCamCount; i++) {
        gPlayer[i].num = i;
        gPlayer[i].form = FORM_ARWING;
        gPlayer[i].state = PLAYERSTATE_ACTIVE;
        gPlayer[i].pos.x = 1000.0f * i;
        gPlayer[i].pos.y = 350.0f;
        gPlayer[i].trueZpos = -2000.0f;
    }
    gBombCount[2] = 0;
    randomValue = 0.85f;
    gPlayer[1].state = PLAYERSTATE_VS_STANDBY;
    gPlayer[3].state = PLAYERSTATE_VS_STANDBY;
    gVsItemSpawnTimer = 449;
    Play_UpdateVsItems();
    CHECK(gItems[2].obj.status == OBJ_FREE && !Multilock_CanUpgrade(2));
    gPlayer[1].state = PLAYERSTATE_ACTIVE;
    gVsItemSpawnTimer = 448;
    Play_UpdateVsItems();
    CHECK(gItems[2].obj.status == OBJ_FREE);
    Play_UpdateVsItems();
    CHECK(gItems[2].obj.status == OBJ_INIT && gItems[2].isMultilock);
    gItems[2].obj.status = OBJ_ACTIVE;
    gItems[2].index = 2;
    gItems[2].collected = true;
    gItems[2].playerNum = 2;
    ItemPickup_Update(&gItems[2]);
    CHECK(Multilock_GetCapacity(2) == 2 && Multilock_GetCapacity(0) == 1 && gBombCount[2] == 0);
    Multilock_Upgrade(2);
    CHECK(Multilock_GetCapacity(2) == 2 && !Multilock_CanUpgrade(2));

    randomValue = 0.25f;
    gBombCount[0] = gBombCount[1] = gBombCount[3] = 0;
    gVsItemSpawnTimer = 399;
    Play_UpdateVsItems();
    CHECK(gItems[1].obj.status == OBJ_INIT && !gItems[1].isMultilock);

    PlayerShot search = {0};
    search.sourceId = 2;
    gPlayerShots[5].obj.status = SHOT_ACTIVE;
    gPlayerShots[5].obj.id = PLAYERSHOT_LOCK_SEARCH;
    gPlayerShots[5].sourceId = 3;
    search.obj.pos = (Vec3f){gPlayer[0].pos.x, 350.0f, -2000.0f};
    CHECK(PlayerShot_FindLockTarget(&search));
    search.obj.pos.x = gPlayer[1].pos.x;
    CHECK(PlayerShot_FindLockTarget(&search));
    CHECK(Multilock_GetTargets(2, NULL) == 2 && !Player_CanLockOn(2));
    CHECK(gPlayerShots[5].obj.status == SHOT_ACTIVE);
    gVsLockOnTimers[1][3] = 20;
    press.button = A_BUTTON;
    CHECK(Player_UpdateLockOn(&gPlayer[2]));
    CHECK(Multilock_GetTargets(2, NULL) == 0 && gVsLockOnTimers[1][3] == 20);
    CHECK(Multilock_GetShotTarget(&gPlayerShots[0], &targetPos) && targetPos.x == gPlayer[0].pos.x);
    CHECK(Multilock_GetShotTarget(&gPlayerShots[1], &targetPos) && targetPos.x == gPlayer[1].pos.x);
    for (s32 volley = 2; volley <= 3; volley++) {
        search.obj.pos.x = gPlayer[0].pos.x;
        CHECK(PlayerShot_FindLockTarget(&search));
        search.obj.pos.x = gPlayer[1].pos.x;
        CHECK(PlayerShot_FindLockTarget(&search));
        CHECK(Player_UpdateLockOn(&gPlayer[2]));
        CHECK(Multilock_GetCapacity(2) == (volley == 3 ? 1 : 2));
        CHECK(gVsLockOnTimers[1][3] == 20);
    }
    CHECK(Multilock_CanUpgrade(2) && !Multilock_IsEnabled(2));
    gPlayer[1].state = PLAYERSTATE_DOWN;
    CHECK(!Multilock_GetShotTarget(&gPlayerShots[1], &targetPos));

    Multilock_Reset();
    gPlayer[1].state = PLAYERSTATE_ACTIVE;
    gPlayer[3].state = PLAYERSTATE_ACTIVE;
    Multilock_Upgrade(3);
    Multilock_Upgrade(3);
    Multilock_Upgrade(3);
    Multilock_ResetVersusPlayer(2);
    CHECK(Multilock_GetCapacity(2) == 1 && Multilock_GetCapacity(3) == 3 && !Multilock_CanUpgrade(3));
    gPlayer[0].state = PLAYERSTATE_U_TURN;
    CHECK(Multilock_GetCapacity(3) == 3);
    gPlayer[0].state = PLAYERSTATE_DOWN;
    CHECK(Multilock_GetCapacity(3) == 2);
    gPlayerInactive[1] = true;
    CHECK(Multilock_GetCapacity(3) == 1 && !Multilock_IsEnabled(3) && !Multilock_CanUpgrade(3));
    gPlayer[0].state = PLAYERSTATE_ACTIVE;
    CHECK(Multilock_GetCapacity(3) == 2);
    gPlayerInactive[1] = false;
    CHECK(Multilock_GetCapacity(3) == 3);
    Multilock_Reset();
    CHECK(Multilock_GetCapacity(3) == 1);
    puts("PASS: versus pickup and lock limits scale with active players, and volleys burn one marker");
    return 0;
}
'''

def main():
    entries = json.loads(subprocess.check_output(['ninja', '-C', str(ROOT/'build-cmake'), '-t', 'compdb'], text=True))
    entry = next(item for item in entries if item['file'].endswith('/src/engine/fox_play.c'))
    original = iter(shlex.split(entry['command']))
    flags = []
    for argument in original:
        if argument in ('-o', '-MF', '-MT', '-MQ'):
            next(original)
        elif argument not in ('-c', '-MD', '-MMD', '-MP', entry['file']):
            flags.append(argument)
    output = ROOT/'build/multilock'
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output) as temp:
        directory = Path(temp)
        harness = directory/'multilock.c'
        harness.write_text(HARNESS)
        executable = directory/'multilock'
        command = [*flags, '-O0', '-ffunction-sections', '-fdata-sections', str(harness),
                   str(ROOT/'src/engine/fox_context.c'), str(ROOT/'src/engine/fox_std_lib.c'), str(ROOT/'src/sys/sys_matrix.c'),
                   '-Wl,--gc-sections', '-lm', '-o', str(executable)]
        log = output/'native-check.log'
        with log.open('w') as stream:
            result = subprocess.run(command, cwd=ROOT, env=dict(os.environ, TMPDIR=str(directory)),
                                    stdout=stream, stderr=subprocess.STDOUT)
        if result.returncode:
            lines = log.read_text().splitlines()
            print('\n'.join(line for line in lines if any(word in line for word in ('error:', 'undefined reference', 'note: previous')))[-8000:])
            raise RuntimeError('Native check build failed; see ' + str(log))
        subprocess.run([str(executable)], check=True)

if __name__ == '__main__':
    main()
