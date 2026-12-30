#ifndef REVERSE_VENOM_COMPAT_H
#define REVERSE_VENOM_COMPAT_H
#include "global.h"
#include "fox_co.h"
#define Campaign_IsReverse() true
#define VENOM_ESCAPE_LEVEL (VENOM_TEMPLE ? LEVEL_VENOM_1 : LEVEL_CORNERIA)
#define ALIGN_ASSET(n) __attribute__((aligned(n)))
#define LOAD_ASSET(p) SEGMENTED_TO_VIRTUAL(p)
#define D_VE1_6007E74 ((ObjectInit*)0x06007E74)
#define aWindshieldClouldReflextionTex ((u16*)0x030184D8)
#define CLAMP(x,lo,hi) ((x)<(lo)?(lo):((x)>(hi)?(hi):(x)))
#undef sqrtf
#define sqrtf __builtin_sqrtf
#ifndef TEAM_FACE
#define TEAM_FACE 14
#endif
enum { FACE_FOX = 1, FACE_FALCO, FACE_SLIPPY, FACE_PEPPY };
enum { STATE360_0, STATE360_1, STATE360_2, STATE360_3, STATE360_4, STATE360_5,
       STATE360_6, STATE360_7, STATE360_8, STATE360_9, STATE360_10, STATE360_11,
       STATE360_12, STATE360_13, STATE360_14, STATE360_15, STATE360_16,
       STATE360_17, STATE360_18, STATE360_19 };
extern s32 func_radio_800BA7BC(u16*, s32);
extern s32 D_ctx_80177C94, D_ctx_80177C9C, D_ctx_80177CA4;
extern s32 D_ctx_80177CAC, D_ctx_80177CB4, D_ctx_80177CBC, D_ctx_80177CC4;
_Static_assert(sizeof(Player) == 0x4E0, "N64 Player ABI");
_Static_assert(sizeof(Actor) == 0x2F4, "N64 Actor ABI");
#endif
