#pragma once

#include <stdint.h>

// Move the green wing panels toward cyan while keeping the metal highlights.
static inline uint16_t Fleet_SectorZPixel(uint16_t source) {
    int r = source >> 11;
    int g = (source >> 6) & 31;
    int b = (source >> 1) & 31;
    if (!(source & 1) || g <= r || g <= b) return source;
    int teal = g + (g - r) / 2;
    if (teal > 31) teal = 31;
    return (r << 11) | (teal << 6) | (teal << 1) | 1;
}

// Rotate red to green on the Wolfen paint plate without changing brightness.
static inline uint16_t Fleet_LeonPixel(uint16_t source) {
    int r = source >> 11;
    int g = (source >> 6) & 31;
    int b = (source >> 1) & 31;
    if (!(source & 1) || r <= g || r <= b) return source;
    return (b << 11) | (r << 6) | (g << 1) | 1;
}

// Keep the source shading and one-bit transparency. On mixed materials,
// saturated markings take the same blue as separately textured fins.
static inline uint16_t Fleet_CornerianPixel(uint16_t source, int panel, int blueTrim) {
    int r = source >> 11;
    int g = (source >> 6) & 31;
    int b = (source >> 1) & 31;
    int peak = r > g ? r : g;
    if (b > peak) peak = b;
    int low = r < g ? r : g;
    if (b < low) low = b;
    int value = (r + g + b) / 3;

    if (blueTrim || (peak >= 12 && peak - low > peak / 2)) {
        int blue = (3 * peak + panel + 24) / 4;
        if (blue > 31) blue = 31;
        return ((blue / 8) << 11) | ((blue * 7 / 16) << 6) | (blue << 1) | (source & 1);
    }
    int gray = (3 * value + panel + 32) / 4;
    if (gray > 31) gray = 31;
    return ((gray * 15 / 16) << 11) | (gray << 6) | (gray << 1) | (source & 1);
}

// Preserve seams, panel highlights and cutouts under Solar's red lighting.
static inline uint16_t Fleet_SolarPixel(uint16_t source, int fighter) {
    int light = ((source >> 11) + ((source >> 6) & 31) + ((source >> 1) & 31)) / 3;
    if (!fighter) return (light * 0x842) | (source & 1);
    int blue = 10 + light * 21 / 31;
    return ((blue * 4 / 9) << 11) | ((blue * 4 / 5) << 6) | (blue << 1) | (source & 1);
}
