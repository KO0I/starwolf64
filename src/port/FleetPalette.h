#pragma once

#include <stdint.h>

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
