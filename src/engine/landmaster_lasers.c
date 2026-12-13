#include "global.h"

#ifdef LANDMASTER_US_REV1
extern Gfx D_landmaster_3006940[], D_versus_301AD60[];
#else
#include "assets/ast_landmaster.h"
#include "assets/ast_versus.h"
#endif

/* A nested list keeps the cannon's tier color even when co-op tints player effects. */
static Gfx sTankLaserRed[] = {
    gsDPSetPrimColor(0, 0, 255, 255, 255, 255), gsDPSetEnvColor(255, 32, 24, 0), gsSPEndDisplayList(),
};
static Gfx sTankLaserBlue[] = {
    gsDPSetPrimColor(0, 0, 255, 255, 255, 255), gsDPSetEnvColor(32, 96, 255, 0), gsSPEndDisplayList(),
};

void Landmaster_DrawLaser(PlayerShot* shot) {
    LaserStrength tier = gLaserStrength[shot->sourceId];
    s32 beams = tier == LASERS_SINGLE ? 1 : 2;

    RCP_SetupDL(&gMasterDisp, gVersusMode ? SETUPDL_49 : SETUPDL_68);
    gSPClearGeometryMode(gMasterDisp++, G_CULL_BACK);
    Gfx* palette = tier == LASERS_HYPER ? sTankLaserBlue : sTankLaserRed;
#ifdef LANDMASTER_US_REV1
    gSPDisplayList(gMasterDisp++, OS_K0_TO_PHYSICAL(palette));
#else
    gSPDisplayList(gMasterDisp++, palette);
#endif
    for (s32 i = 0; i < beams; i++) {
        Matrix_Push(&gGfxMatrix);
        if (beams == 2) {
            Matrix_Translate(gGfxMatrix, i == 0 ? -30.0f : 30.0f, 0.0f, 0.0f, MTXF_APPLY);
        }
        Matrix_RotateY(gGfxMatrix, (gGameFrameCount & 1) ? 0.0f : M_PI, MTXF_APPLY);
        Matrix_RotateZ(gGfxMatrix, 30.0f * M_DTOR, MTXF_APPLY);
        Matrix_Scale(gGfxMatrix, 1.0f, 0.65f, 1.0f, MTXF_APPLY);
        Matrix_SetGfxMtx(&gMasterDisp);
        if (gVersusMode) {
            gSPDisplayList(gMasterDisp++, D_versus_301AD60);
        } else {
            gSPDisplayList(gMasterDisp++, D_landmaster_3006940);
        }
        Matrix_Pop(&gGfxMatrix);
    }
}

/* Keep the stage's gold ring and place a normal laser pickup on its approach. */
void Item_Load(Item* item, ObjectInit* init);

void Landmaster_LoadCourseItem(Item* item, ObjectInit* init) {
    Item_Load(item, init);
    if (init->id != OBJ_ITEM_GOLD_RING || gVersusMode ||
        (gCamCount == 1 && gLaserStrength[0] == LASERS_HYPER) ||
        (gCurrentLevel != LEVEL_TITANIA && gCurrentLevel != LEVEL_MACBETH)) {
        return;
    }
    for (s32 i = 0; i < ARRAY_COUNT(gItems); i++) {
        if (gItems[i].obj.status == OBJ_FREE) {
            ObjectInit laser = *init;
            laser.id = OBJ_ITEM_LASERS;
            laser.zPos2 += 300;
            Item_Load(&gItems[i], &laser);
            break;
        }
    }
}

#ifdef LANDMASTER_US_REV1
/* The retail ObjectInfo entry normally routes all laser pickups through the wing check. */
void ItemPickup_Update(Item*);
void Landmaster_UpdateLaserPickup(Item* item) {
    if (gPlayer[0].form == FORM_LANDMASTER) {
        ItemPickup_Update(item);
    } else {
        ItemLasers_Update(item);
    }
}
#endif
