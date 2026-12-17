#include "src/engine/fox_campaign.c"
#include "src/engine/fox_venom_mission.c"
#include "src/engine/fox_radio.c"
#include "src/overlays/ovl_i4/fox_fo.c"
#include <assert.h>

GameState gGameState = GSTATE_PLAY;
LevelId gCurrentLevel = LEVEL_FORTUNA;
bool gVersusMode, gExpertMode, gHideRadio;
s32 gLevelPhase, gBossActive, gRadioState, gRadioMsgId, gTeamShields[6];
s32 gAllRangeEventTimer, gAllRangeSpawnEvent, gStarWolfTeamAlive[6];
s16 gStarWolfMsgTimer;
f32 gRadioMsgRadioId;
u16* gRadioMsg;
Actor gActors[60];
Player* gPlayer;
static bool reverse = true, blips = true;
static s32 voice, calls;
static u16 script[] = { MSGCHAR_PRI1, MSGCHAR_A, MSGCHAR_END };
static u16 rivalIntro[] = { MSGCHAR_PRI2, MSGCHAR_P, MSGCHAR_END };

s32 CVarGetInteger(const char* name, s32 fallback) {
    return !strcmp(name, "gReverseCampaign") ? reverse : fallback;
}
bool AquasPhoto_ExchangeActive(void) { return false; }
int VoiceBlips_IsActive(void) { return blips; }
void Audio_PlayVoice(s32 id) { voice = id; calls++; }
s32 Message_RawId(u16* msg) { return msg == rivalIntro ? 9260 : 9275; }
u16 Message_IdFromPtr(u16* msg) { return Message_RawId(msg); }
u8 GameEngine_OTRSigCheck(const char* path) { return !strncmp(path, "__OTR__", 7); }
void* ResourceGetDataByName(const char* path) {
    return GameEngine_OTRSigCheck(path) ? (void*) script : (void*) path;
}
void* Reverse_BaseData(const char* path) { return (void*) path; }

static void checkPilot(s32 speaker, const char* name, const char* closed, const char* talking) {
    assert(!strcmp(VenomMission_RadioName(speaker), name));
    assert(!strcmp((char*) VenomMission_RadioPortrait(speaker), closed));
    assert(!strcmp((char*) VenomMission_RadioPortrait(speaker + 1), talking));
}

