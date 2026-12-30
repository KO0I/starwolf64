#ifndef TITANIA_N64_COMPAT_H
#define TITANIA_N64_COMPAT_H
#include "../bolse/compat.h"
#include "titania_assets.h"
enum { FACE_FOX = 1, FACE_FALCO, FACE_SLIPPY, FACE_PEPPY };
#define SETUPDL_76_POINT SETUPDL_76
#define SETUPDL_85_POINT SETUPDL_85
#define CVarSave() ((void)0)
#undef CVarGetInteger
#undef CVarSetInteger
static s32 sTitaniaVehicle;
#define CVarGetInteger(name,fallback) (sTitaniaVehicle)
#define CVarSetInteger(name,value) (sTitaniaVehicle=(value))
extern s32* D_i5_801BBEF0;
extern f32* D_i5_801BBEF4;
typedef struct {
    PosRot unk_00;
    Vec3f unk_18;
    s16 unk_24;
    u16 unk_26;
} TitaniaN64Limb;
extern TitaniaN64Limb D_i5_801BBF00[67];
extern Vec3f D_i5_801BCDC8[92];
extern f32 aTiGorasHitbox[];
extern Animation D_TI2_70084CC;
extern Animation D_arwing_3015AF4;
extern Gfx D_ENMY_PLANET_40018A0[];
extern Gfx aOrbDL[];
extern u8 aMsgWindowBgTex[];
extern u16 aMsgWindowBgTLUT[];
void TitaniaN64_OriginalLevelStart(Player*);
void TitaniaN64_OriginalGorasDraw(Boss*);
void TitaniaN64_ActorUpdate(Actor* actor);
void TitaniaN64_ActorDraw(Actor* actor);
static inline void CampaignVehicleSelect_Draw(f32 x,f32 y) {
    RCP_SetupDL(&gMasterDisp,SETUPDL_76);
    gDPSetPrimColor(gMasterDisp++,0,0,255,255,255,255);
    Lib_TextureRect_CI4(&gMasterDisp,TitaniaN64_Frame,TitaniaN64_FramePalette,80,71,x,y+10,1,1);
    Lib_TextureRect_CI8(&gMasterDisp,TitaniaN64_Label,TitaniaN64_LabelPalette,64,19,x+5,y,1,1);
    Lib_TextureRect_CI8(&gMasterDisp,TitaniaN64_ButtonA,TitaniaN64_ButtonAPalette,16,16,x+15,y+29,1,1);
    Lib_TextureRect_CI8(&gMasterDisp,TitaniaN64_ButtonB,TitaniaN64_ButtonBPalette,16,16,x+15,y+51,1,1);
    Lib_TextureRect_IA8(&gMasterDisp,TitaniaN64_ArwingIcon,16,16,x+43,y+29,1,1);
    Lib_TextureRect_IA8(&gMasterDisp,TitaniaN64_TankIcon,16,16,x+43,y+51,1,1);
}
#endif
