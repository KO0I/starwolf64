#ifndef MULTILOCK_H
#define MULTILOCK_H

#define MULTILOCK_MAX_TARGETS 3

extern s32 gMultilockCapacity;

s32 Multilock_GetCapacity(s32 playerNum);
s32 Multilock_GetVersusUpgradeLimit(void);
bool Multilock_IsEnabled(s32 playerNum);
bool Multilock_CanUpgrade(s32 playerNum);
void Multilock_Upgrade(s32 playerNum);
void Multilock_Reset(void);
void Multilock_ResetVersusPlayer(s32 playerNum);
void Multilock_ClearLocks(void);
void Multilock_ActorInitialized(Actor* actor);
s32 Multilock_GetTargets(s32 playerNum, s32* targetIndices);
bool Multilock_TryLock(Actor* actor);
bool Multilock_CanLockOn(s32 playerNum);
void Multilock_PlayLockSfx(s32 playerNum);
void Multilock_ConvertDrop(Item* item);
bool Multilock_FireVolley(Player* player);
bool Multilock_FireBomb(Player* player);
void Multilock_AssignShot(PlayerShot* shot, Actor* actor);
bool Multilock_GetShotTarget(PlayerShot* shot, Vec3f* pos);
void Multilock_DrawItem(Item* item);
void Multilock_DrawIndicators(s32 playerNum, const Vec3f* versusViewPos);

#endif
