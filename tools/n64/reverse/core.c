#include "global.h"
#include "venom_mission.h"

typedef struct {
    u32 magic, boots, updates, hookError;
} ReverseProof;
__attribute__((section(".reverse_state"),used))
volatile ReverseProof gReverseProof = {0x52565253};

void Reverse_InstallHooks(void);
void Map_Setup_Menu(void);
void ReverseTitania_Reset(void);
void TitaniaN64_AfterSetup(Player*);
void TitaniaN64_RefreshAssets(void);
void TitaniaN64_LevelComplete(Player*);
void Reverse_OriginalLevelComplete(Player*);
bool TitaniaN64_DrawRadio(void);
void VenomN64_PlayerSetup(Player*);
void VenomN64_ActorAllRange_Update(Actor*);
void VenomN64_ActorAllRange_ApplyDamage(Actor*);
s32 VenomN64_MessageId(u16*);
extern s32 D_ending_80196D00;

void Reverse_OriginalPlayerSetup(Player*);
void Reverse_OriginalPlayerUpdate(Player*);
void Reverse_OriginalObjectUpdate(void);
void Reverse_OriginalRadioDraw(void);
void Reverse_OriginalHudDraw(void);
void Reverse_OriginalActorCutsceneUpdate(Actor*);
void Reverse_OriginalAllRangeUpdate(Actor*);
void Reverse_OriginalAllRangeDamage(Actor*);
void Reverse_OriginalDrawLaser(PlayerShot*);
s32 Reverse_OriginalMessageId(u16*);

void Reverse_ResetCampaign(void) {
    gVenomMissionPhase = VENOM_CLOUD_OPENING;
    ReverseTitania_Reset();
    /* The inherited cartridge's Multilock ABI starts with magic/capacity/count. */
    volatile u32* weapon = (volatile u32*)0x8015B320;
    if (weapon[0] == 0x4d4c4f43) {
        weapon[1] = 1;
        weapon[2] = 0;
        weapon[8] = 0;
    }
}

void Reverse_Boot(void) {
    Reverse_InstallHooks();
    gReverseProof.boots++;
    Map_Setup_Menu();
}

void Reverse_PlayerSetup(Player* player) {
    /* The escape continues mission zero; it must not reset campaign equipment. */
    if (VenomMission_IsEscape()) gClearPlayerInfo = false;
    Reverse_OriginalPlayerSetup(player);
    VenomN64_PlayerSetup(player);
    TitaniaN64_AfterSetup(player);
}

void Reverse_PlayerUpdate(Player* player) {
    s32 hits = gHitCount;
    s32 mission = gMissionNumber;
    TitaniaN64_RefreshAssets();
    Reverse_OriginalPlayerUpdate(player);
    if (player->num != 0 || gVersusMode) return;
    if (gCurrentLevel == LEVEL_AREA_6 && gNextGameState == GSTATE_PLAY && gNextLevel == LEVEL_VENOM_2) {
        /* Map_Setup_Play owns bookkeeping in the reverse campaign. */
        gMissionNumber = mission;
        gHitCount = hits;
        gNextGameState = GSTATE_MAP;
        gLastGameState = GSTATE_PLAY;
        gNextLevelPhase = 0;
    }
    if (gCurrentLevel == LEVEL_CORNERIA && player->state == PLAYERSTATE_NEXT &&
        gFadeoutType == 4 && gNextGameState == GSTATE_MAP) {
        gNextGameState = GSTATE_ENDING;
        D_ending_80196D00 = 0;
        AUDIO_SET_SPEC(SFXCHAN_0,AUDIOSPEC_27);
    }
}

void Reverse_ObjectUpdate(void) {
    gReverseProof.updates++;
    TitaniaN64_RefreshAssets();
    VenomMission_UpdateEscape();
    Reverse_OriginalObjectUpdate();
}

void Reverse_RadioDraw(void) {
    if (gGameState == GSTATE_PLAY && gCurrentLevel == LEVEL_TITANIA && TitaniaN64_DrawRadio()) return;
    Reverse_OriginalRadioDraw();
}

void Reverse_HudDraw(void) {
    Reverse_OriginalHudDraw();
    VenomMission_DrawHUD();
}

void Reverse_ActorCutsceneUpdate(Actor* actor) {
    if (!VenomMission_UpdateActor(actor)) Reverse_OriginalActorCutsceneUpdate(actor);
}

void Reverse_AllRangeUpdate(Actor* actor) {
    if (VenomMission_IsArena() && actor->aiType != AI360_EVENT_HANDLER)
        VenomN64_ActorAllRange_Update(actor);
    else Reverse_OriginalAllRangeUpdate(actor);
}

void Reverse_AllRangeDamage(Actor* actor) {
    if (VenomMission_IsArena()) VenomN64_ActorAllRange_ApplyDamage(actor);
    else Reverse_OriginalAllRangeDamage(actor);
}

void BolseN64_DrawLaser(PlayerShot*);
void Reverse_DrawLaser(PlayerShot* shot) {
    if (gCurrentLevel == LEVEL_BOLSE) { BolseN64_DrawLaser(shot); return; }
    if (!VenomMission_DrawEnemyLaser(shot)) Reverse_OriginalDrawLaser(shot);
}

s32 Reverse_MessageId(u16* message) {
    s32 id = VenomN64_MessageId(message);
    return id >= 0 ? id : Reverse_OriginalMessageId(message);
}

void* memset(void* destination, int value, size_t count) {
    unsigned char* out = destination;
    while (count--) *out++ = value;
    return destination;
}

/* Reverse map progression owns the Bolse/Area 6 save and mission increment. */
void Reverse_LegacyMissionSave(void) {}

void Reverse_LevelComplete(Player* player) {
    if (gCurrentLevel == LEVEL_TITANIA) {
        gCsFrameCount++;
        TitaniaN64_LevelComplete(player);
    } else Reverse_OriginalLevelComplete(player);
}
