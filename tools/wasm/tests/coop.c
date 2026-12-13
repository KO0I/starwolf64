// Exercise the native player loop with deterministic input and silent audio.
#include "src/engine/fox_campaign_coop.c"
#include <assert.h>
#define STATE(name) __typeof__(name) name
STATE(gBombCount);
STATE(gCamCount);
STATE(gChargeTimers);
STATE(gControllerHold);
STATE(gControllerPlugged);
STATE(gControllerPress);
STATE(gControllerRumble);
STATE(gControllerRumbleFlags);
STATE(gCsCamAtX);
STATE(gCsCamAtY);
STATE(gCsCamAtZ);
STATE(gCsCamEyeX);
STATE(gCsCamEyeY);
STATE(gCsCamEyeZ);
STATE(gCurrentLevel);
STATE(gExpertMode);
STATE(gHasShield);
STATE(gInputHold);
STATE(gInputPress);
STATE(gLaserStrength);
STATE(gLeftWingHealth);
STATE(gLevelMode);
STATE(gLoopBoostTimers);
STATE(gLoopDownTimers);
STATE(gMainController);
STATE(gMissionNumber);
STATE(gNextVsViewScale);
STATE(gPathGroundScroll);
STATE(gPathProgress);
STATE(gPathTexScroll);
STATE(gPathVelX);
STATE(gPathVelY);
STATE(gPathVelZ);
STATE(gPlayer);
STATE(gPlayerForms);
STATE(gPlayerNum);
STATE(gRightWingHealth);
STATE(gSavedObjectLoadIndex);
STATE(gShieldTimer);
STATE(gUturnBrakeTimers);
STATE(gUturnDownTimers);
STATE(gVersusMode);
STATE(gVsViewScale);
f32 sOverheadCamDist;
f32 COS_DEG(f32 angle) { return cosf(angle * M_DTOR); }
f32 SIN_DEG(f32 angle) { return sinf(angle * M_DTOR); }
void Audio_StartPlayerNoise(u8 slot) {}
void Audio_StopPlayerNoise(u8 slot) {}
void Audio_KillSfxBySource(f32* src) {}
void Display_SetupPlayerSfxPos(Player* p) {}
void Player_Update(Player* p) {
    assert(gMainController == p->num);
    assert(gCamCount == 1);
    p->pos.z += gControllerHold[p->num].stick_y;
    gPathProgress += 1;
}
void Camera_Update(Player* p) {
    p->cam.eye.z = p->pos.z + 150;
    gCsCamEyeX = 100;
}

int main(void) {
    static Player players[4];
    gPlayer = players;
    gLevelMode = LEVELMODE_ON_RAILS;
    gPlayer[0].state = PLAYERSTATE_ACTIVE;
    gPlayer[0].draw = true;
    for (int count = 2; count <= 4; ++count) {
        gCoopPlayers = count;
        gPathProgress = 100;
        Coop_PlayerUpdate(gPlayer);
        assert(gCamCount == 4);
        for (int i = 1; i < 4; ++i) {
            Player* p = &gPlayer[i];
            p->num = i;
            gControllerPlugged[i] = 1;
            gControllerHold[i].stick_y = i;
            Coop_PlayerUpdate(p);
            assert(Coop_DrawView(i) == (i < count));
            if (i >= count) continue;
            assert(p->pos.z == 401*i && p->sfx.srcPos == p->sfxSource);
            Coop_PlayerUpdate(p);
            assert(p->pos.z == 402*i && gPathProgress == 101 && gMainController == 0);
            Coop_CameraUpdate(p);
            assert(p->cam.eye.z == p->pos.z + 150 && gCsCamEyeX == 0);
            assert(Coop_Down(p));
            for (int frame = 0; frame < 89; ++frame) Coop_PlayerUpdate(p);
            assert(!p->draw);
            Coop_PlayerUpdate(p);
            assert(p->draw && p->shields == 255);
            gControllerPlugged[i] = 0;
            Coop_PlayerUpdate(p);
            assert(!p->draw);
            gControllerPlugged[i] = 1;
            Coop_PlayerUpdate(p);
            assert(p->draw);
        }
        assert(!Coop_Down(gPlayer));
        gPlayer[0].state = PLAYERSTATE_LEVEL_COMPLETE;
        Coop_PlayerUpdate(gPlayer);
        assert(gCamCount == 1);
        Coop_Leave();
        gPlayer[0].state = PLAYERSTATE_ACTIVE;
    }
    gVersusMode = true;
    gCoopPlayers = 4;
    assert(!Coop_Enabled());
    return 0;
}
