#include "global.h"
#include "campaign_arena.h"
#include "assets/ast_corneria.h"

LevelId CampaignArena_Level(VsStage stage) {
    switch (stage) {
        case VS_STAGE_VENOM_SHOWDOWN:     return LEVEL_VENOM_2;
        case VS_STAGE_CORNERIA_GRANGA:    return LEVEL_CORNERIA;
        case VS_STAGE_FORTUNA_BASE:       return LEVEL_FORTUNA;
        case VS_STAGE_KATINA_BASE:        return LEVEL_KATINA;
        case VS_STAGE_SECTOR_Z_GREAT_FOX: return LEVEL_SECTOR_Z;
        case VS_STAGE_BOLSE_EXTERIOR:     return LEVEL_BOLSE;
        default:                          return LEVEL_VERSUS;
    }
}

LevelId CampaignArena_VisualLevel(void) {
    return gCurrentLevel == LEVEL_VERSUS ? CampaignArena_Level(gVersusStage) : gCurrentLevel;
}

typedef struct ArenaStarts {
    f32 radius;
    f32 courseOffset;
    f32 bearings[4];
} ArenaStarts;

// Bearings leave the chase camera and the first stretch of each flight path clear of the campaign scenery.
static const ArenaStarts sArenaStarts[] = {
    [VS_STAGE_VENOM_SHOWDOWN]     = { 5400.0f, -15.0f, { 65.0f, 245.0f, 155.0f, 335.0f } },
    [VS_STAGE_CORNERIA_GRANGA]    = { 4800.0f, -12.0f, { 45.0f, 225.0f, 135.0f, 315.0f } },
    [VS_STAGE_FORTUNA_BASE]       = { 6000.0f,  12.0f, { 35.0f, 235.0f, 100.0f, 300.0f } },
    [VS_STAGE_KATINA_BASE]        = { 6000.0f,  12.0f, { 45.0f, 225.0f, 135.0f, 315.0f } },
    [VS_STAGE_SECTOR_Z_GREAT_FOX] = { 6200.0f, -12.0f, { 60.0f, 240.0f, 150.0f, 330.0f } },
    [VS_STAGE_BOLSE_EXTERIOR]     = { 6000.0f,  12.0f, { 45.0f, 225.0f, 135.0f, 315.0f } },
};

void CampaignArena_SetupPlayer(Player* player) {
    const ArenaStarts* starts = &sArenaStarts[gVersusStage];
    f32 bearing = starts->bearings[gPlayerNum];

    player->pos.x = starts->radius * SIN_DEG(bearing);
    player->pos.y = 580.0f;
    player->pos.z = starts->radius * COS_DEG(bearing);
    player->trueZpos = player->pos.z;
    player->yRot_114 = bearing + starts->courseOffset;
    if (gVersusStage == VS_STAGE_BOLSE_EXTERIOR) {
        player->pathFloor = gGroundHeight + 40.0f;
    }
}

static void LoadScenery(LevelId level) {
    const ObjectInit* objects = level == LEVEL_CORNERIA ? SEGMENTED_TO_VIRTUAL(aCoAllRangeLevelObjects)
                                                        : SEGMENTED_TO_VIRTUAL(gLevelObjectInits[level]);
    s32 sceneryCount = 0;
    s32 spriteCount = 0;
    f32 zSign = (level == LEVEL_BOLSE || level == LEVEL_VENOM_2 || level == LEVEL_SECTOR_Z) ? -1.0f : 1.0f;

    for (const ObjectInit* entry = objects; entry->id > OBJ_INVALID; entry++) {
        Object* obj;
        ObjectInfo* info;
        if (entry->id < OBJ_SCENERY_MAX && entry->id != OBJ_SCENERY_LEVEL_OBJECTS && sceneryCount < 200) {
            Scenery360* scenery = &gScenery360[sceneryCount++];
            Scenery360_Initialize(scenery);
            obj = &scenery->obj;
            info = &scenery->info;
        } else if ((entry->id == OBJ_SPRITE_CO_TREE || entry->id == OBJ_SPRITE_FO_POLE) &&
                   spriteCount < ARRAY_COUNT(gSprites)) {
            Sprite* sprite = &gSprites[spriteCount++];
            Sprite_Initialize(sprite);
            obj = &sprite->obj;
            info = &sprite->info;
        } else {
            continue;
        }

        obj->status = OBJ_ACTIVE;
        obj->id = entry->id;
        obj->pos.x = entry->xPos;
        obj->pos.y = entry->yPos;
        obj->pos.z = zSign * entry->zPos1;
        obj->rot.y = entry->rot.y;
        Object_SetInfo(info, obj->id);
        if (obj->id == OBJ_SCENERY_CO_BUMP_1) {
            info->dList = (Gfx*) D_CO_6020760;
        }
    }
}

void CampaignArena_Load(void) {
    LevelId level = CampaignArena_Level(gVersusStage);
    Boss* landmark = &gBosses[0];
    s32 id;

    LoadScenery(level);
    switch (level) {
        case LEVEL_FORTUNA:  id = OBJ_BOSS_FO_BASE; break;
        case LEVEL_KATINA:   id = OBJ_BOSS_KA_FLBASE; break;
        case LEVEL_SECTOR_Z: id = OBJ_BOSS_SZ_GREAT_FOX; break;
        case LEVEL_BOLSE:
            id = OBJ_BOSS_BO_BASE;
            gDrawGround = true;
            break;
        case LEVEL_VENOM_2:  id = OBJ_BOSS_VE2_BASE; break;
        default: return;
    }

    // The native landmark owns its collision and drawing. Story events run in its update callback.
    Boss_Initialize(landmark);
    landmark->obj.status = OBJ_ACTIVE;
    landmark->obj.id = id;
    Object_SetInfo(&landmark->info, id);
    landmark->info.action = NULL;
    if (level == LEVEL_SECTOR_Z) {
        landmark->obj.rot.y = 270.0f;
        gGreatFoxIntact = true;
    } else if (level == LEVEL_FORTUNA) {
        landmark->fwork[1] = 28.0f;
        landmark->fwork[2] = 23.0f;
    }
}
