#include "global.h"

typedef struct MultilockTarget {
    s32 actorIndex;
    u32 generation;
} MultilockTarget;

s32 gMultilockCapacity = 1;
static s32 sVersusCapacity[4] = { 1, 1, 1, 1 };
static u8 sVersusUpgradeUses[4];
static MultilockTarget sTargets[MULTILOCK_MAX_TARGETS];
static s32 sTargetCount;
static u32 sActorGeneration;
static f32 sLockPitches[MULTILOCK_MAX_TARGETS] = { 1.0f, 1.189207115f, 1.498307077f };

static bool Multilock_Supported(void) {
    return !gVersusMode && (gCurrentLevel != LEVEL_AQUAS) && (gCurrentLevel != LEVEL_TRAINING) &&
           (gLevelMode != LEVELMODE_TURRET) &&
           ((gPlayer[0].form == FORM_ARWING) || (gPlayer[0].form == FORM_LANDMASTER));
}

s32 Multilock_GetVersusUpgradeLimit(void) {
    s32 activePlayers = 0;
    s32 i;

    for (i = 0; i < gCamCount; i++) {
        if (!gPlayerInactive[i] &&
            ((gPlayer[i].state == PLAYERSTATE_ACTIVE) || (gPlayer[i].state == PLAYERSTATE_U_TURN))) {
            activePlayers++;
        }
    }
    return (activePlayers > 2) ? activePlayers - 2 : 0;
}

s32 Multilock_GetCapacity(s32 playerNum) {
    if (gVersusMode) {
        if (((u32) playerNum >= ARRAY_COUNT(sVersusCapacity)) || gPlayerInactive[playerNum]) {
            return 0;
        }
        PlayerForm form = gPlayer[playerNum].form;

        if ((form == FORM_LANDMASTER) || ((form == FORM_ARWING) && !Player_IsVitzy(playerNum))) {
            s32 limit = 1 + Multilock_GetVersusUpgradeLimit();

            return (sVersusCapacity[playerNum] < limit) ? sVersusCapacity[playerNum] : limit;
        }
        return 0;
    }
    return ((playerNum == 0) && Multilock_Supported()) ? gMultilockCapacity : 0;
}

bool Multilock_IsEnabled(s32 playerNum) {
    return Multilock_GetCapacity(playerNum) > 1;
}

bool Multilock_CanUpgrade(s32 playerNum) {
    s32 capacity = Multilock_GetCapacity(playerNum);
    s32 limit = gVersusMode ? 1 + Multilock_GetVersusUpgradeLimit() : MULTILOCK_MAX_TARGETS;

    return (capacity > 0) && (capacity < limit);
}

void Multilock_ActorInitialized(Actor* actor) {
    if (++sActorGeneration == 0) {
        sActorGeneration++;
    }
    actor->lockOnGeneration = sActorGeneration;
}

static bool Multilock_IsVersusTarget(s32 playerNum) {
    Player* player = &gPlayer[playerNum];

    return !gPlayerInactive[playerNum] && (player->state == PLAYERSTATE_ACTIVE) && !player->somersault &&
           (player->form != FORM_ON_FOOT);
}

s32 Multilock_GetTargets(s32 playerNum, s32* targetIndices) {
    s32 i;
    s32 count = 0;

    if (gVersusMode) {
        s32 capacity = Multilock_GetCapacity(playerNum);

        for (i = 0; i < ARRAY_COUNT(gActors) && count < capacity; i++) {
            Actor* actor = &gActors[i];

            if ((actor->lockOnTimers[playerNum] != 0) && (actor->obj.status == OBJ_ACTIVE) &&
                (actor->info.targetOffset != 0.0f)) {
                if (targetIndices != NULL) {
                    targetIndices[count] = i;
                }
                count++;
            }
        }
        for (i = 0; i < gCamCount && count < capacity; i++) {
            if ((i != playerNum) && (gVsLockOnTimers[i][playerNum] != 0) && Multilock_IsVersusTarget(i)) {
                if (targetIndices != NULL) {
                    targetIndices[count] = ARRAY_COUNT(gActors) + i;
                }
                count++;
            }
        }
        return count;
    }

    for (i = 0; i < sTargetCount; i++) {
        MultilockTarget target = sTargets[i];
        Actor* actor = &gActors[target.actorIndex];

        if ((actor->obj.status == OBJ_ACTIVE) && (actor->info.targetOffset != 0.0f) &&
            (actor->lockOnGeneration == target.generation) && (actor->lockOnTimers[0] != 0)) {
            sTargets[count] = target;
            if (targetIndices != NULL) {
                targetIndices[count] = target.actorIndex;
            }
            count++;
        }
    }
    sTargetCount = count;
    return count;
}

