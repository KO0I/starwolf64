#include "compat.h"
#include "bolse_station.inc"

void* memset(void* dest,int value,unsigned int size) {
    unsigned char* out=dest;
    for(unsigned int i=0;i<size;i++) out[i]=(unsigned char)value;
    return dest;
}
int sprintf(char* dest,const char* format,...) {
    va_list args;
    va_start(args,format);
    int count=Lib_vsPrintf(dest,format,args);
    va_end(args);
    return count;
}

typedef struct BolseProof {
    u32 magic, loads, updates, draws;
    u32 vertices, commands, obstacles, trees;
    u32 engaged, cleared, landing, allyUpdates;
} BolseProof;
__attribute__((section(".bolse_state"),used))
volatile BolseProof gBolseProof={0x424F4C53};

extern void Bolse_FriendlyShotGuard(void);
extern void Bolse_BrakeGate(void);
extern void Bolse_BoostGate(void);
extern void Bolse_OriginalDrawLaser(PlayerShot*);

static Vtx sBlueLaserVertices[]={
    VTX(-6,0,-150,0,0,255,255,255,255),VTX(6,0,-150,0,0,255,255,255,255),
    VTX(6,0,150,0,0,255,255,255,255),VTX(-6,0,150,0,0,255,255,255,255),
    VTX(0,-6,-150,0,0,255,255,255,255),VTX(0,6,-150,0,0,255,255,255,255),
    VTX(0,6,150,0,0,255,255,255,255),VTX(0,-6,150,0,0,255,255,255,255),
};
static Gfx sBlueLaserMesh[]={
    gsSPVertex(sBlueLaserVertices,8,0),
    gsSP2Triangles(0,1,2,0,0,2,3,0),gsSP2Triangles(4,5,6,0,4,6,7,0),gsSPEndDisplayList(),
};
void BolseN64_DrawLaser(PlayerShot* shot) {
    if(!Bolse_StationIsFriendlyShot(shot)) {Bolse_OriginalDrawLaser(shot);return;}
    RCP_SetupDL(&gMasterDisp,SETUPDL_29);
    gSPClearGeometryMode(gMasterDisp++,G_LIGHTING|G_CULL_BACK|G_FOG);
    gSPTexture(gMasterDisp++,0,0,0,G_TX_RENDERTILE,G_OFF);
    gDPSetCycleType(gMasterDisp++,G_CYC_1CYCLE);
    gDPSetRenderMode(gMasterDisp++,G_RM_AA_ZB_OPA_SURF,G_RM_AA_ZB_OPA_SURF2);
    gDPSetCombineMode(gMasterDisp++,G_CC_PRIMITIVE,G_CC_PRIMITIVE);
    gDPSetPrimColor(gMasterDisp++,0,0,35,130,255,255);
    Matrix_SetGfxMtx(&gMasterDisp);
    gSPDisplayList(gMasterDisp++,sBlueLaserMesh);
    Matrix_Scale(gGfxMatrix,.3f,.3f,1,MTXF_APPLY);
    gDPSetPrimColor(gMasterDisp++,0,0,150,225,255,255);
    Matrix_SetGfxMtx(&gMasterDisp);
    gSPDisplayList(gMasterDisp++,sBlueLaserMesh);
}
void BolseN64_UpdateShot(PlayerShot* shot,s32 index) {
    if(gCurrentLevel==LEVEL_BOLSE &&
       ((shot->obj.id==PLAYERSHOT_BOMB && shot->unk_5C==0) ||
        (shot->obj.id==PLAYERSHOT_LOCK_ON && shot->unk_5C!=0))) {
        Vec3f previous=shot->obj.pos;
        shot->obj.pos.x+=shot->vel.x;
        shot->obj.pos.y+=shot->vel.y;
        shot->obj.pos.z+=shot->vel.z;
        if(Bolse_StationBombImpact(shot)) {
            shot->obj.id=PLAYERSHOT_BOMB;shot->unk_5C=0;
            ((void(*)(PlayerShot*))0x80035E78)(shot);
            return;
        }
        shot->obj.pos=previous;
    }
    ((void(*)(PlayerShot*,s32))0x8003D54C)(shot,index);
}

