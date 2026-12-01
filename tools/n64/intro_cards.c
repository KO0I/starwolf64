/* Startup-only payload, loaded with ast_logo and released with that scene. */
typedef unsigned char u8;
typedef int s32;
typedef struct { unsigned int w0, w1; } Gfx;
extern Gfx* gMasterDisp;
extern s32 gGameState, gSceneId, gSceneSetup;
extern void RCP_SetupDL(Gfx**, s32);
extern void Lib_TextureRect_IA8(Gfx**, u8*, unsigned int, unsigned int, float, float, float, float);
#define SETUPDL_76_OPTIONAL 76
#define gDPSetPrimColor(pkt, m, l, r, g, b, a) do { \
    Gfx* p = (pkt); p->w0 = 0xFA000000; p->w1 = 0xFFFFFFFF; \
} while (0)
#include "../../src/engine/intro_cards.inc"

static s32 sIntroFrame;
void IntroCards_Start(void) {
    if (sIntroFrame < INTRO_TOTAL_FRAMES) {
        IntroCards_Draw(sIntroFrame++);
    } else {
        gGameState = 1;
        gSceneId = 0;
        gSceneSetup = 0;
    }
}