bool Multilock_CanLockOn(s32 playerNum) {
    return Multilock_GetTargets(playerNum, NULL) < Multilock_GetCapacity(playerNum);
}

void Multilock_PlayLockSfx(s32 playerNum) {
    s32 ordinal = Multilock_GetTargets(playerNum, NULL) - 1;

    Audio_PlaySfx(NA_SE_LOCK_ON, gVersusMode ? gPlayer[playerNum].sfxSource : gDefaultSfxSource,
                  gVersusMode ? playerNum : 4, &sLockPitches[ordinal], &gDefaultMod, &gDefaultReverb);
}

bool Multilock_TryLock(Actor* actor) {
    s32 i;
    s32 actorIndex = actor - gActors;

    Multilock_GetTargets(0, NULL);
    for (i = 0; i < sTargetCount; i++) {
        if (sTargets[i].actorIndex == actorIndex) {
            return false;
        }
    }
    if (sTargetCount >= gMultilockCapacity) {
        return false;
    }
    sTargets[sTargetCount].actorIndex = actorIndex;
    sTargets[sTargetCount].generation = actor->lockOnGeneration;
    sTargetCount++;
    return true;
}

void Multilock_ClearLocks(void) {
    s32 i;

    for (i = 0; i < ARRAY_COUNT(gActors); i++) {
        gActors[i].lockOnTimers[0] = 0;
    }
    for (i = 0; i < ARRAY_COUNT(gPlayerShots); i++) {
        if ((gPlayerShots[i].obj.status != SHOT_FREE) &&
            (gPlayerShots[i].obj.id == PLAYERSHOT_LOCK_SEARCH) && (gPlayerShots[i].sourceId == 0)) {
            Object_Kill(&gPlayerShots[i].obj, gPlayerShots[i].sfxSource);
        }
    }
    sTargetCount = 0;
    gChargeTimers[0] = 0;
}

void Multilock_Reset(void) {
    s32 i;

    Multilock_ClearLocks();
    gMultilockCapacity = 1;
    for (i = 0; i < ARRAY_COUNT(sVersusCapacity); i++) {
        Multilock_ResetVersusPlayer(i);
    }
}

static void Multilock_ClearVersusLocks(s32 playerNum) {
    s32 i;

    for (i = 0; i < ARRAY_COUNT(gVsLockOnTimers); i++) {
        gVsLockOnTimers[i][playerNum] = 0;
    }
    for (i = 0; i < ARRAY_COUNT(gActors); i++) {
        gActors[i].lockOnTimers[playerNum] = 0;
    }
    for (i = 0; i < ARRAY_COUNT(gPlayerShots); i++) {
        PlayerShot* shot = &gPlayerShots[i];

        if ((shot->obj.status != SHOT_FREE) && (shot->obj.id == PLAYERSHOT_LOCK_SEARCH) &&
            (shot->sourceId == playerNum)) {
            Object_Kill(&shot->obj, shot->sfxSource);
        }
    }
    gChargeTimers[playerNum] = 0;
}

void Multilock_ResetVersusPlayer(s32 playerNum) {
    s32 i;

    sVersusCapacity[playerNum] = 1;
    sVersusUpgradeUses[playerNum] = 0;
    if (gVersusMode) {
        Multilock_ClearVersusLocks(playerNum);
        for (i = 0; i < ARRAY_COUNT(gVsLockOnTimers[playerNum]); i++) {
            gVsLockOnTimers[playerNum][i] = 0;
        }
    }
}

static void Multilock_AssignTarget(PlayerShot* shot, s32 targetIndex) {
    if (targetIndex >= ARRAY_COUNT(gActors)) {
        shot->isMultilockShot = true;
        shot->multilockTargetIndex = targetIndex;
    } else {
        Multilock_AssignShot(shot, &gActors[targetIndex]);
    }
}