int main(void) {
    checkPilot(RCID_WOLF, "FOX", "fichina/fox_closed", "fichina/fox_talking");
    checkPilot(RCID_LEON, "FALCO", "fichina/falco_closed", "fichina/falco_talking");
    checkPilot(RCID_PIGMA, "PEPPY", "fichina/peppy_closed", "fichina/peppy_talking");
    checkPilot(RCID_ANDREW, "SLIPPY", "fichina/slippy_closed", "fichina/slippy_talking");
    assert(!VenomMission_RadioPortrait(RCID_PEPPY));

    const u16 payback[] = {
        MSGCHAR_PRI2, MSGCHAR_T, MSGCHAR_i, MSGCHAR_m, MSGCHAR_e, MSGCHAR_SPC,
        MSGCHAR_f, MSGCHAR_o, MSGCHAR_r, MSGCHAR_SPC, MSGCHAR_s, MSGCHAR_o, MSGCHAR_m, MSGCHAR_e, MSGCHAR_NWL,
        MSGCHAR_f, MSGCHAR_u, MSGCHAR_c, MSGCHAR_k, MSGCHAR_i, MSGCHAR_n, MSGCHAR_g, MSGCHAR_SPC,
        MSGCHAR_p, MSGCHAR_a, MSGCHAR_y, MSGCHAR_b, MSGCHAR_a, MSGCHAR_c, MSGCHAR_k, MSGCHAR_EXM, MSGCHAR_END
    };
    Radio_PlayMessage(rivalIntro, RCID_LEON);
    assert(gRadioMsgRadioId == RCID_LEON && voice == 9260);
    assert(gRadioMsg != rivalIntro && !memcmp(gRadioMsg, payback, sizeof(payback)));
    gRadioState = 0;
    blips = false;
    Radio_PlayMessage(rivalIntro, RCID_LEON);
    assert(voice == 0 && !memcmp(gRadioMsg, payback, sizeof(payback)));
    gRadioState = 0;
    blips = true;
    Radio_PlayMessage(script, RCID_LEON);
    assert(gRadioMsg == script && voice == 9275);
    gRadioState = 0;

    const u16 caption[] = {
        MSGCHAR_PRI1, MSGCHAR_D, MSGCHAR_o, MSGCHAR_SPC, MSGCHAR_a, MSGCHAR_SPC,
        MSGCHAR_b, MSGCHAR_a, MSGCHAR_r, MSGCHAR_r, MSGCHAR_e, MSGCHAR_l, MSGCHAR_SPC,
        MSGCHAR_r, MSGCHAR_o, MSGCHAR_l, MSGCHAR_l, MSGCHAR_EXM, MSGCHAR_END
    };
    Radio_PlayMessage(script, RCID_PIGMA);
    assert(gRadioMsgRadioId == RCID_PIGMA && gRadioMsgId == 2110 && voice == 2110);
    assert(!memcmp(gRadioMsg, caption, sizeof(caption)));
    gRadioState = 0;
    Radio_PlayMessage(script, RCID_ANDREW);
    assert(gRadioMsg == script && voice == 9275);

    Actor event = { 0 };
    Player player = { .state = PLAYERSTATE_ACTIVE };
    gPlayer = &player;
    gAllRangeEventTimer = 4000;
    gAllRangeSpawnEvent = 2880;
    gActors[AI360_PIGMA].obj.status = OBJ_ACTIVE;
    gStarWolfTeamAlive[2] = 1;
    calls = 0;
    Fortuna_UpdatePeppyRadio(&event); // Slippy still has the channel.
    gRadioState = 0;
    gStarWolfMsgTimer = 1;
    Fortuna_UpdatePeppyRadio(&event);
    gStarWolfMsgTimer = 0;
    assert(!calls);
    Fortuna_UpdatePeppyRadio(&event);
    assert(calls == 1 && voice == 2110 && event.timer_0BE == 240);
    gRadioState = 0;
    Fortuna_UpdatePeppyRadio(&event);
    assert(calls == 1);
    event.timer_0BE = 0;
    Fortuna_UpdatePeppyRadio(&event);
    assert(calls == 2 && voice == 2110);
    gRadioState = event.timer_0BE = 0;
    gStarWolfTeamAlive[2] = 0;
    Fortuna_UpdatePeppyRadio(&event);
    gStarWolfTeamAlive[2] = 1;
    player.state = PLAYERSTATE_STANDBY;
    Fortuna_UpdatePeppyRadio(&event);
    player.state = PLAYERSTATE_ACTIVE;
    reverse = false;
    Fortuna_UpdatePeppyRadio(&event);
    assert(calls == 2 && !VenomMission_RadioPortrait(RCID_PIGMA));
    Radio_PlayMessage(rivalIntro, RCID_LEON);
    assert(gRadioMsg == rivalIntro && voice == 9260);
    gRadioState = 0;
    Radio_PlayMessage(script, RCID_PIGMA);
    assert(gRadioMsg == script && voice == 9275);
    reverse = gVersusMode = true;
    assert(!Campaign_IsFichinaRematch());
    gVersusMode = false;
    gCurrentLevel = LEVEL_VENOM_2;
    checkPilot(RCID_PIGMA_2, "SLIPPY", "__OTR__venom_starfox/ast_common/aSlippyPortraitTex", "__OTR__venom_starfox/ast_common/D_100E820");
    checkPilot(RCID_ANDREW_2, "PEPPY", "__OTR__venom_starfox/ast_common/aPeppyPortraitTex", "__OTR__venom_starfox/ast_common/D_100C9E0");
    return 0;
}
