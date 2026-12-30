/*
 * File: fox_co.c
 * System: Corneria
 * Description: Level: Corneria
 */

#include "global.h"
#include "assets/ast_arwing.h"
#include "assets/ast_corneria.h"
#include "fox_co.h"


#include "bolse_station.h"
#include "bolse_robot_eye.inc"

u8 sFightCarrier;
f32 sCoGrangaWork[68];

typedef struct StationGranga {
    f32 work[68];
    f32 hitbox[1 + 10 * 6];
    s32 frame;
} StationGranga;
static StationGranga sStationGranga[2];

static f32* Corneria_GrangaWork(CoGranga* boss) {
    return gCurrentLevel == LEVEL_BOLSE ? sStationGranga[boss->index].work : sCoGrangaWork;
}

static s32* Corneria_GrangaFrame(CoGranga* boss) {
    return gCurrentLevel == LEVEL_BOLSE ? &sStationGranga[boss->index].frame : &gBossFrameCount;
}

void Corneria_CoBuildingOnFire_Update(CoBuildingOnFire* this) {
}

void Corneria_CoBuildingOnFire_Draw(CoBuildingOnFire* this) {
    gSPClearGeometryMode(gMasterDisp++, G_CULL_BACK);
    gSPDisplayList(gMasterDisp++, D_CO_60199D0);
    gSPSetGeometryMode(gMasterDisp++, G_CULL_BACK);
}

void Corneria_CoSmoke_Update(CoSmoke* this) {
    f32 x;
    f32 y;
    f32 z;

    if ((gGameFrameCount % 4) == 0) {
        x = RAND_FLOAT_CENTERED(10.0f);
        y = RAND_FLOAT_CENTERED(10.0f);
        z = RAND_FLOAT(0.5f) + 1.0f;
        Effect_Effect343_Spawn(this->obj.pos.x + x, this->obj.pos.y + y, this->obj.pos.z, 4.0f * z);
    }
}

void Corneria_BossMissile_Setup(Actor* this, f32 xPos, f32 yPos, f32 zPos, f32 arg4, f32 xRot, f32 yRot, s32 arg7,
                                s32 eventType, ObjectId objId) {
    s32 stationTarget = -1;
    if (gCurrentLevel == LEVEL_BOLSE) {
        Vec3f target = gPlayer[0].pos;
        f32 nearest = 1e30f;
        for (s32 i = 1; i <= 3; i++) {
            if (gActors[i].obj.status != OBJ_ACTIVE || gTeamShields[i] <= 0) continue;
            Vec3f position = gActors[i].obj.pos;
            f32 distance = SQ(position.x-xPos)+SQ(position.y-yPos)+SQ(position.z-zPos);
            if (distance < nearest) { nearest = distance; target = position; stationTarget = i; }
        }
        f32 dx = target.x-xPos, dy = target.y-yPos, dz = target.z-zPos;
        yRot = atan2f(dx,dz)*M_RTOD;
        xRot = -atan2f(dy,sqrtf(SQ(dx)+SQ(dz)))*M_RTOD;
    }
    Actor_Initialize(this);
    if (gCurrentLevel == LEVEL_BOLSE && objId == OBJ_ACTOR_MISSILE_SEEK_TEAM) {
        this->iwork[1] = stationTarget > 0 ? stationTarget : 10000;
        this->iwork[2] = 1;
    }
    this->obj.status = OBJ_INIT;
    this->obj.id = objId;
    this->obj.pos.x = xPos;
    this->obj.pos.y = yPos;
    this->obj.pos.z = zPos;
    this->obj.rot.x = xRot;
    this->obj.rot.y = yRot;
    this->timer_0BC = arg7;
    this->timer_0BE = 20;
    this->eventType = eventType;
    this->fwork[5] = arg4;
    Object_SetInfo(&this->info, this->obj.id);
}

void Corneria_BossMissile_Spawn(f32 xPos, f32 yPos, f32 zPos, f32 arg3, f32 xRot, f32 yRot, s32 arg6, s32 eventType,
                                ObjectId objId) {
    s32 i;

    for (i = 0; i < ARRAY_COUNT(gActors); i++) {
        if (gActors[i].obj.status == OBJ_FREE) {
            Corneria_BossMissile_Setup(&gActors[i], xPos, yPos, zPos, arg3, xRot, yRot, arg6, eventType, objId);
            break;
        }
    }
}

void Corneria_CoGranga_ShootLaser(CoGranga* this, f32 x, f32 y, f32 z) {
    Vec3f src;
    Vec3f dest;

    src.x = x;
    src.y = y;
    src.z = z;

    if (gCurrentLevel == LEVEL_BOLSE) {
        Matrix_RotateY(gCalcMatrix,this->obj.rot.y*M_DTOR,MTXF_NEW);
        Matrix_RotateX(gCalcMatrix,this->obj.rot.x*M_DTOR,MTXF_APPLY);
        Matrix_RotateZ(gCalcMatrix,this->obj.rot.z*M_DTOR,MTXF_APPLY);
        Matrix_Scale(gCalcMatrix,this->scale,this->scale,this->scale,MTXF_APPLY);
    }
    Matrix_MultVec3fNoTranslate(gCalcMatrix, &src, &dest);

    Effect_EnemyLaser(OBJ_EFFECT_ENEMY_LASER_1, this->obj.pos.x + dest.x, this->obj.pos.y + dest.y,
                      this->obj.pos.z + dest.z, 100.0f);
}

#ifdef REVERSE_CAMPAIGN
s32 (*gBolseEnemyDropId)(s32 slot, s32 itemId);
#endif

void Corneria_Granga_SpawnItem(Boss* this, f32 x, f32 y, f32 z, ObjectId itemId) {
    s32 i;

    for (i = 0; i < ARRAY_COUNT(gItems); i++) {
        if (gItems[i].obj.status == OBJ_FREE) {
            Item_Initialize(&gItems[i]);
            gItems[i].obj.status = OBJ_INIT;
            gItems[i].obj.id = itemId;
#ifdef REVERSE_CAMPAIGN
            gItems[i].obj.id = gBolseEnemyDropId(i, itemId);
#endif
            gItems[i].timer_4A = 8;
            gItems[i].obj.pos.x = x;
            gItems[i].obj.pos.y = y;
            gItems[i].obj.pos.z = z;
            CALL_CANCELLABLE_EVENT(ItemDropEvent, &gItems[i]) {
                Object_SetInfo(&gItems[i].info, gItems[i].obj.id);
            }
            break;
        }
    }
}

void Corneria_Granga_Init(CoGranga* this) {
    f32* work = Corneria_GrangaWork(this);
    s32* frame = Corneria_GrangaFrame(this);
    s32 i;

    (*frame) = 0;

    if (gLevelMode == LEVELMODE_ON_RAILS) {
        if (gPlayer[0].state == PLAYERSTATE_ACTIVE) {
            gPlayer[0].state = PLAYERSTATE_START_360;
            gPlayer[0].csState = 0;
            SEQCMD_STOP_SEQUENCE(SEQ_PLAYER_BGM, 50);
            SEQCMD_STOP_SEQUENCE(SEQ_PLAYER_FANFARE, 50);
        }
        Object_Kill(&this->obj, this->sfxSource);
        return;
    }

    if (gCurrentLevel == LEVEL_BOLSE) {
        StationGranga* instance = &sStationGranga[this->index];
        memcpy(instance->hitbox, this->info.hitbox, sizeof(instance->hitbox));
        for (s32 j = 1; j < ARRAY_COUNT(instance->hitbox); j++) {
            if (fabsf(instance->hitbox[j]) < 50000) instance->hitbox[j] *= BOLSE_STATION_ROBOT_SCALE;
        }
        this->info.hitbox = instance->hitbox;
    }
    for (i = 0; i < 68; i++) {
        work[i] = 0.0f;
    }
}

void Corneria_8018798C(CoGranga* this, f32 xPos, f32 yPos, f32 zPos, f32 scale) {
    Effect386_Spawn1(xPos, yPos, zPos, 0.0f, 0.0f, 0.0f, scale, 30);
    Effect_SpawnTimedSfxAtPos(&this->obj.pos, NA_SE_OB_DAMAGE_M);
}

void Corneria_801879F0(CoGranga* this, f32 xPos, f32 yPos, f32 zPos, f32 scale) {
    Effect_Effect341_Spawn(xPos, yPos, zPos, scale);
    Effect_SpawnTimedSfxAtPos(&this->obj.pos, NA_SE_OB_DAMAGE_M);
}