static void Multilock_UpgradeVersus(s32 playerNum) {
    PlayerShot* shot;
    s32 targets[MULTILOCK_MAX_TARGETS];
    s32 count;
    s32 i;
    bool trackingInFlight = false;

    if (!Multilock_IsEnabled(playerNum)) {
        count = Multilock_GetTargets(playerNum, targets);
        for (i = 0; i < ARRAY_COUNT(gPlayerShots); i++) {
            shot = &gPlayerShots[i];
            if ((shot->obj.status == SHOT_ACTIVE) && (shot->obj.id == PLAYERSHOT_LOCK_ON) &&
                (shot->sourceId == playerNum) && !shot->isMultilockShot &&
                (shot->unk_60 == 0) && (shot->scale <= 1.0f)) {
                if (count != 0) {
                    Multilock_AssignTarget(shot, targets[count - 1]);
                    trackingInFlight = true;
                } else {
                    Multilock_AssignShot(shot, NULL);
                }
            }
        }
        if (trackingInFlight) {
            s32 target = targets[count - 1];

            if (target >= ARRAY_COUNT(gActors)) {
                gVsLockOnTimers[target - ARRAY_COUNT(gActors)][playerNum] = 0;
            } else {
                gActors[target].lockOnTimers[playerNum] = 0;
            }
        } else if (count != 0) {
            gChargeTimers[playerNum] = 21;
        }
    }
    sVersusCapacity[playerNum]++;
}

void Multilock_Upgrade(s32 playerNum) {
    s32 i;
    bool firstUpgrade = (gMultilockCapacity == 1);

    if (!Multilock_CanUpgrade(playerNum)) {
        return;
    }
    if (gVersusMode) {
        Multilock_UpgradeVersus(playerNum);
        return;
    }
    gMultilockCapacity++;
    if (firstUpgrade) {
        Actor* stockTarget = NULL;
        bool trackingInFlight = false;

        for (i = 0; i < ARRAY_COUNT(gActors); i++) {
            if ((gActors[i].obj.status == OBJ_ACTIVE) && (gActors[i].lockOnTimers[0] != 0)) {
                stockTarget = &gActors[i];
                break;
            }
        }
        for (i = 0; i < ARRAY_COUNT(gPlayerShots); i++) {
            PlayerShot* shot = &gPlayerShots[i];
            if ((shot->obj.status == SHOT_ACTIVE) && (shot->obj.id == PLAYERSHOT_LOCK_ON) &&
                (shot->sourceId == 0) && !shot->isMultilockShot) {
                if ((shot->unk_60 == 0) && (shot->scale <= 1.0f)) {
                    Multilock_AssignShot(shot, stockTarget);
                    trackingInFlight = true;
                } else {
                    Multilock_AssignShot(shot, NULL);
                }
            }
        }
        /* Stock uses the same timer for a pending lock and an already-fired shot. */
        if (trackingInFlight && (stockTarget != NULL)) {
            stockTarget->lockOnTimers[0] = 0;
        }
    }
    for (i = 0; i < ARRAY_COUNT(gActors); i++) {
        if ((gActors[i].obj.status == OBJ_ACTIVE) && (gActors[i].lockOnTimers[0] != 0)) {
            Multilock_TryLock(&gActors[i]);
        }
    }
    if (sTargetCount != 0) {
        gChargeTimers[0] = 21;
    }
}

void Multilock_ConvertDrop(Item* item) {
    if (!gVersusMode && Multilock_CanUpgrade(0) &&
        (((item->obj.id == OBJ_ITEM_SILVER_RING) && (Rand_ZeroOne() < 0.2f)) ||
         ((item->obj.id == OBJ_ITEM_LASERS) && (gLaserStrength[0] == LASERS_HYPER)))) {
        item->obj.id = OBJ_ITEM_BOMB;
        item->isMultilock = true;
    }
}

static void Multilock_SetupShot(Player* player, PlayerShot* shot, s32 targetIndex, f32 speed) {
    if (player->form == FORM_ARWING) {
        Player_SetupArwingShot(player, shot, 0.0f, 0.0f, PLAYERSHOT_LOCK_ON, speed);
    } else {
        Player_SetupTankShot(player, shot, PLAYERSHOT_LOCK_ON, speed);
    }
    Multilock_AssignTarget(shot, targetIndex);
}

