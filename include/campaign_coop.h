#ifndef CAMPAIGN_COOP_H
#define CAMPAIGN_COOP_H
#include "global.h"

bool Coop_Enabled(void);
void Coop_Init(void);
void Coop_Leave(void);
void Coop_PlayerUpdate(Player* player);
bool Coop_Down(Player* player);
void Coop_CameraUpdate(Player* player);
bool Coop_DrawView(s32 slot);
const u8* Coop_Color(s32 slot);
void Coop_DrawHUD(void);
void Coop_EnemyLaser(Effect* effect);
#endif
