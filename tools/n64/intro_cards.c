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
#include "../../src/engine/intro_audio.inc"
#include "../../src/engine/intro_cards.inc"

extern s32 osAiSetNextBuffer(void*, unsigned int);
extern char IntroCards_TextEnd[];

/* Only installed while the logo scene owns this payload's RAM. */
static s32 IntroAudio_Submit(short* samples, unsigned int bytes) {
    unsigned int address = (unsigned int) samples & ~15u;
    unsigned int end = (unsigned int) samples + bytes;
    unsigned int p;
    for (p = address; p < end; p += 16) {
        __asm__ volatile("cache 0x11, 0(%0)" : : "r"(p) : "memory");
    }
    IntroAudio_Mix(samples, bytes / 4, 2);
    for (p = address; p < end; p += 16) {
        __asm__ volatile("cache 0x19, 0(%0)" : : "r"(p) : "memory");
    }
    __asm__ volatile("sync" : : : "memory");
    return osAiSetNextBuffer(samples, bytes);
}

static void IntroAudio_Hook(int install) {
    unsigned int p;
    if (install) {
        for (p = 0x80189A20; p < ((unsigned int)IntroCards_TextEnd & 0x9FFFFFFF); p += 32) {
            __asm__ volatile("cache 0x10, 0(%0)" : : "r"(p) : "memory");
        }
    }
    *(volatile unsigned int*)0xA001E0B0 = install ?
        0x0C000000 | (((unsigned int)IntroAudio_Submit & 0x0FFFFFFF) >> 2) : 0x0C009428;
    __asm__ volatile("sync; cache 0x10, 0(%0)" : : "r"(0x8001E0B0) : "memory");
}

static volatile s32 sIntroFrame;
static unsigned int sIntroStartCount;
static int sIntroStarted;
void IntroCards_Start(void) {
    unsigned int now;
    __asm__ volatile("mfc0 %0, $9" : "=r"(now));
    if (!sIntroStarted) {
        sIntroStartCount = now;
        sIntroStarted = 1;
        IntroAudio_Hook(1);
    }
    /* NTSC Count runs at 46.875 MHz; boot drawing is not locked to 30 Hz. */
    sIntroFrame = (now - sIntroStartCount) / 1562500u;
    if (sIntroFrame < INTRO_TOTAL_FRAMES) {
        IntroCards_Draw(sIntroFrame);
    } else {
        IntroAudio_Hook(0);
        gGameState = 1;
        gSceneId = 0;
        gSceneSetup = 0;
    }
}