bool Multilock_FireVolley(Player* player) {
    s32 targets[MULTILOCK_MAX_TARGETS];
    s32 slots[MULTILOCK_MAX_TARGETS];
    s32 count = Multilock_GetTargets(player->num, targets);
    s32 slotCount = ARRAY_COUNT(gPlayerShots) - (gVersusMode ? ARRAY_COUNT(gVsLockOnTimers) + 1 : 1);
    s32 freeCount = 0;
    s32 i;

    if (count == 0) {
        return false;
    }
    /* Leave the bomb and each versus player's stock charged-shot slot available. */
    for (i = 0; (i < slotCount) && (freeCount < count); i++) {
        if ((gPlayerShots[i].obj.status == SHOT_FREE) ||
            ((gPlayerShots[i].obj.id == PLAYERSHOT_LOCK_SEARCH) && (gPlayerShots[i].sourceId == player->num))) {
            slots[freeCount++] = i;
        }
    }
    if (freeCount < count) {
        return false;
    }
    for (i = 0; i < count; i++) {
        PlayerShot* shot = &gPlayerShots[slots[i]];
        if (shot->obj.status != SHOT_FREE) {
            Object_Kill(&shot->obj, shot->sfxSource);
        }
        Multilock_SetupShot(player, shot, targets[i], 70.0f);
    }
    if (gVersusMode) {
        Multilock_ClearVersusLocks(player->num);
        if ((count > 1) && (++sVersusUpgradeUses[player->num] == 3)) {
            sVersusUpgradeUses[player->num] = 0;
            sVersusCapacity[player->num]--;
        }
    } else {
        Multilock_ClearLocks();
    }
    Object_PlayerSfx(player->sfxSource, NA_SE_LOCK_ON_LASER, player->num);
    gControllerRumbleTimers[player->num] = 5;
    return true;
}

bool Multilock_FireBomb(Player* player) {
    s32 targets[MULTILOCK_MAX_TARGETS];
    s32 count = Multilock_GetTargets(player->num, targets);
    PlayerShot* shot = &gPlayerShots[ARRAY_COUNT(gPlayerShots) - 1];

    if ((count == 0) || (gBombCount[player->num] == 0) || (shot->obj.status != SHOT_FREE)) {
        return false;
    }
    Multilock_SetupShot(player, shot, targets[count - 1], 60.0f);
    shot->unk_48 = 30.0f;
    gBombCount[player->num]--;
    if (gVersusMode) {
        Multilock_ClearVersusLocks(player->num);
    } else {
        Multilock_ClearLocks();
    }
    Audio_InitBombSfx(player->num, 1);
    Audio_PlayBombFlightSfx(player->num, shot->sfxSource);
    return true;
}

void Multilock_AssignShot(PlayerShot* shot, Actor* actor) {
    shot->isMultilockShot = true;
    if (actor != NULL) {
        shot->multilockTargetIndex = actor - gActors;
        shot->multilockGeneration = actor->lockOnGeneration;
    } else {
        shot->multilockGeneration = 0;
        shot->unk_60 = 1;
    }
}

bool Multilock_GetShotTarget(PlayerShot* shot, Vec3f* pos) {
    Actor* actor;
    s32 target = shot->multilockTargetIndex;

    if (gVersusMode && (target >= ARRAY_COUNT(gActors))) {
        Player* player;

        target -= ARRAY_COUNT(gActors);
        if ((target >= gCamCount) || !Multilock_IsVersusTarget(target)) {
            return false;
        }
        player = &gPlayer[target];
        *pos = player->pos;
        pos->y += (player->form == FORM_ARWING) ? 0.0f : 30.0f;
        pos->z = player->trueZpos;
        return true;
    }

    if (shot->multilockGeneration == 0) {
        return false;
    }
    actor = &gActors[target];

    if ((actor->obj.status == OBJ_ACTIVE) && (actor->info.targetOffset != 0.0f) &&
        (actor->lockOnGeneration == shot->multilockGeneration)) {
        *pos = actor->obj.pos;
        pos->y += actor->info.targetOffset;
        return true;
    }
    return false;
}