static void BolseN64_InstallHooks(void) {
    u32 target=(u32)BolseN64_UpdateShot;
    *(volatile u32*)0x8003D95C=0x0C000000|((target&0x0fffffff)>>2);
    target=(u32)Bolse_FriendlyShotGuard;
    *(volatile u32*)0x8003852C=0x08000000|((target&0x0fffffff)>>2);
    *(volatile u32*)0x80038530=0;
#ifndef REVERSE_CAMPAIGN
    target=(u32)BolseN64_DrawLaser;
    *(volatile u32*)0x80039210=0x08000000|((target&0x0fffffff)>>2);
    *(volatile u32*)0x80039214=0;
#endif
    target=(u32)Bolse_BrakeGate;
    *(volatile u32*)0x800B2CB8=0x0C000000|((target&0x0fffffff)>>2);
    target=(u32)Bolse_BoostGate;
    *(volatile u32*)0x800B269C=0x0C000000|((target&0x0fffffff)>>2);
    osWritebackDCacheAll();
    osInvalICache((void*)0x8003D95C,8);
    osInvalICache((void*)0x8003852C,8);
    osInvalICache((void*)0x80039210,8);
    osInvalICache((void*)0x800B2CB8,8);
    osInvalICache((void*)0x800B269C,8);
}

void Radio_DrawCustomDialogue(const RadioCustomMessage* msg,s32 chars) {
    RCP_SetupDL(&gMasterDisp,SETUPDL_76);
    gDPSetCycleType(gMasterDisp++,G_CYC_1CYCLE);
    gDPSetCombineMode(gMasterDisp++,G_CC_PRIMITIVE,G_CC_PRIMITIVE);
    gDPSetPrimColor(gMasterDisp++,0,0,16,48,112,255);
    gDPFillRectangle(gMasterDisp++,17,166,302,231);
    msg->drawPortrait(msg->portraitId,22,177);
    RCP_SetupDL(&gMasterDisp,SETUPDL_76);
    gDPSetPrimColor(gMasterDisp++,0,0,255,255,0,255);
    Graphics_DisplaySmallText(73,168,.7f,.7f,(char*)msg->name);
    RCP_SetupDL(&gMasterDisp,SETUPDL_85);
    gDPSetPrimColor(gMasterDisp++,0,0,255,255,255,255);
    Message_DisplayText(&gMasterDisp,msg->message,73,184,chars);
}

void BolseN64_Load(void) {
    BolseN64_InstallHooks();
    Bolse_StationLoad();
    for (s32 i=0;i<2;i++) {
        gBosses[i].info.draw=(ObjectFunc)Corneria_CoGranga_Draw;
        gBosses[i].info.cullDistance=50000;
    }
#ifdef BOLSE_GEOMETRY_ONLY
    for(s32 i=0;i<60;i++) gActors[i].obj.status=OBJ_FREE;
#endif
    gBolseProof.loads++;
    gBolseProof.vertices=sStationVertexCount;
    gBolseProof.commands=sStationCommandCount;
    gBolseProof.obstacles=sStationObstacleCount;
    gBolseProof.trees=sStationTreeCount;
    osWritebackDCacheAll();
}
void BolseN64_Constrain(Player* p) {
    if(gCurrentLevel!=LEVEL_BOLSE) return;
    if(p->state==PLAYERSTATE_ACTIVE) Bolse_StationConstrain(p);
    gBolseProof.updates++;
    gBolseProof.allyUpdates++;
    gBolseProof.engaged=sStationEngaged;
    gBolseProof.cleared=sStationCombatCleared;
    gBolseProof.landing=p->state;
}
void BolseN64_Draw(void) {
    Bolse_StationDraw();
    gBolseProof.draws++;
}
void BolseN64_Hud(void) {
    Bolse_StationDrawHUD();
    Bolse_StationDrawRadio();
}

// Keep the toggle in Expansion Pak RAM to preserve the 4 KiB flight allocation.
void BolseN64_FlightInput(volatile u32* enabled, volatile u32* toggles) {
    if ((gInputPress->button & R_CBUTTONS) && !gRadioState && !gCallTimer && !Audio_GetCurrentVoice()) {
        *enabled ^= 1;
        (*toggles)++;
        gInputPress->button &= ~R_CBUTTONS;
        Audio_PlaySfx(*enabled ? 0x49000019 : 0x4900101A, gDefaultSfxSource, 4,
                      &gDefaultMod, &gDefaultMod, &gDefaultReverb);
    }
}