void Corneria_80187A38(CoGranga* this, f32 xPos, f32 yPos, f32 zPos, f32 scale, s32 timer) {
    Effect_Effect390_Spawn(xPos, yPos, zPos, this->vel.x, this->vel.y, this->vel.z, scale, timer);
}

f32 Corneria_80187A88(s32 angle) {
    f32 ret = angle * 0.5f;

    if (ret > 8.0f) {
        ret = 8.0f;
    }
    return ret;
}

void Corneria_CoGranga_HandleDamage(CoGranga* this) {
    f32* work = Corneria_GrangaWork(this);
    s32* frame = Corneria_GrangaFrame(this);
    CoTree* tree;
    s32 item;
    s32 i;

    if (this->dmgType != DMG_NONE) {
        this->dmgType = DMG_NONE;

        if (this->dmgPart == GRANGA_DMG_BACKPACK) {
            this->swork[GRANGA_BACKPACK_DMG_IND] = DMG_FLICKER_15;
            this->swork[GRANGA_BACKPACK_HP] -= this->damage;

            Corneria_80187A38(this, work[GRANGA_WORK_62], work[GRANGA_WORK_63],
                              work[GRANGA_WORK_64], 0.2f, 20);

            if (this->swork[GRANGA_BACKPACK_HP] < 30) {
                Effect_SpawnTimedSfxAtPos(&this->obj.pos, NA_SE_EN_KNOCK_DOWN);
            } else {
                Effect_SpawnTimedSfxAtPos(&this->obj.pos, NA_SE_OB_DAMAGE_M);
            }

            if (gCurrentLevel != LEVEL_BOLSE) Radio_PlayMessage(gMsg_ID_2270, RCID_BOSS_CORNERIA);

            if (this->swork[GRANGA_BACKPACK_HP] <= 0) { // Boss defeat check
                this->swork[GRANGA_BACKPACK_DMG_IND] = DMG_DESTROYED;
                this->info.hitbox[1 + 0] = 100000.0f;

                Corneria_8018798C(this, work[GRANGA_WORK_62], work[GRANGA_WORK_63],
                                  work[GRANGA_WORK_64], 10.0f);

                AUDIO_PLAY_SFX(NA_SE_EN_DOWN_IMPACT, this->sfxSource, 4);

                gScreenFlashTimer = 8;

                if (fabsf(this->obj.rot.x) < 20.0f) {
                    this->swork[GRANGA_SWK_32] = true;
                }

                this->state = GRANGA_EXPLODE;

                this->timer_050 = 100;

                if (gCurrentLevel != LEVEL_BOLSE) {
                    SEQCMD_STOP_SEQUENCE(SEQ_PLAYER_BGM, 80);
                    SEQCMD_STOP_SEQUENCE(SEQ_PLAYER_FANFARE, 80);

                    gCsFrameCount = 0;

                    if ((gPlayer[0].state == PLAYERSTATE_ACTIVE) || (gPlayer[0].state == PLAYERSTATE_U_TURN)) {
                        gPlayer[0].state = PLAYERSTATE_LEVEL_COMPLETE;
                        gPlayer[0].csState = gPlayer[0].csTimer = 0;
                        gPlayer[0].rot.y += gPlayer[0].yRot_114;

                        if (gPlayer[0].rot.y > 360.0f) {
                            gPlayer[0].rot.y -= 360.0f;
                        }
                        if (gPlayer[0].rot.y < 0.0f) {
                            gPlayer[0].rot.y += 360.0f;
                        }
                        gPlayer[0].yRot_114 = 0.0f;
                    }

                    if (gCurrentLevel != LEVEL_BOLSE) Radio_PlayMessage(gMsg_ID_2280, RCID_BOSS_CORNERIA);
                }

                Boss_AwardBonus(this);

                (*frame) = 100000;
                return;
            }
        } else if (this->dmgPart == GRANGA_DMG_GUN) {
            this->swork[GRANGA_GUN_DMG_IND] = DMG_FLICKER_15;
            this->swork[GRANGA_SWK_20] = 30;
            this->swork[GRANGA_PLASMA_GUN_HP] -= this->damage;

            Corneria_801879F0(this, work[GRANGA_WORK_12] + RAND_FLOAT_CENTERED(60.0f),
                              work[GRANGA_WORK_13], work[GRANGA_WORK_14] + RAND_FLOAT_CENTERED(60.0f),
                              2.0f);
            Corneria_80187A38(this, work[GRANGA_WORK_12], work[GRANGA_WORK_13],
                              work[GRANGA_WORK_14], 0.1f, 20);

            if (this->swork[GRANGA_PLASMA_GUN_HP] <= 0) {
                this->swork[GRANGA_GUN_DMG_IND] = DMG_DESTROYED;
                this->info.hitbox[1 + 18] = 100000.0f;
                Corneria_8018798C(this, work[GRANGA_WORK_12], work[GRANGA_WORK_13],
                                  work[GRANGA_WORK_14], 10.0f);
            }
        }

        if (this->dmgPart == GRANGA_DMG_LEFT_ARM) {
            this->swork[GRANGA_LEFT_ARM_DMG_IND] = DMG_FLICKER_15;
            this->swork[GRANGA_SWK_21] = 30;
            this->swork[GRANGA_LEFT_ARM_HP] -= this->damage;

            Corneria_801879F0(this, work[GRANGA_WORK_06] + RAND_FLOAT_CENTERED(60.0f),
                              work[GRANGA_WORK_07], work[GRANGA_WORK_08] + RAND_FLOAT_CENTERED(60.0f),
                              2.0f);
            Corneria_80187A38(this, work[GRANGA_WORK_06], work[GRANGA_WORK_07],
                              work[GRANGA_WORK_08], 0.1f, 20);

            if (this->swork[GRANGA_LEFT_ARM_HP] <= 0) {
                this->swork[GRANGA_LEFT_ARM_DMG_IND] = DMG_DESTROYED;
                this->info.hitbox[1 + 6] = 100000.0f;
                Corneria_8018798C(this, work[GRANGA_WORK_06], work[GRANGA_WORK_07],
                                  work[GRANGA_WORK_08], 7.0f);
            }
        } else if (this->dmgPart == GRANGA_DMG_RIGHT_ARM) {
            this->swork[GRANGA_RIGHT_ARM_DMG_IND] = DMG_FLICKER_15;
            this->swork[GRANGA_SWK_22] = 30;
            this->swork[GRANGA_RIGHT_ARM_HP] -= this->damage;

            Corneria_801879F0(this, work[GRANGA_WORK_00] + RAND_FLOAT_CENTERED(60.0f),
                              work[GRANGA_WORK_01], work[GRANGA_WORK_02] + RAND_FLOAT_CENTERED(60.0f),
                              2.0f);
            Corneria_80187A38(this, work[GRANGA_WORK_00], work[GRANGA_WORK_01],
                              work[GRANGA_WORK_02], 0.1f, 20);

            if (this->swork[GRANGA_RIGHT_ARM_HP] <= 0) {
                this->swork[GRANGA_RIGHT_ARM_DMG_IND] = DMG_DESTROYED;
                this->info.hitbox[1 + 12] = 100000.0f;
                Corneria_8018798C(this, work[GRANGA_WORK_00], work[GRANGA_WORK_01],
                                  work[GRANGA_WORK_02], 7.0f);
            }
        } else if ((this->dmgPart == GRANGA_DMG_LEFT_LEG) || (this->dmgPart == GRANGA_DMG_RIGHT_LEG)) {
            AUDIO_PLAY_SFX(NA_SE_EN_DAMAGE_S, this->sfxSource, 4);
            this->swork[GRANGA_SWK_23] = 200;

            if (this->dmgPart == GRANGA_DMG_LEFT_LEG) {
                this->swork[GRANGA_LEFT_LEG_HP] -= this->damage;
                this->swork[GRANGA_LEFT_LEG_DMG_IND] = this->swork[GRANGA_LEFT_LEG_DMG_IND + 1] =
                    this->swork[GRANGA_LEFT_LEG_DMG_IND + 2] = DMG_FLICKER_5;
                this->swork[GRANGA_SWK_18] = 30;

                if (this->swork[GRANGA_LEFT_LEG_HP] <= 0) {
                    this->swork[GRANGA_LEFT_LEG_DMG_IND] = this->swork[GRANGA_LEFT_LEG_DMG_IND + 1] =
                        this->swork[GRANGA_LEFT_LEG_DMG_IND + 2] = DMG_DESTROYED;
                    this->info.hitbox[1 + 24] = 100000.0f;

                    for (i = 3; i < 6; i++) {
                        Boss_SpawnDebris(work[18 + i + 2], work[24 + i + 2],
                                         work[30 + i + 2], work[36 + i + 2],
                                         work[42 + i + 2], work[48 + i + 2], 0.0f, RAND_FLOAT(20.0f),
                                         0.0f, 5.5f, i + 28, RAND_INT(30.0f) + 60.0f);
                    }

                    if (this->state < GRANGA_FALL_TO_LEFT) {
                        this->state = GRANGA_FALL_TO_LEFT;
                        this->timer_050 = 60;
                    }
                }
            } else { // (this->dmgPart == GRANGA_DMG_RIGHT_LEG)
                this->swork[GRANGA_RIGHT_LEG_HP] -= this->damage;
                this->swork[GRANGA_RIGHT_LEG_DMG_IND] = this->swork[GRANGA_RIGHT_LEG_DMG_IND + 1] =
                    this->swork[GRANGA_RIGHT_LEG_DMG_IND + 2] = DMG_FLICKER_5;
                this->swork[GRANGA_SWK_19] = 30;

                if (this->swork[GRANGA_RIGHT_LEG_HP] <= 0) {
                    this->swork[GRANGA_RIGHT_LEG_DMG_IND] = this->swork[GRANGA_RIGHT_LEG_DMG_IND + 1] =
                        this->swork[GRANGA_RIGHT_LEG_DMG_IND + 2] = DMG_DESTROYED;
                    this->info.hitbox[1 + 30] = 100000.0f;

                    for (i = 0; i < 3; i++) {
                        Boss_SpawnDebris(work[18 + i + 2], work[24 + i + 2],
                                         work[30 + i + 2], work[36 + i + 2],
                                         work[42 + i + 2], work[48 + i + 2], 0.0f, RAND_FLOAT(20.0f),
                                         0.0f, 5.5f, i + 28, RAND_INT(30.0f) + 60.0f);
                    }

                    if (this->state < GRANGA_FALL_TO_LEFT) {
                        this->state = GRANGA_FALL_TO_RIGHT;
                        this->timer_050 = 60;
                    }
                }
            }

            if (this->timer_050 < 50) {
                this->timer_050 += 10;
            }

            if ((this->state != GRANGA_STATIONARY) && (this->state < GRANGA_FALL_TO_LEFT)) {
                this->fwork[GRANGA_FWK_14] = 0.0f;

                if (Rand_ZeroOne() < 0.5f) {
                    item = OBJ_ITEM_SILVER_RING;
                } else {
                    item = OBJ_ITEM_BOMB;
                }
                Corneria_Granga_SpawnItem(this, this->obj.pos.x, this->obj.pos.y + 100.0f, this->obj.pos.z, item);
            }

            if (this->state < GRANGA_FALL_TO_LEFT) {
                this->state = GRANGA_STATIONARY;

                switch (RAND_INT(5.0f)) {
                    case 0:
                        this->swork[GRANGA_NEXT_STATE] = GRANGA_BACKWARDS_LASER_PLASMA;
                        break;
                    case 1:
                        this->swork[GRANGA_NEXT_STATE] = GRANGA_FORWARD_LASER_PLASMA;
                        break;
                    case 2:
                    case 3:
                    case 4:
                        this->swork[GRANGA_NEXT_STATE] = GRANGA_FORWARD;
                        break;
                }
            }
        } else {
            Effect_SpawnTimedSfxAtPos(&this->obj.pos, NA_SE_EN_REFLECT);
        }
    }

    if (!(D_edisplay_801615D0.y < 0.0f)) {
        for (tree = &gSprites[0], i = 0; i < ARRAY_COUNT(gSprites); i++, tree++) {
            if ((tree->obj.status == OBJ_ACTIVE) && (tree->obj.id == OBJ_SPRITE_CO_TREE)) {
                if ((fabsf(tree->obj.pos.x - work[GRANGA_WORK_20]) < 90.0f) &&
                    (fabsf(tree->obj.pos.z - work[GRANGA_WORK_32]) < 90.0f)) {
                    tree->destroy = true;
                    break;
                } else if ((fabsf(tree->obj.pos.x - work[GRANGA_WORK_23]) < 90.0f) &&
                           (fabsf(tree->obj.pos.z - work[GRANGA_WORK_35]) < 90.0f)) {
                    tree->destroy = true;
                    break;
                }
            }
        }

        if ((this->swork[GRANGA_RIGHT_ARM_DMG_IND] == DMG_DESTROYED) && ((gGameFrameCount % 4) == 0)) {
            Effect386_Spawn1(work[GRANGA_WORK_03], work[GRANGA_WORK_04],
                             work[GRANGA_WORK_05], (work[GRANGA_WORK_03] - this->obj.pos.x) * 0.1f,
                             0.0f, (work[GRANGA_WORK_05] - this->obj.pos.z) * 0.1f, 1.5f, 5);
        }
        if ((this->swork[GRANGA_LEFT_ARM_DMG_IND] == DMG_DESTROYED) && ((gGameFrameCount % 4) == 0)) {
            Effect386_Spawn1(work[GRANGA_WORK_09], work[GRANGA_WORK_10],
                             work[GRANGA_WORK_11], (work[GRANGA_WORK_09] - this->obj.pos.x) * 0.1f,
                             0.0f, (work[GRANGA_WORK_11] - this->obj.pos.z) * 0.1f, 1.5f, 5);
        }
        if ((this->swork[GRANGA_GUN_DMG_IND] == DMG_DESTROYED) && ((gGameFrameCount % 4) == 0)) {
            Effect386_Spawn1(work[GRANGA_WORK_12], work[GRANGA_WORK_13],
                             work[GRANGA_WORK_14], 0.0f, 20.0f, 0.0f, 2.0f, 5);
        }
        if ((this->swork[GRANGA_RIGHT_LEG_DMG_IND] == DMG_DESTROYED) && ((gGameFrameCount % 4) == 0)) {
            Effect386_Spawn1(work[GRANGA_WORK_56], work[GRANGA_WORK_57],
                             work[GRANGA_WORK_58], 0.0f, 10.0f, 0.0f, 2.0f, 5);
        }
        if ((this->swork[GRANGA_LEFT_LEG_DMG_IND] == DMG_DESTROYED) && ((gGameFrameCount % 4) == 0)) {
            Effect386_Spawn1(work[GRANGA_WORK_59], work[GRANGA_WORK_60],
                             work[GRANGA_WORK_61], 0.0f, 10.0f, 0.0f, 2.0f, 5);
        }
    }
}

