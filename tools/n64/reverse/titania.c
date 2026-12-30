/* The native encounter is compiled unchanged apart from its resource boundary. */
#include "titania_compat.h"
#include "titania_native.inc"

void TitaniaN64_RefreshAssets(void) {
    if (gCurrentLevel == LEVEL_TITANIA && sReverseTitania.vehicleConfirmed &&
        sReverseTitania.vehicle == FORM_ARWING) {
        u32 base = ((u32)&D_arwing_3015AF4 - 0x15AF4) & 0x1FFFFFFF;
        gSegments[3] = base;
        gSPSegment(gUnkDisp1++, 3, base);
    }
}

void TitaniaN64_AfterSetup(Player* player) {
    if (gCurrentLevel == LEVEL_TITANIA && player->num == 0) ReverseTitania_Setup(player);
}
void TitaniaN64_LevelStart(Player* player) {
    if (!ReverseTitania_Start(player)) TitaniaN64_OriginalLevelStart(player);
    TitaniaN64_RefreshAssets();
}
void TitaniaN64_LevelComplete(Player* player) { ReverseTitania_Complete(player); }
void TitaniaN64_GorasUpdate(Boss* boss) {
    if (sReverseTitania.phase != RT_REUNION) ReverseTitania_Update(boss);
}
void TitaniaN64_GorasDraw(Boss* boss) {
    ReverseTitania_DrawEncounter(boss);
    if (sReverseTitania.phase == RT_ESCORT || sReverseTitania.phase == RT_REUNION)
        TitaniaN64_OriginalGorasDraw(boss);
}
void TitaniaN64_ActorUpdate(Actor* actor) { ReverseTitania_ActorUpdate(actor); }
void TitaniaN64_ActorDraw(Actor* actor) { ReverseTitania_ActorDraw(actor); }
bool TitaniaN64_DrawRadio(void) { return ReverseTitania_DrawRadio(); }
