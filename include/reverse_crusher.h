#ifndef REVERSE_CRUSHER_H
#define REVERSE_CRUSHER_H

// Shared by the selectable campaign and the N64 Meteo overlay.
static const Vec3f sCrusherTurrets[] = {
    { -940, 0, -520 }, { 0, 640, -550 }, { 390, 0, -655 },
    { 940, 0, -520 }, { 0, -640, -550 }, { -390, 0, -655 },
};

static void Crusher_SetHealth(Boss* boss, bool reverse) {
    s32 scale = reverse ? 2 : 1;
    for (s32 i = 2; i <= 5; i++) boss->swork[i] = 40 * scale;
    boss->swork[6] = 150 * scale;
    boss->swork[7] = boss->swork[8] = 180 * scale;
}

static s32 Crusher_HealthBar(Boss* boss, bool reverse) {
    s32 health = 0;
    for (s32 i = 2; i <= 8; i++) health += boss->swork[i];
    return health / (reverse ? 1340.0f : 670.0f) * 255.0f;
}

static bool Crusher_TurretsActive(Boss* boss) {
    return boss->state == 9 || boss->state == 10;
}

static bool Crusher_ShouldFire(Boss* boss, s32 frame) {
    return Crusher_TurretsActive(boss) && gPlayer[0].state == PLAYERSTATE_ACTIVE && frame % 15 == 0;
}

// Coordinates on the side facing the player after the flip.
static Vec3f Crusher_Muzzle(Boss* boss, s32 frame) {
    Vec3f muzzle = sCrusherTurrets[(frame / 15) % ARRAY_COUNT(sCrusherTurrets)];
    Vec3f offset;
    muzzle.y += 72.0f;
    muzzle.z -= 80.0f;
    Matrix_MultVec3fNoTranslate(gCalcMatrix, &muzzle, &offset);
    offset.x += boss->obj.pos.x;
    offset.y += boss->obj.pos.y;
    offset.z += boss->obj.pos.z;
    return offset;
}
#endif