ObjectId Corneria_CoGranga_ChooseMissileTarget(CoGranga* this) {
    if (gCurrentLevel == LEVEL_BOLSE) return OBJ_ACTOR_MISSILE_SEEK_TEAM;
    this->swork[GRANGA_MISSILE_COUNT]++;
    /*
     *  Spawn up to 5 missiles that seek the teammates
     *  before spawning one for the player.
     */
    if (this->swork[GRANGA_MISSILE_COUNT] >= 5) {
        this->swork[GRANGA_MISSILE_COUNT] = 0;
        return OBJ_ACTOR_MISSILE_SEEK_PLAYER;
    } else if (ActorMissileSeek_ModeCheck(0) < 4) {
        return OBJ_ACTOR_MISSILE_SEEK_TEAM;
    } else {
        return 0;
    }
}

void Corneria_CoGranga_Attack(CoGranga* this) {
    f32* work = Corneria_GrangaWork(this);
    s32* frame = Corneria_GrangaFrame(this);
    Vec3f savedPlayerPos;
    ObjectId objId;

    // Granga won't attack for 500 frames.
    if ((*frame) < 500) {
        return;
    }

    if (gCurrentLevel == LEVEL_BOLSE) {
        const Vec3f muzzles[3] = {{190,350,210},{-190,350,210},{0,420,220}};
        const s32 slots[3] = {GRANGA_WORK_00,GRANGA_WORK_06,GRANGA_WORK_12};
        for (s32 i = 0; i < 3; i++) {
            Vec3f muzzle;
            Matrix_MultVec3fNoTranslate(gCalcMatrix,&muzzles[i],&muzzle);
            work[slots[i]]=this->obj.pos.x+muzzle.x;
            work[slots[i]+1]=this->obj.pos.y+muzzle.y;
            work[slots[i]+2]=this->obj.pos.z+muzzle.z;
        }
    }
    switch (this->swork[GRANGA_ATTACK_STATE]) {
        case GRANGA_ATTACK_IDLE:
            break;

        case GRANGA_ATTACK_MISSILES:
            objId = Corneria_CoGranga_ChooseMissileTarget(this);
            if (objId != 0) {
                if (this->swork[GRANGA_RIGHT_ARM_DMG_IND] != DMG_DESTROYED) {
                    Corneria_BossMissile_Spawn(work[GRANGA_WORK_00], work[GRANGA_WORK_01],
                                               work[GRANGA_WORK_02], 65.0f, 0.0f,
                                               work[GRANGA_WORK_16] + this->obj.rot.y, 0, 0, objId);
                }
                if (this->swork[GRANGA_LEFT_ARM_DMG_IND] != DMG_DESTROYED) {
                    Corneria_BossMissile_Spawn(work[GRANGA_WORK_06], work[GRANGA_WORK_07],
                                               work[GRANGA_WORK_08], 65.0f, 0.0f,
                                               work[GRANGA_WORK_16] + this->obj.rot.y, 0, 0, objId);
                }
            }
            this->swork[GRANGA_ATTACK_STATE] = GRANGA_ATTACK_IDLE;
            break;

        case GRANGA_ATTACK_LASERS:
            Corneria_CoGranga_ShootLaser(this, 40.0f, 228.0f, 212.0f);
            Corneria_CoGranga_ShootLaser(this, -40.0f, 228.0f, 212.0f);
            this->swork[GRANGA_ATTACK_STATE] = GRANGA_ATTACK_IDLE;
            break;

        case GRANGA_ATTACK_PLASMA:
            if (this->swork[GRANGA_GUN_DMG_IND] != DMG_DESTROYED) {
                savedPlayerPos.x = gPlayer[0].pos.x;
                savedPlayerPos.y = gPlayer[0].pos.y;
                savedPlayerPos.z = gPlayer[0].trueZpos;

                gPlayer[0].pos.x += RAND_FLOAT_CENTERED(300.0f);
                gPlayer[0].pos.y += RAND_FLOAT_CENTERED(300.0f);
                gPlayer[0].trueZpos += RAND_FLOAT_CENTERED(300.0f);

                Effect_EnemyLaser(OBJ_EFFECT_376, work[GRANGA_WORK_12], work[GRANGA_WORK_13],
                                  work[GRANGA_WORK_14], 60.0f);

                gPlayer[0].pos.x = savedPlayerPos.x;
                gPlayer[0].pos.y = savedPlayerPos.y;
                gPlayer[0].trueZpos = savedPlayerPos.z;
            }
            this->swork[GRANGA_ATTACK_STATE] = GRANGA_ATTACK_IDLE;
            break;
    }
}

