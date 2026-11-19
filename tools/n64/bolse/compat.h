#ifndef BOLSE_N64_COMPAT_H
#define BOLSE_N64_COMPAT_H
#include "global.h"
#define ALIGN_ASSET(n) __attribute__((aligned(n)))
#define gDPFillWideRectangle gDPFillRectangle
#define FrameInterpolation_RecordOpenChild(a,b) ((void)0)
#define FrameInterpolation_RecordCloseChild() ((void)0)
#define Player_IsVitzy(p) 0
#define CVarGetInteger(name,fallback) (fallback)
#define CVarSetInteger(name,value) ((void)0)
#define CALL_CANCELLABLE_EVENT(type,item) if (1)
#define SETUPDL_76_OPTIONAL SETUPDL_76
#define SETUPDL_85_OPTIONAL SETUPDL_85
#define snprintf(dst,size,...) sprintf(dst,__VA_ARGS__)
extern void* memset(void*,int,unsigned int);
extern f32 floorf(f32);
extern f32 ceilf(f32);
static inline f32 remainderf(f32 x,f32 y) { return x-y*floorf(x/y+0.5f); }
static inline f32 tanf(f32 x) { return __sinf(x)/__cosf(x); }
#define atan2f Math_Atan2F
#define fminf(a,b) ((a)<(b)?(a):(b))
#define fmaxf(a,b) ((a)>(b)?(a):(b))
#undef sqrtf
#define sqrtf __builtin_sqrtf
#define OBJ_ACTOR_MISSILE_SEEK_TEAM OBJ_MISSILE_SEEK_TEAM
#define OBJ_ACTOR_MISSILE_SEEK_PLAYER OBJ_MISSILE_SEEK_PLAYER
#define BOLSE_GPU_ADDRESS(p) ((u32)(p)&0x1fffffff)
#undef gSPVertex
#define gSPVertex(pkt,v,n,v0) gDma1p(pkt,G_VTX,BOLSE_GPU_ADDRESS(v),((n)<<10)|(sizeof(Vtx)*(n)-1),(v0)*2)
#undef gSPDisplayList
#define gSPDisplayList(pkt,dl) gDma1p(pkt,G_DL,BOLSE_GPU_ADDRESS(dl),0,G_DL_PUSH)
#undef gDPSetTextureImage
#define gDPSetTextureImage(pkt,f,s,w,i) gSetImage(pkt,G_SETTIMG,f,s,w,BOLSE_GPU_ADDRESS(i))
typedef struct RadioCustomMessage {
    const char* name; u16* message; s32 portraitId;
    void (*drawPortrait)(s32,f32,f32);
} RadioCustomMessage;
void Radio_DrawCustomDialogue(const RadioCustomMessage*,s32);
_Static_assert(sizeof(Player)==0x4E0,"N64 Player ABI");
_Static_assert(sizeof(Boss)==0x408,"N64 Boss ABI");
_Static_assert(sizeof(Actor)==0x2F4,"N64 Actor ABI");
_Static_assert(sizeof(Gfx)==8,"N64 Gfx ABI");
_Static_assert(sizeof(Vtx)==16,"N64 Vtx ABI");
_Static_assert(offsetof(Player,pos)==0x74,"N64 player position");
#endif
