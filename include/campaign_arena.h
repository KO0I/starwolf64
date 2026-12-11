#ifndef CAMPAIGN_ARENA_H
#define CAMPAIGN_ARENA_H

#include "sf64level.h"

struct Player;

LevelId CampaignArena_Level(VsStage stage);
LevelId CampaignArena_VisualLevel(void);
void CampaignArena_Load(void);
void CampaignArena_SetupPlayer(struct Player* player);

#endif