void Corneria_CoGranga_DecideNextAction(CoGranga* this) {
    s32* frame = Corneria_GrangaFrame(this);
    if (this->timer_050 == 0) {
        this->state = GRANGA_STATIONARY;
        this->timer_050 = RAND_INT(20.0f) + 20;
        this->fwork[GRANGA_FWK_14] = 0.0f;

        switch (RAND_INT(8.0f)) {
            case 0:
            case 1:
                this->swork[GRANGA_NEXT_STATE] = GRANGA_FORWARD_MISSILE;
                break;

            case 2:
            case 3:
                this->swork[GRANGA_NEXT_STATE] = GRANGA_BACKWARDS_LASER_PLASMA;
                break;

            case 4:
                if (D_edisplay_801615D0.y < 0.0f) {
                    this->swork[GRANGA_NEXT_STATE] = GRANGA_FORWARD;
                } else {
                    this->swork[GRANGA_NEXT_STATE] = GRANGA_FORWARD_LASER_PLASMA;
                }
                break;

            case 5:
            case 6:
            case 7:
                this->swork[GRANGA_NEXT_STATE] = GRANGA_FORWARD;
                break;
        }

        if (((*frame) > 1000) && (Rand_ZeroOne() < 0.3f)) {
            if (Rand_ZeroOne() < 0.5f) {
                if (gCurrentLevel != LEVEL_BOLSE) AllRange_PlayMessage(gMsg_ID_2263, RCID_BOSS_CORNERIA);
            } else {
                if (gCurrentLevel != LEVEL_BOLSE) AllRange_PlayMessage(gMsg_ID_2265, RCID_BOSS_CORNERIA);
            }
        }
    }

    if (((*frame) > 800) && (((*frame) % 512) == 0)) {
        if (gCoUturnCount < 2) {
            if (gCurrentLevel != LEVEL_BOLSE) Radio_PlayMessage(gMsg_ID_20237, RCID_PEPPY);
        } else if (D_edisplay_801615D0.z > 0.0f) {
            if (gCurrentLevel != LEVEL_BOLSE) Radio_PlayMessage(gMsg_ID_2233, RCID_FALCO);
        } else {
            if (gCurrentLevel != LEVEL_BOLSE) Radio_PlayMessage(gMsg_ID_2282, RCID_PEPPY);
        }
    }
}

void Corneria_80188C7C(CoGranga* this) {
    f32* work = Corneria_GrangaWork(this);
    if (this->work_044 == 0) {
        this->work_044++;
        this->fwork[GRANGA_FWK_12] *= -0.2f;
        AUDIO_PLAY_SFX(NA_SE_OB_METAL_BOUND_L, this->sfxSource, 4);
        func_enmy_80062B60(work[GRANGA_WORK_56], work[GRANGA_WORK_58], 0, 30.0f);
        this->swork[GRANGA_SWK_18] = 13;
        this->swork[GRANGA_SWK_19] = 15;
        this->swork[GRANGA_SWK_21] = 10;
        this->swork[GRANGA_SWK_22] = 12;
        this->swork[GRANGA_SWK_20] = 17;
        gCameraShake = 20;
    } else {
        this->fwork[GRANGA_FWK_12] = 0.0f;
    }
}

void Corneria_CoGranga_1UpCheck(CoGranga* this) {
    static s32 sCo1UpHitTimer = 0;
    s32 i;
    Vec3f src;
    Vec3f dest;
    TeamId teamId;

    if (!this->swork[GRANGA_1UP_CHECK]) {
        if (gPlayer[0].hitTimer != 0) {
            sCo1UpHitTimer = 80;
        }

        if (sCo1UpHitTimer != 0) {
            sCo1UpHitTimer--;
        } else if ((gPlayer[0].pos.y < 200.0f) && (this->state < GRANGA_FALL_TO_LEFT) &&
                   (fabsf(this->obj.pos.x - gPlayer[0].pos.x) < 200.0f) &&
                   (fabsf(this->obj.pos.z - gPlayer[0].trueZpos) < 200.0f) && (gPlayer[0].aerobaticPitch > 180.0f)) {
            this->swork[GRANGA_1UP_CHECK]++;
            sCo1UpHitTimer = 20;

            AUDIO_PLAY_SFX(NA_SE_RING_PASS, gDefaultSfxSource, 4);

            if ((gTeamShields[TEAM_ID_FALCO] > 0) || (gTeamShields[TEAM_ID_SLIPPY] > 0) ||
                (gTeamShields[TEAM_ID_PEPPY] > 0)) {
                if (0) {};

                do {
                    teamId = RAND_INT(2.9f) + 1;
                } while (gTeamShields[teamId] <= 0);

                switch (teamId) {
                    case TEAM_ID_FALCO:
                        if (gCurrentLevel != LEVEL_BOLSE) Radio_PlayMessage(gMsg_ID_7100, RCID_FALCO);
                        break;
                    case TEAM_ID_SLIPPY:
                        if (gCurrentLevel != LEVEL_BOLSE) Radio_PlayMessage(gMsg_ID_15252, RCID_SLIPPY);
                        break;
                    case TEAM_ID_PEPPY:
                        if (gCurrentLevel != LEVEL_BOLSE) Radio_PlayMessage(gMsg_ID_17160, RCID_PEPPY);
                        break;
                }
            }

            Matrix_RotateY(gCalcMatrix, (gPlayer[0].yRot_114 + gPlayer[0].rot.y) * M_DTOR, MTXF_NEW);

            src.x = 0.0f;
            src.y = 0.0f;
            src.z = -2500.0f;

            Matrix_MultVec3fNoTranslate(gCalcMatrix, &src, &dest);

            for (i = 0; i < ARRAY_COUNT(gItems); i++) {
                if (gItems[i].obj.status == OBJ_FREE) {
                    Item_Initialize(&gItems[i]);

                    gItems[i].obj.status = OBJ_INIT;
                    gItems[i].obj.id = OBJ_ITEM_1UP;
                    gItems[i].obj.pos.x = gPlayer[0].pos.x + dest.x;
                    gItems[i].obj.pos.y = gPlayer[0].pos.y + 100.0f;
                    gItems[i].obj.pos.z = gPlayer[0].trueZpos + dest.z;
                    gItems[i].timer_4A = 8;

                    CALL_CANCELLABLE_EVENT(ItemDropEvent, &gItems[i]) {
                        Object_SetInfo(&gItems[i].info, gItems[i].obj.id);
                        Effect_Effect384_Spawn(gItems[i].obj.pos.x, gItems[i].obj.pos.y, gItems[i].obj.pos.z, 5.0f, 0);
                    }
                    break;
                }
            }
        }
    }
}

