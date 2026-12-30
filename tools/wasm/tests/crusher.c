#include "global.h"
#include "reverse_crusher.h"
#include <assert.h>

Player* gPlayer;
Matrix* gCalcMatrix;

void Matrix_MultVec3fNoTranslate(Matrix* matrix, Vec3f* src, Vec3f* dest) {
    *dest = *src;
}

int main(void) {
    Boss boss = {0};
    Player player = {0};
    gPlayer = &player;
    Crusher_SetHealth(&boss, false);
    assert(boss.swork[2] == 40 && boss.swork[6] == 150 && boss.swork[8] == 180);
    assert(Crusher_HealthBar(&boss, false) == 255);
    Crusher_SetHealth(&boss, true);
    assert(Crusher_HealthBar(&boss, true) == 255);
    for (int i = 2; i <= 8; ++i) boss.swork[i] /= 2;
    assert(Crusher_HealthBar(&boss, true) == 127);

    boss.state = 9;
    assert(!Crusher_ShouldFire(&boss, 15));
    player.state = PLAYERSTATE_ACTIVE;
    boss.obj.pos.x = 100;
    boss.obj.pos.y = 200;
    boss.obj.pos.z = -300;
    for (int state = 8; state <= 11; ++state) {
        boss.state = state;
        for (int frame = 0; frame < 180; frame++) {
            bool fires = (state == 9 || state == 10) && frame % 15 == 0;
            assert(Crusher_ShouldFire(&boss, frame) == fires);
            if (!fires) continue;
            Vec3f pos = Crusher_Muzzle(&boss, frame);
            Vec3f mount = sCrusherTurrets[(frame / 15) % 6];
            assert(pos.x == mount.x + 100 && pos.y == mount.y + 272 && pos.z == mount.z - 380);
        }
    }
    return 0;
}
