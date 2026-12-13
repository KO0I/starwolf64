#include <libultraship.h>
#include <SDL.h>

#include <Fast3D/interpreter.h>
#include "Engine.h"
#ifdef __EMSCRIPTEN__
#include <algorithm>
#include <atomic>
#include <cstdint>
#include <cstdlib>
#include <emscripten.h>
#include <emscripten/heap.h>
#include <emscripten/threading.h>
#include "audio/VoiceBlips.h"
#endif

extern "C" {
#include <sf64mesg.h>
#ifdef __EMSCRIPTEN__
#include <sf64thread.h>
#include <sf64context.h>
void Wasm_GetTitleStatus(double* state);
int BolseInterior_VertexCount(void);
bool BolseInterior_Active(void);
void CrewRoster_GetStatus(double* state);
bool Player_Uses6DOF(const Player* player);
bool Player_CanToggle6DOF(const Player* player);
void Audio_PlayVoice(s32 message);
void Audio_SetVolume(u8 type, u8 volume);
s32 Audio_GetCurrentVoice(void);
extern u32 sNextVoiceId;
extern u8 sNextVoiceLeadInstrument;
extern s32 sTitleMsgFrameCount;
extern s32 gCallTimer;
#endif
    void Main_SetVIMode(void);
    void Main_Initialize(void);
    void Main_ThreadEntry(void* arg);
    void Lib_FillScreen(u8 setFill);
    void Graphics_ThreadUpdate();
    void AudioThread_CreateTask();
#ifdef __EMSCRIPTEN__
    extern s32 gGameFrameCount;
    extern s32 gTitleState;
    extern GameState gGameState;
    extern OSContPad gControllerHold[4];
#endif
}

extern "C"
void Graphics_PushFrame(Gfx* data) {
    GameEngine::ProcessGfxCommands(data);
}

extern "C" void Timer_Update();

#ifdef __EMSCRIPTEN__
extern "C" void Wasm_NetBeginFrame(void);
extern "C" void Wasm_NetEndFrame(void);
static std::atomic<uint32_t> browserControllerState[4]{};
static std::atomic<bool> browserConnected[4]{};
static std::atomic<uint32_t> browserVoiceProbe{0};

extern "C" EMSCRIPTEN_KEEPALIVE void Wasm_ProbeVoice(int message, int expert, int volume) {
    if (message < 4 || message >= 24000 || volume < 0 || volume > 99) return;
    browserVoiceProbe.store(static_cast<uint32_t>(message) | (expert ? 0x10000u : 0u) |
                            (static_cast<uint32_t>(volume) << 17), std::memory_order_relaxed);
}

static void SetBrowserPad(int slot, int buttons, int stickX, int stickY) {
    stickX = std::clamp(stickX, -85, 85);
    stickY = std::clamp(stickY, -85, 85);
    const uint32_t packed = (static_cast<uint32_t>(buttons) & 0xFFFFu) |
        (static_cast<uint32_t>(static_cast<uint8_t>(stickX)) << 16) |
        (static_cast<uint32_t>(static_cast<uint8_t>(stickY)) << 24);
    browserControllerState[slot].store(packed, std::memory_order_relaxed);
}

extern "C" EMSCRIPTEN_KEEPALIVE void Wasm_SetControllerState(int buttons, int x, int y) {
    SetBrowserPad(0, buttons, x, y);
}

extern "C" EMSCRIPTEN_KEEPALIVE void Wasm_SetExtraController(int slot, int connected, int buttons, int x, int y) {
    if (slot < 1 || slot >= 4) return;
    SetBrowserPad(slot, buttons, x, y);
    browserConnected[slot].store(connected != 0);
}

extern "C" void Wasm_ReadController(int slot, OSContPad* pad) {
    pad->err_no = slot && !browserConnected[slot].load();
    const uint32_t packed = browserControllerState[slot].load(std::memory_order_relaxed);
    pad->button = packed & 0xFFFFu;
    pad->stick_x = static_cast<int8_t>(packed >> 16);
    pad->stick_y = static_cast<int8_t>(packed >> 24);
}