void Corneria_CoGranga_Update(CoGranga* this) {
    f32* work = Corneria_GrangaWork(this);
    s32* frame = Corneria_GrangaFrame(this);
    Vec3f sp21C = { 0.0f, 0.0f, 0.0f };
    s32 sp218;
    f32 sp214;
    f32 sp210;
    f32 sp20C;
    s32 var_v0;
    f32 sp204;
    f32 sp200;
    f32 sp1FC;
    f32 sp1F8;
    Vec3f sp1EC = { 0.0f, 0.0f, 5.0f };
    Vec3f frameTable[30];
    Vec3f sp78 = { 0.0f, 0.0f, 40.0f };
    Vec3f sp6C = { 0.0f, 0.0f, -30.0f };
    f32 sp5C;

    if (gPlayer[0].state != PLAYERSTATE_START_360) {
        if (!this->swork[GRANGA_INIT]) {
            this->swork[GRANGA_INIT]++;

            gBossActive = 2;

            this->drawShadow = true;

            this->swork[GRANGA_LEFT_LEG_HP] = 150;
            this->swork[GRANGA_RIGHT_LEG_HP] = 150;
            this->swork[GRANGA_LEFT_ARM_HP] = 40;
            this->swork[GRANGA_RIGHT_ARM_HP] = 40;
            this->swork[GRANGA_PLASMA_GUN_HP] = 40;
            this->swork[GRANGA_BACKPACK_HP] = 130;

            this->info.hitbox[1 + 0] = -241.0f * (gCurrentLevel == LEVEL_BOLSE ? BOLSE_STATION_ROBOT_SCALE : 1.0f);
            this->info.hitbox[1 + 6] = 0.0f;
            this->info.hitbox[1 + 12] = 0.0f;
            this->info.hitbox[1 + 18] = 0.0f;
            this->info.hitbox[1 + 24] = 0.0f;
            this->info.hitbox[1 + 30] = 0.0f;

            this->timer_052 = 100;
            this->state = GRANGA_STATIONARY;
            this->swork[GRANGA_NEXT_STATE] = GRANGA_FORWARD_MISSILE;

            work[GRANGA_WORK_66] = 0.0f;
            work[GRANGA_WORK_67] = 10000.0f;

            this->timer_050 = 30;

            Animation_GetFrameData(&aCoGrangaStationaryAnim, 0, this->vwork);

            (*frame) = 0;
        }
        (*frame)++;

        gRadarMarks[gCurrentLevel == LEVEL_BOLSE ? 59 + this->index : 59].enabled = true;
        gRadarMarks[gCurrentLevel == LEVEL_BOLSE ? 59 + this->index : 59].type = 102;
        gRadarMarks[gCurrentLevel == LEVEL_BOLSE ? 59 + this->index : 59].pos.x = this->obj.pos.x;
        gRadarMarks[gCurrentLevel == LEVEL_BOLSE ? 59 + this->index : 59].pos.y = this->obj.pos.y;
        gRadarMarks[gCurrentLevel == LEVEL_BOLSE ? 59 + this->index : 59].pos.z = this->obj.pos.z;
        gRadarMarks[gCurrentLevel == LEVEL_BOLSE ? 59 + this->index : 59].yRot = this->obj.rot.y + 180.0f;

        if (gCurrentLevel != LEVEL_BOLSE) Corneria_CoGranga_1UpCheck(this);

        if (D_edisplay_801615D0.z > 0.0f) {
            if (D_edisplay_801615D0.x > 0.0f) {
                gPlayer[0].flags_228 = PFLAG_228_4;
            } else {
                gPlayer[0].flags_228 = PFLAG_228_5;
            }
        }

        switch ((*frame)) {
            case 20:
                if (gCurrentLevel != LEVEL_BOLSE) Radio_PlayMessage(gMsg_ID_2240, RCID_BOSS_CORNERIA);
                break;
            case 160:
                if (gCurrentLevel != LEVEL_BOLSE) Radio_PlayMessage(gMsg_ID_2250, RCID_BOSS_CORNERIA);
                break;
            case 330:
                if (gCurrentLevel != LEVEL_BOLSE) Radio_PlayMessage(gMsg_ID_2225, RCID_SLIPPY);
                break;
            case 486:
                gShowBossHealth = gCurrentLevel != LEVEL_BOLSE;
                break;
            case 500:
                if (gCurrentLevel != LEVEL_BOLSE) Radio_PlayMessage(gMsg_ID_2260, RCID_BOSS_CORNERIA);
                break;
            case 900:
                if (gCurrentLevel != LEVEL_BOLSE) Radio_PlayMessage(gMsg_ID_2230, RCID_PEPPY);
                break;
            case 3840:
                if (this->state < GRANGA_FALL_TO_LEFT) {
                    if (gCurrentLevel != LEVEL_BOLSE) Radio_PlayMessage(gMsg_ID_2230, RCID_PEPPY);
                }
                break;
        }

        if ((*frame) >= 487) {
            gBossHealthBar = this->swork[GRANGA_BACKPACK_HP] * 2;
        }

        for (sp218 = GRANGA_SWK_0; sp218 <= GRANGA_SWK_23; sp218++) {
            if ((this->swork[sp218] != 0) && (this->swork[sp218] < DMG_DESTROYED)) {
                this->swork[sp218]--;
            }
        }

        Corneria_CoGranga_HandleDamage(this);

        this->fwork[GRANGA_FWK_00] =
            SIN_DEG(this->swork[GRANGA_SWK_18] * 50.0f) * Corneria_80187A88(this->swork[GRANGA_SWK_18]);
        this->fwork[GRANGA_FWK_01] =
            SIN_DEG(this->swork[GRANGA_SWK_19] * 50.0f) * Corneria_80187A88(this->swork[GRANGA_SWK_19]);
        this->fwork[GRANGA_FWK_02] =
            SIN_DEG(this->swork[GRANGA_SWK_20] * 50.0f) * Corneria_80187A88(this->swork[GRANGA_SWK_20]);
        this->fwork[GRANGA_FWK_03] =
            SIN_DEG(this->swork[GRANGA_SWK_21] * 50.0f) * Corneria_80187A88(this->swork[GRANGA_SWK_21]);
        this->fwork[GRANGA_FWK_04] =
            SIN_DEG(this->swork[GRANGA_SWK_22] * 50.0f) * Corneria_80187A88(this->swork[GRANGA_SWK_22]);

        if (this->state < GRANGA_FALL_TO_LEFT) {
            sp5C = SIN_DEG(this->swork[GRANGA_SWK_23] * 12.0f) * Corneria_80187A88(this->swork[GRANGA_SWK_23]) * 0.3f;
            Math_SmoothStepToF(&this->obj.rot.z, sp5C, 0.2f, 100.0f, 0.001f);
        }

        f32 floor = gCurrentLevel == LEVEL_BOLSE ? BOLSE_STATION_ROBOT_FLOOR : 10.0f;
        if (gCurrentLevel != LEVEL_BOLSE && this->obj.pos.y <= floor) this->obj.pos.y = floor;

        sp214 = work[GRANGA_TARGET_X] - this->obj.pos.x;
        sp210 = work[GRANGA_TARGET_Y] - (this->obj.pos.y + 300.0f);
        sp20C = work[GRANGA_TARGET_Z] - this->obj.pos.z;
        if (gCurrentLevel == LEVEL_BOLSE) {
            f32 angle = Math_RadToDeg(atan2f(this->obj.pos.x,-this->obj.pos.y));
            f32 dx = work[GRANGA_TARGET_X]-this->obj.pos.x;
            f32 dy = work[GRANGA_TARGET_Y]-this->obj.pos.y;
            sp214 = dx*COS_DEG(angle)+dy*SIN_DEG(angle);
            sp210 = -dx*SIN_DEG(angle)+dy*COS_DEG(angle)-300;
        }

        sp1FC = Math_RadToDeg(Math_Atan2F(sp214, sp20C));
        sp204 = sqrtf(SQ(sp214) + SQ(sp20C));
        sp200 = Math_RadToDeg(-Math_Atan2F(sp210, sp204));

        if ((sp200 > 50.0f) && (sp200 < 180.0f)) {
            sp200 = 50.0f;
        }
        if ((sp200 < 310.0f) && (sp200 > 180.0f)) {
            sp200 = 310.0f;
        }

        sp1FC -= this->obj.rot.y;
        if (sp1FC > 360.0f) {
            sp1FC -= 360.0f;
        }
        if (sp1FC < 0.0f) {
            sp1FC += 360.0f;
        }
        if ((sp1FC > 50.0f) && (sp1FC < 180.0f)) {
            sp1FC = 50.0f;
        }
        if ((sp1FC < 310.0f) && (sp1FC > 180.0f)) {
            sp1FC = 310.0f;
        }

        Math_SmoothStepToAngle(&work[GRANGA_WORK_16], sp1FC, 0.1f, 3.0f, 0.0f);
        Math_SmoothStepToAngle(&work[GRANGA_WORK_15], sp200, 0.1f, 3.0f, 0.0f);

        if (this->state != GRANGA_STATIONARY) {
            sp1F8 = Math_RadToDeg(Math_Atan2F(work[GRANGA_WORK_66] - this->obj.pos.x,
                                              work[GRANGA_WORK_67] - this->obj.pos.z));
            if (gCurrentLevel == LEVEL_BOLSE) sp1F8 = Bolse_StationRobotHeading(this);
            Math_SmoothStepToAngle(&this->obj.rot.y, sp1F8, 0.1f, 3.0f, 0.0f);
        }

        Matrix_RotateY(gCalcMatrix, this->obj.rot.y * M_DTOR, MTXF_NEW);

        switch (this->state) {
            case GRANGA_STATIONARY:
                this->animFrame = 0;
                work[GRANGA_TARGET_X] = gPlayer[0].pos.x;
                work[GRANGA_TARGET_Y] = gPlayer[0].pos.y;
                work[GRANGA_TARGET_Z] = gPlayer[0].trueZpos;

                if (this->timer_050 == 0) {
                    switch (this->swork[GRANGA_NEXT_STATE]) {
                        case GRANGA_FORWARD_MISSILE:
                            this->state = GRANGA_FORWARD_MISSILE;
                            this->timer_050 = RAND_INT(50.0f) + 50;
                            this->fwork[GRANGA_FWK_14] = 0.0f;
                            break;

                        case GRANGA_BACKWARDS_LASER_PLASMA:
                            this->state = GRANGA_BACKWARDS_LASER_PLASMA;
                            this->timer_050 = RAND_INT(100.0f) + 150;
                            this->timer_052 = 40;
                            this->timer_054 = 40;
                            this->fwork[GRANGA_FWK_14] = 0.07f;
                            break;

                        case GRANGA_FORWARD:
                            this->state = GRANGA_FORWARD;
                            this->timer_050 = RAND_INT(70.0f) + 100;
                            this->fwork[GRANGA_FWK_14] = 0.1f;
                            if (gCurrentLevel == LEVEL_BOLSE) {
                                f32 center = this->index == 0 ? BOLSE_STATION_ROBOT_FIRST_Z : BOLSE_STATION_ROBOT_SECOND_Z;
                                work[GRANGA_WORK_66] = RAND_FLOAT_CENTERED(1600.0f);
                                work[GRANGA_WORK_67] = center + RAND_FLOAT_CENTERED(1400.0f);
                            } else {
                                work[GRANGA_WORK_66] = RAND_FLOAT_CENTERED(6000.0f);
                                work[GRANGA_WORK_67] = RAND_FLOAT_CENTERED(6000.0f);
                            }
                            this->fwork[GRANGA_FWK_14] = 0.07f;
                            break;

                        case GRANGA_FORWARD_LASER_PLASMA:
                            this->state = GRANGA_FORWARD_LASER_PLASMA;
                            this->timer_050 = RAND_INT(100.0f) + 150;
                            this->fwork[GRANGA_FWK_14] = 0.07f;
                            break;
                    }
                }

                Animation_GetFrameData(&aCoGrangaStationaryAnim, this->animFrame, frameTable);

                if (this->timer_052 == 0) {
                    this->timer_052 = 150;
                    this->swork[GRANGA_ATTACK_STATE] = GRANGA_ATTACK_MISSILES;
                }
                break;

            case GRANGA_FORWARD_MISSILE:
                work[GRANGA_TARGET_X] = work[GRANGA_WORK_66] = gPlayer[0].pos.x;
                work[GRANGA_TARGET_Y] = gPlayer[0].pos.y;
                work[GRANGA_TARGET_Z] = work[GRANGA_WORK_67] = gPlayer[0].trueZpos;

                this->animFrame += 2;
                if (this->animFrame >= Animation_GetFrameCount(&aCoGrangaWalkingAnim)) {
                    this->animFrame = 0;
                }

                Animation_GetFrameData(&aCoGrangaWalkingAnim, this->animFrame, frameTable);
                Matrix_MultVec3fNoTranslate(gCalcMatrix, &sp1EC, &sp21C);

                if (this->timer_052 == 0) {
                    this->timer_052 = 150;
                    this->swork[GRANGA_ATTACK_STATE] = GRANGA_ATTACK_MISSILES;
                }

                Corneria_CoGranga_DecideNextAction(this);
                break;

            case GRANGA_BACKWARDS_LASER_PLASMA:
                work[GRANGA_TARGET_X] = work[GRANGA_WORK_66] = gPlayer[0].pos.x;
                work[GRANGA_TARGET_Y] = gPlayer[0].pos.y;
                work[GRANGA_TARGET_Z] = work[GRANGA_WORK_67] = gPlayer[0].trueZpos;

                this->animFrame -= 4;
                if (this->animFrame < 0) {
                    this->animFrame = 100;
                }

                Animation_GetFrameData(&aCoGrangaWalkingAnim, this->animFrame, frameTable);
                Matrix_MultVec3fNoTranslate(gCalcMatrix, &sp6C, &sp21C);

                if (this->timer_052 == 0) {
                    this->timer_052 = 30;
                    this->swork[GRANGA_ATTACK_STATE] = GRANGA_ATTACK_LASERS;
                }
                if (this->timer_054 == 0) {
                    this->timer_054 = 9;
                    this->swork[GRANGA_ATTACK_STATE] = GRANGA_ATTACK_PLASMA;
                }

                Corneria_CoGranga_DecideNextAction(this);
                break;

            case GRANGA_FORWARD_LASER_PLASMA:
                work[GRANGA_TARGET_X] = work[GRANGA_WORK_66] = gPlayer[0].pos.x;
                work[GRANGA_TARGET_Y] = gPlayer[0].pos.y;
                work[GRANGA_TARGET_Z] = work[GRANGA_WORK_67] = gPlayer[0].trueZpos;

                this->animFrame += 4;
                if (this->animFrame > 100) {
                    this->animFrame = 0;
                }

                Animation_GetFrameData(&aCoGrangaWalkingAnim, this->animFrame, frameTable);
                Matrix_MultVec3fNoTranslate(gCalcMatrix, &sp78, &sp21C);

                if (this->timer_052 == 0) {
                    this->timer_052 = 30;
                    this->swork[GRANGA_ATTACK_STATE] = GRANGA_ATTACK_LASERS;
                }
                if (this->timer_054 == 0) {
                    this->timer_054 = 9;
                    this->swork[GRANGA_ATTACK_STATE] = GRANGA_ATTACK_PLASMA;
                }

                Corneria_CoGranga_DecideNextAction(this);
                break;

            case GRANGA_FORWARD:
                work[GRANGA_TARGET_X] = gPlayer[0].pos.x;
                work[GRANGA_TARGET_Y] = gPlayer[0].pos.y;
                work[GRANGA_TARGET_Z] = gPlayer[0].trueZpos;

                this->animFrame += 4;
                if (this->animFrame > 100) {
                    this->animFrame = 0;
                }

                Animation_GetFrameData(&aCoGrangaWalkingAnim, this->animFrame, frameTable);
                Matrix_MultVec3fNoTranslate(gCalcMatrix, &sp78, &sp21C);

                Corneria_CoGranga_DecideNextAction(this);
                break;

            case GRANGA_FALL_TO_LEFT:
            case GRANGA_FALL_TO_RIGHT:
                this->drawShadow = false;
                gGroundClipMode = 1;

                if ((gGameFrameCount % 8) == 0) {
                    work[GRANGA_TARGET_X] = gPlayer[0].pos.x + RAND_FLOAT_CENTERED(2000.0f);
                    work[GRANGA_TARGET_Y] = gPlayer[0].pos.y;
                    work[GRANGA_TARGET_Z] = gPlayer[0].trueZpos + RAND_FLOAT_CENTERED(2000.0f);
                }

                this->fwork[GRANGA_FWK_12] += 0.05f;

                if (this->state == GRANGA_FALL_TO_RIGHT) {
                    this->obj.rot.z += this->fwork[GRANGA_FWK_12];
                    if (this->obj.rot.z > 60.0f) {
                        this->obj.rot.z = 60.0f;
                        Corneria_80188C7C(this);

                        if ((gGameFrameCount % 512U) == 0) {
                            if (gCurrentLevel != LEVEL_BOLSE) Radio_PlayMessage(gMsg_ID_2275, RCID_BOSS_CORNERIA);
                        }

                        if ((gGameFrameCount % 512U) == 256) {
                            if (gCurrentLevel != LEVEL_BOLSE) Radio_PlayMessage(gMsg_ID_2220, RCID_BOSS_CORNERIA);
                        }
                    }
                    this->obj.rot.x = this->obj.rot.z;
                } else { // (this->state == GRANGA_FALL_TO_LEFT)
                    this->obj.rot.z -= this->fwork[GRANGA_FWK_12];
                    if (this->obj.rot.z < -60.0f) {
                        this->obj.rot.z = -60.0f;
                        Corneria_80188C7C(this);

                        if ((gGameFrameCount % 512U) == 0) {
                            if (gCurrentLevel != LEVEL_BOLSE) Radio_PlayMessage(gMsg_ID_2275, RCID_BOSS_CORNERIA);
                        }
                        if ((gGameFrameCount % 512U) == 256) {
                            if (gCurrentLevel != LEVEL_BOLSE) Radio_PlayMessage(gMsg_ID_2220, RCID_BOSS_CORNERIA);
                        }
                    }
                    this->obj.rot.x = -this->obj.rot.z;
                }

                if (this->timer_050 == 0) {
                    ObjectId objId;

                    this->timer_050 = 60;

                    objId = Corneria_CoGranga_ChooseMissileTarget(this);
                    if (objId != 0) {
                        Corneria_BossMissile_Spawn(work[GRANGA_WORK_62], work[GRANGA_WORK_63],
                                                   work[GRANGA_WORK_64], 65.0f, 270.0f, 0.0f, 0, 0, objId);
                    }
                }

                this->yOffset = SIN_DEG(this->obj.rot.z) * 30.0f;

                if ((gGameFrameCount % 16) == 0) {
                    this->animFrame = RAND_INT(100.0f);
                }

                Animation_GetFrameData(&aCoGrangaWalkingAnim, this->animFrame, frameTable);
                this->fwork[GRANGA_FWK_14] = 0.03f;
                break;

            case GRANGA_EXPLODE:
                if (this->swork[GRANGA_SWK_32]) {
                    this->fwork[GRANGA_FWK_12] += 0.05f;
                    this->obj.rot.x += this->fwork[GRANGA_FWK_12];
                    if (this->obj.rot.x > 60.0f) {
                        this->obj.rot.x = 60.0f;
                        Corneria_80188C7C(this);
                    }
                }

                this->swork[GRANGA_LEFT_LEG_HP] = this->swork[GRANGA_RIGHT_LEG_HP] = this->swork[GRANGA_LEFT_ARM_HP] =
                    this->swork[GRANGA_RIGHT_ARM_HP] = this->swork[GRANGA_PLASMA_GUN_HP] = 0;

                if (this->timer_050 == 12) {
                    Object_Kill(&gEffects[0].obj, gEffects[0].sfxSource);
                    func_effect_8007D0E0(work[GRANGA_WORK_62], work[GRANGA_WORK_63] - 100.0f,
                                         work[GRANGA_WORK_64], 25.0f);
                }
                if (this->timer_050 == 10) {
                    for (sp218 = 0; sp218 < 50; sp218++) {
                        if (gEffects[sp218].obj.status != OBJ_FREE) {
                            Object_Kill(&gEffects[sp218].obj, gEffects[sp218].sfxSource);
                        }
                    }

                    Effect_Effect383_Spawn(work[GRANGA_WORK_62], work[GRANGA_WORK_63] - 100.0f,
                                           work[GRANGA_WORK_64], 40.0f);
                    func_effect_8007D0E0(work[GRANGA_WORK_62], work[GRANGA_WORK_63] - 100.0f,
                                         work[GRANGA_WORK_64], 30.0f);
                    func_enmy_80062B60(work[GRANGA_WORK_62], work[64], 0, 120.0f);

                    gCameraShake = 25;
                    gShowBossHealth = false;

                    for (sp218 = 0; sp218 < 100; sp218++) {
                        func_effect_80079618(work[GRANGA_WORK_62] + RAND_FLOAT_CENTERED(600.0f),
                                             (work[GRANGA_WORK_63] + RAND_FLOAT_CENTERED(500.0f)) - 100.0f,
                                             work[GRANGA_WORK_64] + RAND_FLOAT_CENTERED(600.0f), 2.0f);
                    }
                }

                if (this->timer_050 < 50) {
                    this->dmgPart = this->timer_050 % 8U;

                    switch (this->dmgPart) {
                        case GRANGA_DMG_LEFT_ARM:
                            if (this->swork[GRANGA_LEFT_ARM_DMG_IND] != DMG_DESTROYED) {
                                this->dmgType = DMG_BEAM;
                            }
                            break;

                        case GRANGA_DMG_RIGHT_ARM:
                            if (this->swork[GRANGA_RIGHT_ARM_DMG_IND] != DMG_DESTROYED) {
                                this->dmgType = DMG_BEAM;
                            }
                        case GRANGA_DMG_GUN:
                            if (this->swork[GRANGA_GUN_DMG_IND] != DMG_DESTROYED) {
                                this->dmgType = DMG_BEAM;
                            }
                            break;

                        case GRANGA_DMG_LEFT_LEG:
                            if (this->swork[GRANGA_LEFT_LEG_DMG_IND] != DMG_DESTROYED) {
                                this->dmgType = DMG_BEAM;
                            }
                        case GRANGA_DMG_RIGHT_LEG:
                            if (this->swork[GRANGA_RIGHT_LEG_DMG_IND] != DMG_DESTROYED) {
                                this->dmgType = DMG_BEAM;
                            }
                            break;
                    }
                }

                if (this->timer_050 == 0) {
                    Object_Kill(&this->obj, this->sfxSource);
                }
                Animation_GetFrameData(&aCoGrangaWalkingAnim, 0, frameTable);
                break;

            default:
                Animation_GetFrameData(&aCoGrangaStationaryAnim, this->animFrame, frameTable);
                break;
        }

        Math_SmoothStepToF(&this->vel.x, sp21C.x, 0.3f, 5.0f, 0.0f);
        Math_SmoothStepToF(&this->vel.z, sp21C.z, 0.3f, 5.0f, 0.0f);

        if (gCurrentLevel != LEVEL_BOLSE) Corneria_CoGranga_Attack(this);

        Math_SmoothStepToVec3fArray(frameTable, this->vwork, 1, 19, this->fwork[GRANGA_FWK_14], 100.0f, 0.0f);
        Math_SmoothStepToF(&this->fwork[GRANGA_FWK_14], 1.0f, 1.0f, 0.01f, 0.0f);

        if (this->state < GRANGA_FALL_TO_LEFT) {
            if (gCurrentLevel != LEVEL_BOLSE &&
                ((fabsf(this->obj.pos.x) > 4000.0f) || (fabsf(this->obj.pos.z) > 4000.0f)) &&
                (this->state != GRANGA_FORWARD)) {
                this->state = GRANGA_FORWARD;
                this->timer_050 = 150;
                work[GRANGA_WORK_66] = 0.0f;
                work[GRANGA_WORK_67] = 0.0f;
                this->swork[GRANGA_NEXT_STATE] = GRANGA_STATIONARY;
            }

            if ((this->state != GRANGA_STATIONARY) && ((this->animFrame == 0) || (this->animFrame == 52))) {
                AUDIO_PLAY_SFX(NA_SE_EN_HEAVY_WALK, this->sfxSource, 4);
            }

            if (gPlayer[0].somersault && (this->state != GRANGA_STATIONARY)) {
                this->state = GRANGA_STATIONARY;
                this->swork[GRANGA_NEXT_STATE] = GRANGA_FORWARD_MISSILE;
                this->timer_050 = 100;
                this->fwork[GRANGA_FWK_14] = 0.0f;
            }
        }
    }
}

