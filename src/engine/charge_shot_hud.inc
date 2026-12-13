static void HUD_DrawChargeShotIconsAt(f32 x, f32 y, s32 count, s32 alpha) {
    /* The bomb palette shifted to sky-blue, in the RDP's RGBA5551 byte order. */
    static ALIGNED8 u8 palette[] = {
        0x00, 0x00, 0xA6, 0xFF, 0xF7, 0xBF, 0xAE, 0xBB, 0x4D, 0xBD, 0x2B, 0xA9, 0xFF, 0xFF, 0x65, 0xB9,
        0x11, 0x4D, 0x00, 0x01, 0x08, 0x45, 0x08, 0xC9, 0x3D, 0x7B, 0x45, 0xBF, 0x1A, 0x5B, 0x00, 0x00,
    };

    gDPSetPrimColor(gMasterDisp++, 0, 0, 255, 255, 255, alpha);
    for (s32 i = count - 1; i >= 0; i--) {
        Lib_TextureRect_CI4(&gMasterDisp, aVsBombIconTex, (u16*) palette, 16, 16, x - i * 10.0f, y, 1.0f, 1.0f);
    }
}

static void HUD_DrawChargeShotIcons(f32 x, f32 y, s32 capacity, s32 alpha) {
    HUD_DrawChargeShotIconsAt(x + 30.0f, y + 16.0f, capacity, alpha);
}
