#include "global.h"
#include "reverse_crusher.h"

extern u8 gTurretData[];
void Crusher_OriginalInit(Boss*);
void Crusher_OriginalUpdate(Boss*);
void Crusher_OriginalDraw(Boss*);

void Crusher_Init(Boss* boss) {
    Crusher_OriginalInit(boss);
    Crusher_SetHealth(boss, true);
}

static void Crusher_DrawLaser(Effect* shot) {
    RCP_SetupDL_21();
    Graphics_SetScaleMtx(4.0f);
    gSPDisplayList(gMasterDisp++, 0x0101AD20);
    RCP_SetupDL(&gMasterDisp, SETUPDL_64);
}

void Crusher_Update(Boss* boss) {
    // Retail increments the boss clock at the start of the update.
    s32 frame = gBossFrameCount + 1;
    if (Crusher_ShouldFire(boss, frame)) {
        Matrix_RotateY(gCalcMatrix, boss->obj.rot.y * M_DTOR, MTXF_NEW);
        Matrix_RotateX(gCalcMatrix, boss->obj.rot.x * M_DTOR, MTXF_APPLY);
        Matrix_RotateZ(gCalcMatrix, boss->obj.rot.z * M_DTOR, MTXF_APPLY);
        Vec3f pos = Crusher_Muzzle(boss, frame);
        // The retail call returns void and allocates from the end of the pool.
        for (s32 i = ARRAY_COUNT(gEffects) - 1; i >= 0; i--) {
            if (gEffects[i].obj.status != OBJ_FREE) continue;
            Effect_EnemyLaser(OBJ_EFFECT_ENEMY_LASER_1, pos.x, pos.y, pos.z, 80.0f);
            if (gEffects[i].obj.status != OBJ_FREE && gEffects[i].obj.id == OBJ_EFFECT_ENEMY_LASER_1)
                gEffects[i].info.draw = (ObjectFunc) Crusher_DrawLaser;
            break;
        }
    }
    Crusher_OriginalUpdate(boss);
    if (gBossFrameCount > 406) gBossHealthBar = Crusher_HealthBar(boss, true);
}

void Crusher_Draw(Boss* boss) {
    if (Crusher_TurretsActive(boss)) {
        gSPSegment(gMasterDisp++, 6, ((u32)gTurretData - 0x5BE0) & 0x1FFFFFFF);
        for (s32 i = 0; i < ARRAY_COUNT(sCrusherTurrets); i++) {
            Vec3f mount = sCrusherTurrets[i];
            Matrix_Push(&gGfxMatrix);
            Matrix_Translate(gGfxMatrix, mount.x, mount.y, mount.z, MTXF_APPLY);
            Matrix_RotateY(gGfxMatrix, M_PI, MTXF_APPLY);
            Matrix_Scale(gGfxMatrix, 0.45f, 0.45f, 0.45f, MTXF_APPLY);
            Matrix_SetGfxMtx(&gMasterDisp);
            gSPDisplayList(gMasterDisp++, 0x060205D0);
            Matrix_Pop(&gGfxMatrix);
        }
        gSPSegment(gMasterDisp++, 6, gSegments[6] & 0x1FFFFFFF);
        Matrix_SetGfxMtx(&gMasterDisp);
    }
    Crusher_OriginalDraw(boss);
}