bool Corneria_CoGranga_OverrideLimbDraw(s32 limbIndex, Gfx** dList, Vec3f* pos, Vec3f* rot, void* data) {
    f32* work = Corneria_GrangaWork((CoGranga*) data);
    CoGranga* boss = (CoGranga*) data;

    if (boss->swork[limbIndex] == DMG_DESTROYED) {
        *dList = NULL;
    }

    RCP_SetupDL_29(gFogRed, gFogGreen, gFogBlue, gFogAlpha, gFogNear, 1001);

    switch (limbIndex) {
        case 6:
            rot->x += boss->fwork[GRANGA_FWK_01];
            rot->y += boss->fwork[GRANGA_FWK_01];
            rot->y -= boss->fwork[GRANGA_FWK_13] * 0.6f;
            break;

        case 5:
            rot->x -= boss->fwork[GRANGA_FWK_01];
            rot->y -= boss->fwork[GRANGA_FWK_01];
            rot->z += boss->fwork[GRANGA_FWK_01];
            break;

        case 4:
            rot->x += boss->fwork[GRANGA_FWK_01];
            rot->y += boss->fwork[GRANGA_FWK_01];
            rot->z -= boss->fwork[GRANGA_FWK_01];
            break;

        case 9:
            rot->x -= boss->fwork[GRANGA_FWK_00];
            rot->y -= boss->fwork[GRANGA_FWK_00];
            rot->y += boss->fwork[GRANGA_FWK_13];
            break;

        case 8:
            rot->x += boss->fwork[GRANGA_FWK_00];
            rot->y += boss->fwork[GRANGA_FWK_00];
            rot->z -= boss->fwork[GRANGA_FWK_00];
            break;

        case 7:
            rot->x -= boss->fwork[GRANGA_FWK_00];
            rot->y -= boss->fwork[GRANGA_FWK_00];
            rot->z += boss->fwork[GRANGA_FWK_00];
            break;

        case 3:
            rot->x += boss->fwork[GRANGA_FWK_02];
            rot->y += boss->fwork[GRANGA_FWK_02];
            rot->z += work[GRANGA_WORK_15];
            break;

        case 1:
            rot->x += boss->fwork[GRANGA_FWK_04] - work[GRANGA_WORK_15];
            rot->y += boss->fwork[GRANGA_FWK_04];
            break;

        case 2:
            rot->x += boss->fwork[GRANGA_FWK_03] + work[GRANGA_WORK_15];
            rot->y += boss->fwork[GRANGA_FWK_03];
            break;

        case 16:
            rot->x += work[GRANGA_WORK_16];
            break;
    }

    // Damage indicator
    if (((boss->swork[limbIndex] % 2) != 0) || ((boss->timer_05C % 2) != 0)) {
        RCP_SetupDL_64();
        gDPSetPrimColor(gMasterDisp++, 0x00, 0x00, 64, 64, 255, 255);
    }
    if (gCurrentLevel == LEVEL_BOLSE) {
        gDPSetCycleType(gMasterDisp++, G_CYC_2CYCLE);
        gDPSetCombineMode(gMasterDisp++, G_CC_MODULATEIA, G_CC_MODULATEIA_PRIM2);
        if (boss->index == 0) {
            gDPSetPrimColor(gMasterDisp++, 0, 0, 255, 85, 160, 255);
        } else {
            gDPSetPrimColor(gMasterDisp++, 0, 0, 65, 145, 255, 255);
        }
    }
    return false;
}

