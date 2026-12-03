#include "global.h"

typedef struct {
    u32 magic, boots, updates, hookError, coopPlayers;
} OriginalCoopProof;

__attribute__((section(".original_coop_state"), used))
volatile OriginalCoopProof gOriginalCoopProof = {0x4F474350};

void OriginalCoop_InstallHooks(void);
bool Coop_BeginCampaign(void);
bool Coop_Enabled(void);
void Coop_DrawHUD(void);
bool Coop_DrawLaser(PlayerShot*);
void Coop_OriginalMapSetup(void);
void ML_ResetCampaign(void);
void OriginalCoop_OriginalObjectUpdate(void);
void OriginalCoop_OriginalHudDraw(void);
void OriginalCoop_OriginalDrawLaser(PlayerShot*);

void OriginalCoop_Boot(void) {
    OriginalCoop_InstallHooks();
    gOriginalCoopProof.boots++;
    if (Coop_BeginCampaign() || !Coop_Enabled()) ML_ResetCampaign();
    Coop_OriginalMapSetup();
}

void OriginalCoop_ObjectUpdate(void) {
    if (Coop_Enabled()) gPlayerNum = 0;
    gOriginalCoopProof.updates++;
    OriginalCoop_OriginalObjectUpdate();
}

void OriginalCoop_HudDraw(void) {
    if (Coop_Enabled() && gCamCount > 1) Coop_DrawHUD();
    else OriginalCoop_OriginalHudDraw();
}

void OriginalCoop_DrawLaser(PlayerShot* shot) {
    if (Coop_DrawLaser(shot)) return;
    s32 cameras = gCamCount;
    if (Coop_Enabled()) gCamCount = 1;
    OriginalCoop_OriginalDrawLaser(shot);
    gCamCount = cameras;
}

/* This is the retail shield texture helper, with the native N64 rectangle command. */
void Coop_TextureRectCI8(Gfx** display, u8* texture, u16* palette, u32 width, u32 height,
                        f32 x, f32 y, f32 scaleX, f32 scaleY, f32 drawnWidth, f32 drawnHeight) {
    gDPPipeSync((*display)++);
    gDPLoadTLUT((*display)++, 256, 256, palette);
    gDPLoadTextureBlock((*display)++, texture, G_IM_FMT_CI, G_IM_SIZ_8b, width, height, 0,
                       G_TX_NOMIRROR, G_TX_NOMIRROR, G_TX_NOMASK, G_TX_NOMASK, G_TX_NOLOD, G_TX_NOLOD);
    gSPTextureRectangle((*display)++, (s32)(x * 4), (s32)(y * 4),
                        (s32)((x + drawnWidth * scaleX) * 4), (s32)((y + drawnHeight * scaleY) * 4),
                        G_TX_RENDERTILE, 0, 0, (s32)(1024 / scaleX), (s32)(1024 / scaleY));
}

void* memset(void* destination, int value, size_t count) {
    u8* out = destination;
    while (count--) *out++ = value;
    return destination;
}
