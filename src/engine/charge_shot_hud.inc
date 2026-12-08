static void HUD_DrawChargeShotIcons(f32 x, f32 y, s32 capacity, s32 alpha) {
    /* The bomb palette shifted to sky-blue, in the RDP's RGBA5551 byte order. */
    static ALIGNED8 u8 palette[] = {
        0x00, 0x00, 0xA6, 0xFF, 0xF7, 0xBF, 0xAE, 0xBB, 0x4D, 0xBD, 0x2B, 0xA9, 0xFF, 0xFF, 0x65, 0xB9,
        0x11, 0x4D, 0x00, 0x01, 0x08, 0x45, 0x08, 0xC9, 0x3D, 0x7B, 0x45, 0xBF, 0x1A, 0x5B, 0x00, 0x00,
    };

    gDPSetPrimColor(gMasterDisp++, 0, 0, 255, 255, 255, alpha);
    for (s32 i = capacity - 1; i >= 0; i--) {
        Lib_TextureRect_CI4(&gMasterDisp, aVsBombIconTex, (u16*) palette, 16, 16, x + 30.0f - i * 10.0f, y + 16.0f,
                            1.0f, 1.0f);
    }
}