void Corneria_CoGranga_PostLimbDraw(s32 limbIndex, Vec3f* rot, void* data) {
    f32* work = Corneria_GrangaWork((CoGranga*) data);
    s32 pad;
    Vec3f sp80 = { 0.0f, 0.0f, 0.0f };
    Vec3f sp74;
    Vec3f sp68 = { 75.0f, 0.0f, 0.0f };
    Vec3f sp5C = { 190.0f, 0.0f, 0.0f };
    Vec3f sp50 = { 96.0f, 34.0f, 0.0f };
    Vec3f sp44 = { 70.0f, 170.0f, 11.0f };
    Vec3f sp38 = { 70.0f, -170.0f, 11.0f };
    Vec3f sp2C = { 64.0f, 0.0f, -236.0f };

    if (gCurrentLevel == LEVEL_BOLSE && limbIndex == 16 && ((CoGranga*) data)->swork[16] != DMG_DESTROYED) {
        Corneria_GrangaDrawMonsterEye(((CoGranga*) data)->index);
    }

    if ((limbIndex >= 4) && (limbIndex < 10)) {
        Matrix_MultVec3f(gCalcMatrix, &sp80, &sp74);

        work[limbIndex + 16] = sp74.x;
        work[limbIndex + 22] = sp74.y;
        work[limbIndex + 28] = sp74.z;

        Matrix_GetYRPAngles(gCalcMatrix, &sp74);

        work[limbIndex + 34] = sp74.x;
        work[limbIndex + 40] = sp74.y;
        work[limbIndex + 46] = sp74.z;
    }

    switch (limbIndex) {
        case 1:
            Matrix_MultVec3f(gCalcMatrix, &sp68, &sp74);
            work[GRANGA_WORK_03] = sp74.x;
            work[GRANGA_WORK_04] = sp74.y;
            work[GRANGA_WORK_05] = sp74.z;
            Matrix_MultVec3f(gCalcMatrix, &sp5C, &sp74);
            work[GRANGA_WORK_00] = sp74.x;
            work[GRANGA_WORK_01] = sp74.y;
            work[GRANGA_WORK_02] = sp74.z;
            break;

        case 2:
            Matrix_MultVec3f(gCalcMatrix, &sp68, &sp74);
            work[GRANGA_WORK_09] = sp74.x;
            work[GRANGA_WORK_10] = sp74.y;
            work[GRANGA_WORK_11] = sp74.z;
            Matrix_MultVec3f(gCalcMatrix, &sp5C, &sp74);
            work[GRANGA_WORK_06] = sp74.x;
            work[GRANGA_WORK_07] = sp74.y;
            work[GRANGA_WORK_08] = sp74.z;
            break;

        case 3:
            Matrix_MultVec3f(gCalcMatrix, &sp50, &sp74);
            work[GRANGA_WORK_12] = sp74.x;
            work[GRANGA_WORK_13] = sp74.y;
            work[GRANGA_WORK_14] = sp74.z;
            break;

        case 17:
            Matrix_MultVec3f(gCalcMatrix, &sp44, &sp74);
            work[GRANGA_WORK_56] = sp74.x;
            work[GRANGA_WORK_57] = sp74.y;
            work[GRANGA_WORK_58] = sp74.z;
            Matrix_MultVec3f(gCalcMatrix, &sp38, &sp74);
            work[GRANGA_WORK_59] = sp74.x;
            work[GRANGA_WORK_60] = sp74.y;
            work[GRANGA_WORK_61] = sp74.z;
            break;

        case 10:
            Matrix_MultVec3f(gCalcMatrix, &sp2C, &sp74);
            work[GRANGA_WORK_62] = sp74.x;
            work[GRANGA_WORK_63] = sp74.y;
            work[GRANGA_WORK_64] = sp74.z;
            break;

        default:
            break;
    }
}

void Corneria_CoGranga_Draw(CoGranga* this) {
    if (gCurrentLevel == LEVEL_BOLSE) {
        Matrix_Scale(gCalcMatrix, this->scale, this->scale, this->scale, MTXF_APPLY);
    }
    Matrix_Translate(gCalcMatrix, 0.0f, 700.0f, 0.0f, MTXF_APPLY);
    Animation_DrawSkeleton(2, aCoGrangaSkel, this->vwork, Corneria_CoGranga_OverrideLimbDraw,
                           Corneria_CoGranga_PostLimbDraw, this, gCalcMatrix);
    Matrix_Pop(&gGfxMatrix);
    Matrix_Push(&gGfxMatrix);
}
