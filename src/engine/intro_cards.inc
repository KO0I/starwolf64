#include "intro_cards.h"
#include "intro_card_textures.h"

static void IntroCards_Draw(s32 frame) {
    u8* texture;
    s32 height = 128;
    s32 y;

    IntroAudio_SetFrame(frame);
    if (frame < INTRO_DISCLAIMER_FRAMES) {
        texture = sIntroDisclaimer;
    } else if (frame < INTRO_CREDIT_FRAME) {
        texture = sIntroDedication;
    } else {
        texture = sIntroCredit;
        height = frame < INTRO_CHIP_FRAME ? 24 : (frame < INTRO_CHIRP_FRAME ? 80 : 128);
    }
    RCP_SetupDL(&gMasterDisp, SETUPDL_76_OPTIONAL);
    gDPSetPrimColor(gMasterDisp++, 0, 0, 255, 255, 255, 255);
    /* Each strip fits the cartridge's 4 KiB texture memory. */
    for (y = 0; y < height; y += 8) {
        Lib_TextureRect_IA8(&gMasterDisp, texture + y * 256, 256, 8,
                           32.0f, 56.0f + y, 1.0f, 1.0f);
    }
}
