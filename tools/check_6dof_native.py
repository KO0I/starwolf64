#!/usr/bin/env python3
"""Run the real engine steering and camera helpers with native Player and controller types."""
import argparse
import json
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
HARNESS = r'''
#include "src/engine/fox_play.c"
#include <stdio.h>
static OSContPad pad;
OSContPad* gInputPress = &pad;
OSContPad* gInputHold = &pad;
static int enabled, inverted, saves, sfxCalls;
static bool stationSixDof = true;
bool Bolse_StationIsActive(void) { return gCurrentLevel == LEVEL_BOLSE; }
bool Bolse_StationUses6DOF(void) { return stationSixDof; }
void Bolse_StationSet6DOF(bool value) { stationSixDof = value; }
float Bolse_StationFloorAngle(const Player* player) { return 0; }

static u32 playedSfx;
static f32* playedSource;
static u8 playedToken;
f32 gDefaultSfxSource[3], gDefaultMod = 1.0f;
s8 gDefaultReverb;
void Audio_PlaySfx(u32 id, f32* source, u8 token, f32* frequency, f32* volume, s8* reverb) {
    playedSfx = id; playedSource = source; playedToken = token; sfxCalls++;
}
s32 gPlayState, gRadioState, gCallTimer;
LevelMode gLevelMode;
GameState gGameState;
LevelId gCurrentLevel;
u8 gLevelType;
s32 gFovYMode;
f32 gGroundHeight, gPathProgress;
f32 gCsCamEyeX, gCsCamEyeY, gCsCamEyeZ, gCsCamAtX, gCsCamAtY, gCsCamAtZ;
void FrameInterpolation_RecordMatrixRotate1Coord(Matrix* matrix, u32 coord, f32 angle, u8 mode) {}
void FrameInterpolation_RecordMatrixMultVec3fNoTranslate(Matrix* matrix, Vec3f src, Vec3f dst) {}
float __sinf(float angle) { return sinf(angle); }
float __cosf(float angle) { return cosf(angle); }
void CVarSetInteger(const char* name, int32_t value) {
    if (!strcmp(name, "gSixDofFlight")) enabled = value;
}
void CVarSave(void) { saves++; }
float SIN_DEG(float angle) { return sinf(angle * M_DTOR); }
float COS_DEG(float angle) { return cosf(angle * M_DTOR); }
int32_t CVarGetInteger(const char* name, int32_t fallback) {
    if (!strcmp(name, "gSixDofFlight")) return enabled;
    if (!strcmp(name, "gInvertYAxis")) return inverted;
    return fallback;
}
#define CHECK(test) do { if (!(test)) { fprintf(stderr, "FAIL line %d: %s\n", __LINE__, #test); return 1; } } while (0)
int main(void) {
    Player player = {0};
    player.form = FORM_ARWING;
    player.state = PLAYERSTATE_ACTIVE;
    gPlayState = PLAY_UPDATE;
    gLevelMode = LEVELMODE_ON_RAILS;
    gGameState = GSTATE_PLAY;
    CHECK(Player_CanToggle6DOF(&player));
    gGameState = GSTATE_MAP;
    CHECK(!Player_CanToggle6DOF(&player));
    gGameState = GSTATE_PLAY;
    pad.button = R_CBUTTONS | A_BUTTON;
    Player_Update6DOFToggle(&player);
    CHECK(enabled && saves == 1 && pad.button == A_BUTTON);
    CHECK(sfxCalls == 1 && playedSfx == NA_SE_MAP_WINDOW_OPEN && playedSource == gDefaultSfxSource && playedToken == 4);
    CHECK(Player_CanToggle6DOF(&player));
    gRadioState = 4;
    CHECK(Player_CanToggle6DOF(&player));
    Player_Update6DOFToggle(&player);
    CHECK(enabled && saves == 1 && sfxCalls == 1);
    pad.button = R_CBUTTONS;
    Player_Update6DOFToggle(&player);
    CHECK(!enabled && saves == 2 && pad.button == 0);
    CHECK(Player_CanToggle6DOF(&player));
    CHECK(sfxCalls == 2 && playedSfx == NA_SE_MAP_WINDOW_CLOSE);
    const int radioStates[] = {1, 4, 6, 100};
    for (int i = 0; i < 4; i++) {
        gRadioState = radioStates[i];
        CHECK(Player_CanToggle6DOF(&player));
    }
    gRadioState = 0;
    gCallTimer = 80;
    pad.button = R_CBUTTONS;
    Player_Update6DOFToggle(&player);
    CHECK(!enabled && pad.button == R_CBUTTONS);
    gCallTimer = 0;
    CHECK(Player_CanToggle6DOF(&player));
    pad.button = 0;
    Player_Update6DOFToggle(&player);
    CHECK(!enabled && saves == 2);
    pad.button = R_CBUTTONS;
    gPlayState = PLAY_PAUSE;
    Player_Update6DOFToggle(&player);
    CHECK(!enabled && pad.button == R_CBUTTONS);
    gPlayState = PLAY_UPDATE;
    const int blockedStates[] = {PLAYERSTATE_INIT, PLAYERSTATE_LEVEL_INTRO, PLAYERSTATE_U_TURN,
                                 PLAYERSTATE_LEVEL_COMPLETE, PLAYERSTATE_DOWN};
    for (int i = 0; i < 5; i++) {
        player.state = blockedStates[i];
        Player_Update6DOFToggle(&player);
        CHECK(!enabled && pad.button == R_CBUTTONS);
    }
    player.state = PLAYERSTATE_ACTIVE;
    for (int form = FORM_LANDMASTER; form <= FORM_ON_FOOT; form++) {
        player.form = form;
        Player_Update6DOFToggle(&player);
        CHECK(!enabled && pad.button == R_CBUTTONS);
    }
    player.form = FORM_ARWING;
    gLevelMode = LEVELMODE_TURRET;
    Player_Update6DOFToggle(&player);
    CHECK(!enabled && pad.button == R_CBUTTONS);
    gLevelMode = LEVELMODE_ON_RAILS;
    player.somersault = true;
    Player_Update6DOFToggle(&player);
    CHECK(!enabled && pad.button == R_CBUTTONS);
    player.somersault = false;
    player.num = 1;
    Player_Update6DOFToggle(&player);
    CHECK(!enabled && pad.button == R_CBUTTONS);
    player.num = 0;
    pad.button = 0;
    CHECK(!Player_Uses6DOF(&player));
    gCurrentLevel = LEVEL_BOLSE;
    CHECK(Player_Uses6DOF(&player));
    CHECK(Player_CanToggle6DOF(&player));
    pad.button = R_CBUTTONS;
    Player_Update6DOFToggle(&player);
    CHECK(!Player_Uses6DOF(&player) && !enabled && saves == 2 && pad.button == 0);
    pad.button = R_CBUTTONS;
    Player_Update6DOFToggle(&player);
    CHECK(Player_Uses6DOF(&player) && !enabled && saves == 2 && pad.button == 0);
    gCurrentLevel = LEVEL_TRAINING;
    CHECK(!Player_Uses6DOF(&player));
    pad.button = 0;
    CHECK(sfxCalls == 4);
    enabled = 1;
    CHECK(Player_Uses6DOF(&player));
    for (int form = FORM_LANDMASTER; form <= FORM_ON_FOOT; form++) {
        player.form = form;
        CHECK(!Player_Uses6DOF(&player));
    }
    player.form = FORM_ARWING;
    for (int allRange = 0; allRange < 2; allRange++) {
        memset(&player, 0, sizeof(player));
        pad.button = Z_TRIG;
        Player_ArwingBank(&player);
        Player_Steer6DOF(&player, allRange);
        CHECK(player.yRot_114 + player.rot.y > 0 && player.rot.z == 0);
        CHECK(player.rollInputTimerL == 0 && player.zRotBank == 0);
        pad.button = R_TRIG;
        Player_ArwingBank(&player);
        Player_Steer6DOF(&player, allRange);
        Player_Steer6DOF(&player, allRange);
        CHECK(player.yRot_114 + player.rot.y < 0 && player.rot.z == 0);
        CHECK(player.rollInputTimerR == 0 && player.zRotBank == 0);
        pad.button = Z_TRIG | R_TRIG;
        player.rot.y = player.yRot_114 = 0;
        Player_Steer6DOF(&player, allRange);
        CHECK(player.yRot_114 + player.rot.y == 0);
    }
    enabled = 0;
    pad.button = Z_TRIG;
    Player_ArwingBank(&player);
    CHECK(player.zRotBank > 0 && player.rollInputTimerL != 0);
    pad.button = 0;
    enabled = 1;
    const float banks[] = {0, 90, 180, -90};
    for (int i = 0; i < 4; i++) {
        memset(&player, 0, sizeof(player));
        player.rot.z = banks[i];
        pad.stick_y = 60;
        for (int frame = 0; frame < 120; frame++) Player_Steer6DOF(&player, false);
        CHECK(fabsf(player.rot.x + COS_DEG(banks[i]) * 40.8f) < 0.1f);
        CHECK(fabsf(player.rot.y + SIN_DEG(banks[i]) * 40.8f) < 0.1f);
        CHECK(fabsf(Flight6DOF_Wrap(player.rot.z - banks[i])) < 0.001f);
        pad.stick_y = 0;
        for (int frame = 0; frame < 120; frame++) Player_Steer6DOF(&player, false);
        CHECK(fabsf(Flight6DOF_Wrap(player.rot.z - banks[i])) < 0.001f);
    }
    memset(&player, 0, sizeof(player));
    pad.stick_x = -60;
    for (int frame = 0; frame < 50; frame++) Player_Steer6DOF(&player, true);
    CHECK(fabsf(player.rot.z) > 90);
    CHECK(fabsf(player.rot.x) < 0.001f && fabsf(player.yRot_114) < 0.001f);
    CHECK(fabsf(player.arwing.upperRightFlapYrot) > 1);
    float held = player.rot.z;
    pad.stick_x = 0;
    for (int frame = 0; frame < 120; frame++) Player_Steer6DOF(&player, true);
    CHECK(fabsf(player.rot.z - held) < 0.001f);
    CHECK(fabsf(player.arwing.upperRightFlapYrot) < 0.001f);
    for (int i = 0; i < 4; i++) {
        memset(&player, 0, sizeof(player));
        player.rot.z = banks[i];
        pad.stick_y = 60;
        Player_Steer6DOF(&player, true);
        float pitch = player.rot.x * M_DTOR, yaw = player.yRot_114 * M_DTOR;
        CHECK(fabsf(sinf(pitch) + COS_DEG(banks[i]) * sinf((60 * 1.8f / 85) * M_DTOR)) < 0.0001f);
        CHECK(fabsf(-sinf(yaw)*cosf(pitch) - SIN_DEG(banks[i]) * sinf((60 * 1.8f / 85) * M_DTOR)) < 0.0001f);
    }
    memset(&player, 0, sizeof(player));
    inverted = 1;
    Player_Steer6DOF(&player, true);
    CHECK(player.rot.x > 0);
    inverted = 0;
    memset(&player, 0, sizeof(player));
    player.zRotBank = 90;
    Player_Steer6DOF(&player, true);
    CHECK(player.yRot_114 < 0 && fabsf(player.rot.x) < 0.0001f);
    for (int allRange = 0; allRange < 2; allRange++) {
        for (int setting = 0; setting < 2; setting++) {
            inverted = setting;
            for (int direction = -1; direction <= 1; direction += 2) {
                memset(&player, 0, sizeof(player));
                pad.stick_y = direction * 60;
                Player_Steer6DOF(&player, allRange);
                CHECK(player.rot.x * direction * (inverted ? 1 : -1) > 0);
            }
        }
    }
    inverted = 0;
    pad.stick_x = pad.stick_y = 0;
    enabled = 1;
    const float cameraBanks[] = {90, 180, -90, 179, -179, 450};
    for (int type = LEVELTYPE_PLANET; type <= LEVELTYPE_SPACE; type++) {
        gLevelType = type;
        for (int i = 0; i < 6; i++) {
            memset(&player, 0, sizeof(player));
            player.form = FORM_ARWING;
            player.state = PLAYERSTATE_ACTIVE;
            player.pos.y = 350;
            player.bankAngle = cameraBanks[i];
            Camera_UpdateArwingOnRails(&player);
            CHECK(fabsf(Flight6DOF_Wrap(player.camRoll + cameraBanks[i])) < 0.001f);
            Camera_UpdateArwingOnRails(&player);
            CHECK(fabsf(Flight6DOF_Wrap(player.camRoll + cameraBanks[i])) < 0.001f);
        }
    }
    Matrix cameraMatrix;
    gCalcMatrix = &cameraMatrix;
    for (int view = 0; view < 2; view++) {
        for (int i = 0; i < 6; i++) {
            memset(&player, 0, sizeof(player));
            player.bankAngle = cameraBanks[i];
            player.alternateView = view;
            player.pos.y = 350;
            Camera_Update6DOF(&player, true);
            CHECK(fabsf(Flight6DOF_Wrap(player.camRoll + cameraBanks[i])) < 0.001f);
            CHECK(fabsf(player.cam.eye.x + 50 * SIN_DEG(cameraBanks[i])) < 0.001f);
            CHECK(fabsf(player.cam.eye.y - 350 - 50 * COS_DEG(cameraBanks[i])) < 0.001f);
            CHECK(fabsf(player.cam.eye.z - (view ? 1000 : 300)) < 0.001f);
            CHECK(fabsf(player.cam.at.x) < 0.001f && fabsf(player.cam.at.y - 350) < 0.001f);
            CHECK(fabsf(player.cam.at.z + 150) < 0.001f);
        }
    }
    memset(&player, 0, sizeof(player));
    player.form = FORM_ARWING;
    player.state = PLAYERSTATE_ACTIVE;
    player.rot.z = player.bankAngle = 90;
    enabled = 0;
    gLevelType = LEVELTYPE_PLANET;
    Camera_UpdateArwingOnRails(&player);
    CHECK(fabsf(player.camRoll + 1.5f) < 0.001f);
    const struct {
        LevelId level;
        LevelMode mode;
        s32 form;
    } missions[] = {
        {LEVEL_CORNERIA, LEVELMODE_ON_RAILS, FORM_ARWING},
        {LEVEL_METEO, LEVELMODE_ON_RAILS, FORM_ARWING},
        {LEVEL_SECTOR_X, LEVELMODE_ON_RAILS, FORM_ARWING},
        {LEVEL_AREA_6, LEVELMODE_ON_RAILS, FORM_ARWING},
        {LEVEL_SECTOR_Y, LEVELMODE_ON_RAILS, FORM_ARWING},
        {LEVEL_VENOM_1, LEVELMODE_ON_RAILS, FORM_ARWING},
        {LEVEL_SOLAR, LEVELMODE_ON_RAILS, FORM_ARWING},
        {LEVEL_ZONESS, LEVELMODE_ON_RAILS, FORM_ARWING},
        {LEVEL_VENOM_ANDROSS, LEVELMODE_ON_RAILS, FORM_ARWING},
        {LEVEL_MACBETH, LEVELMODE_ON_RAILS, FORM_LANDMASTER},
        {LEVEL_TITANIA, LEVELMODE_ON_RAILS, FORM_LANDMASTER},
        {LEVEL_AQUAS, LEVELMODE_ON_RAILS, FORM_BLUE_MARINE},
        {LEVEL_FORTUNA, LEVELMODE_ALL_RANGE, FORM_ARWING},
        {LEVEL_KATINA, LEVELMODE_ALL_RANGE, FORM_ARWING},
        {LEVEL_BOLSE, LEVELMODE_ALL_RANGE, FORM_ARWING},
        {LEVEL_SECTOR_Z, LEVELMODE_ALL_RANGE, FORM_ARWING},
        {LEVEL_VENOM_2, LEVELMODE_ALL_RANGE, FORM_ARWING},
    };
    for (s32 mission = 0; mission < ARRAY_COUNT(missions); mission++) {
        memset(&player, 0, sizeof(player));
        memset(&pad, 0, sizeof(pad));
        gCurrentLevel = missions[mission].level;
        gLevelMode = missions[mission].mode;
        player.form = missions[mission].form;
        player.state = PLAYERSTATE_ACTIVE;
        player.pos.y = 350;
        enabled = 0;
        stationSixDof = false;
        if (player.form != FORM_ARWING) {
            for (enabled = 0; enabled < 2; enabled++) {
                CHECK(!Player_Uses6DOF(&player));
                CHECK(!Player_CanToggle6DOF(&player));
                pad.button = R_CBUTTONS;
                Player_Update6DOFToggle(&player);
                CHECK(pad.button == R_CBUTTONS);
            }
            continue;
        }
        s32 beforeSaves = saves;
        CHECK(Player_CanToggle6DOF(&player));
        pad.button = R_CBUTTONS;
        Player_Update6DOFToggle(&player);
        CHECK(Player_Uses6DOF(&player) && pad.button == 0);
        CHECK(enabled == (gCurrentLevel != LEVEL_BOLSE));
        CHECK(saves == beforeSaves + (gCurrentLevel != LEVEL_BOLSE));
        pad.stick_x = -60;
        for (s32 frame = 0; frame < 50; frame++) {
            Player_Steer6DOF(&player, gLevelMode == LEVELMODE_ALL_RANGE);
        }
        CHECK(fabsf(player.rot.z) > 90);
        float heldRoll = player.rot.z;
        pad.stick_x = 0;
        for (s32 frame = 0; frame < 120; frame++) {
            Player_Steer6DOF(&player, gLevelMode == LEVELMODE_ALL_RANGE);
        }
        CHECK(fabsf(Flight6DOF_Wrap(player.rot.z - heldRoll)) < 0.001f);
        player.bankAngle = player.rot.z;
        if (gLevelMode == LEVELMODE_ALL_RANGE) Camera_Update6DOF(&player, true);
        else Camera_UpdateArwingOnRails(&player);
        CHECK(fabsf(Flight6DOF_Wrap(player.camRoll + heldRoll)) < 0.001f);
        pad.button = R_CBUTTONS;
        Player_Update6DOFToggle(&player);
        CHECK(!Player_Uses6DOF(&player) && !enabled && pad.button == 0);
        CHECK(saves == beforeSaves + 2 * (gCurrentLevel != LEVEL_BOLSE));
    }
    puts("PASS: 17 campaign flight cases, retained roll and camera alignment, tank/sub excluded from 6DOF, isolated Bolse preference");
    puts("PASS: classic pitch controls, toggle sound IDs and edge/radio gating, full camera roll on rails and all-range, rolled chase offset, and standard camera behavior");
    return 0;
}
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--native-build', type=Path, default=ROOT/'build-cmake')
    options = parser.parse_args()
    build = options.native_build.resolve()
    entries = json.loads(subprocess.check_output(['ninja', '-C', str(build), '-t', 'compdb'], text=True))
    entry = next(item for item in entries if item['file'].endswith('/src/engine/fox_play.c'))
    original = iter(shlex.split(entry['command']))
    flags = []
    for argument in original:
        if argument in ('-o', '-MF', '-MT', '-MQ'):
            next(original)
        elif argument not in ('-c', '-MD', '-MMD', '-MP', entry['file']):
            flags.append(argument)
    output = ROOT/'build/6dof'
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output) as temp:
        directory = Path(temp)
        harness = directory/'steering.c'
        harness.write_text(HARNESS)
        executable = directory/'steering'
        command = [*flags, '-O0', '-ffunction-sections', '-fdata-sections', str(harness),
                   str(ROOT/'src/engine/fox_std_lib.c'), str(ROOT/'src/sys/sys_matrix.c'),
                   str(ROOT/'src/sys/sys_math.c'), str(ROOT/'src/libc_math64.c'), '-Wl,--gc-sections', '-lm', '-o', str(executable)]
        log = output/'native-steering.log'
        with log.open('w') as stream:
            code = subprocess.run(command, cwd=ROOT, env=dict(os.environ, TMPDIR=str(directory)),
                                  stdout=stream, stderr=subprocess.STDOUT).returncode
        if code:
            raise RuntimeError("Native steering build failed; see " + str(log))
        subprocess.run([str(executable)], check=True)


if __name__ == '__main__':
    main()