static unsigned int browserFrames = 0;
static void browserStatus(const char* phase) {
    // Pass one stack snapshot; Emscripten's main-thread proxy has a fixed argument limit.
    double title[6];
    Wasm_GetTitleStatus(title);
    int sceneryCount = 0;
    if (gGameState == GSTATE_PLAY && gPlayState == PLAY_UPDATE && gVersusMode && gScenery360) {
        for (int i = 0; i < 200; ++i) {
            if (gScenery360[i].obj.status == OBJ_ACTIVE) ++sceneryCount;
        }
    }
    if (browserFrames) {
        double roster[10];
        CrewRoster_GetStatus(roster);
        MAIN_THREAD_EM_ASM({
            const r = HEAPF64.subarray($0 / 8, $0 / 8 + 10);
            window.STARSHIP_ROSTER = ({pilots:Array.from(r.slice(0,4)),hues:Array.from(r.slice(4,8)),ready:!!r[8],selected:r[9]});
            if (r[8] && window.STARSHIP_PERSIST_ROSTER) {
                window.STARSHIP_PERSIST_ROSTER(window.STARSHIP_ROSTER.pilots);
            }
        }, roster);
    }
    const double state[] = {
        static_cast<double>(browserFrames), static_cast<double>(gGameState), static_cast<double>(gTitleState),
        static_cast<double>(gGameFrameCount), static_cast<double>(!emscripten_is_main_browser_thread()),
        static_cast<double>(gPlayState), static_cast<double>(gCurrentLevel), static_cast<double>(gPlayer ? gPlayer[0].state : 0),
        static_cast<double>(gPlayer ? gPlayer[0].pos.x : 0), static_cast<double>(gControllerHold[0].button),
        static_cast<double>(gControllerHold[0].stick_x), static_cast<double>(gControllerHold[0].stick_y),
        static_cast<double>(gPlayer ? gPlayer[0].pos.y : 0), static_cast<double>(gPlayer ? gPlayer[0].shields : 0),
        static_cast<double>(gPlayer ? gPlayer[0].radioDamageTimer : 0), static_cast<double>(gPathProgress),
        static_cast<double>(emscripten_get_heap_size()), title[0], title[1], title[2], title[3], title[4], title[5],
        static_cast<double>(browserFrames ? VoiceBlips_IsActive() : 0),
        static_cast<double>(browserFrames ? Audio_GetCurrentVoice() : 0),
        static_cast<double>(sNextVoiceId),
        static_cast<double>(gPlayer ? gPlayer[0].rot.x : 0),
        static_cast<double>(gPlayer ? gPlayer[0].yRot_114 + gPlayer[0].rot.y : 0),
        static_cast<double>(gPlayer ? gPlayer[0].bankAngle : 0),
        static_cast<double>(gLevelMode), static_cast<double>(browserFrames && gPlayer ? Player_Uses6DOF(gPlayer) : 0),
        static_cast<double>(gRadioState), static_cast<double>(gCallTimer),
        static_cast<double>(gPlayer ? gPlayer[0].camRoll : 0),
        static_cast<double>(gVersusStage),static_cast<double>(BolseInterior_VertexCount()),
        static_cast<double>(browserFrames ? CVarGetInteger("gSixDofFlight",0) : 0),
        static_cast<double>(gVsMatchType), static_cast<double>(gVsPointsToWin),
        static_cast<double>(gBosses[0].obj.status == OBJ_ACTIVE ? gBosses[0].obj.id : 0), static_cast<double>(sceneryCount),
        static_cast<double>(browserFrames && gPlayer && Player_CanToggle6DOF(&gPlayer[0])),
        static_cast<double>(browserFrames ? OTRGetGameRenderWidth() : 0),
        static_cast<double>(browserFrames ? OTRGetGameRenderHeight() : 0),
        static_cast<double>(sNextVoiceLeadInstrument)
    };
    MAIN_THREAD_EM_ASM({
        const state = HEAPF64.subarray($1 / 8, $1 / 8 + 45);
        window.STARSHIP_GAME_STATE = ({phase:UTF8ToString($0), frames:state[0],
            gameState:state[1], titleState:state[2], gameFrame:state[3], onWorker:!!state[4],
            playState:state[5], level:state[6], playerState:state[7], playerX:state[8],
            buttons:state[9], stickX:state[10], stickY:state[11], playerY:state[12],
            shields:state[13], radioDamageTimer:state[14], path:state[15], heapBytes:state[16], titleCutscene:state[17], titleScene:state[18],
            cutsceneFrame:state[19], titleCard:state[20], titleNameVisible:!!state[21], titleCardTimer:state[22], voiceBlips:!!state[23], voiceId:state[24], routedVoiceId:state[25],
            playerPitch:state[26], playerYaw:state[27], playerRoll:state[28], levelMode:state[29], sixDof:!!state[30], radioState:state[31], callTimer:state[32], cameraRoll:state[33],versusStage:state[34],arenaVertices:state[35],
            vsMatchType:state[37],vsPointsToWin:state[38],arenaLandmark:state[39],arenaScenery:state[40], sixDofPreference:!!state[36], canToggleSixDof:!!state[41], renderWidth:state[42], renderHeight:state[43], leadVoiceInstrument:state[44]});
        window.dispatchEvent(new Event('starship-game-state'));
        if (state[0] > 0) {
            try {localStorage.setItem('starship-six-dof', state[36] ? '1' : '0');} catch {}
        }
        const label = document.getElementById('game-state');
        if (label && !window.STARSHIP_GAME_ERROR) label.textContent = UTF8ToString($0) === 'initializing' ? 'Initializing game…' : (state[1] === 2 ? 'Title screen running' : 'Game running');
    }, phase, state);
}
#endif

extern "C" void Game_OpenMultiplayer(void) {
#ifdef __EMSCRIPTEN__
    MAIN_THREAD_EM_ASM({
        if(window.parent!==window)window.parent.postMessage({type:'starwolf-open-multiplayer'},location.origin);
        else location.assign(new URL('/multiplayer/',location.origin).href);
    });
#else
    SDL_OpenURL(CVarGetString("gMultiplayerUrl","http://localhost:8670/multiplayer/"));
#endif
}

void push_frame() {
#ifdef __EMSCRIPTEN__
    Wasm_NetBeginFrame();
    if (const auto probe = browserVoiceProbe.exchange(0, std::memory_order_relaxed)) {
        const auto previousExpertMode = gExpertMode;
        gExpertMode = (probe & 0x10000u) != 0;
        sTitleMsgFrameCount = 0;
        Audio_SetVolume(0, 0);
        Audio_SetVolume(2, 0);
        Audio_SetVolume(1, (probe >> 17) & 0x7Fu);
        Audio_PlayVoice(probe & 0xFFFFu);
        gExpertMode = previousExpertMode;
    }
#endif
    Graphics_ThreadUpdate();
#ifdef __EMSCRIPTEN__
    Wasm_NetEndFrame();
#endif
    GameEngine::StartAudioFrame();
    GameEngine::Instance->StartFrame();
    Timer_Update();
    // thread5_iteration();
    GameEngine::EndAudioFrame();
#ifdef __EMSCRIPTEN__
    static int previousTitleName = -1;
    static int previousRadioState = -1;
    static int previousSixDof = -1;
    static bool previousCanToggleSixDof = false;
    double title[6];
    Wasm_GetTitleStatus(title);
    int titleName = gGameState == GSTATE_TITLE && title[4] ? static_cast<int>(title[3]) : -1;
    const int sixDof = Player_Uses6DOF(gPlayer);
    const bool canToggleSixDof = gPlayer && Player_CanToggle6DOF(&gPlayer[0]);
    if (++browserFrames % 20 == 0 || titleName != previousTitleName ||
        gRadioState != previousRadioState || sixDof != previousSixDof ||
        canToggleSixDof != previousCanToggleSixDof) browserStatus("running");
    previousTitleName = titleName;
    previousRadioState = gRadioState;
    previousSixDof = sixDof;
    previousCanToggleSixDof = canToggleSixDof;
#endif
}

#ifdef _WIN32
int SDL_main(int argc, char **argv) {
#else
#if defined(__cplusplus) && defined(PLATFORM_IOS)
extern "C"
#endif
int main(int argc, char *argv[]) {
#endif
#ifdef __EMSCRIPTEN__
    browserStatus("initializing");
#endif
    GameEngine::Create();
    Main_SetVIMode();
    Lib_FillScreen(1);
    Main_Initialize();
    Main_ThreadEntry(NULL);
    while (WindowIsRunning()) {
        push_frame();
    }
    GameEngine::Instance->Destroy();
    return 0;
}
