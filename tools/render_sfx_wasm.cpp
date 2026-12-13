// Render previews from the user's extracted archives, without starting gameplay.
#include <libultraship.h>
#include "port/Engine.h"
#include <algorithm>
#include <cstdint>
#include <fstream>
#include <stdexcept>
#include <thread>
#include <vector>
#include <emscripten.h>
#include <emscripten/threading.h>
extern "C" {
#include "sf64audio_provisional.h"
#include "sfx.h"
void Main_Initialize(void);
void AudioThread_CreateNextAudioBuffer(int16_t*, uint32_t);
}
namespace {
int step = 0;
int16_t pcm[544 * MAX_NUM_AUDIO_CHANNELS];
int pump() {
    if (step % 2 == 0) Audio_Update();
    const int frames = step % 3 == 2 ? 544 : 528;
    std::fill(std::begin(pcm), std::end(pcm), 0);
    AudioThread_CreateNextAudioBuffer(pcm, frames);
    ++step;
    return frames;
}
int peak(int frames) {
    int result = 0;
    for (int j = 0; j < frames * 2; ++j) result = std::max(result, std::abs(int(pcm[j])));
    return result;
}
void render() {
    try {
        std::ifstream input("/sfx-playlist.json");
        const auto records = nlohmann::json::parse(input);
        if (!records.is_array() || records.empty() || records.size() > 100) throw std::runtime_error("Invalid sound catalog");
        for (const auto& row : records) {
            const auto id = std::stoul(row.at("sfx_id").get<std::string>(), nullptr, 0);
            const int spec = row.at("audio_spec");
            if (!id || (id >> 28) >= 5 || (spec != 23 && spec != 280)) throw std::runtime_error("Invalid sound description");
        }
        GameEngine::Instance = new GameEngine();
        Main_Initialize();
        AudioLoad_Init();
        Audio_InitSounds();
        int previousSpec = -1;
        for (size_t index = 0; index < records.size(); ++index) {
            const auto& row = records[index];
            const uint32_t id = std::stoul(row.at("sfx_id").get<std::string>(), nullptr, 0);
            const int spec = row.at("audio_spec");
            Audio_KillAllSfx();
            if (spec != previousSpec) {
                Audio_SetAudioSpec(0, spec);
                previousSpec = spec;
            }
            for (int i = 0; i < 180; ++i) pump();
            Audio_SetVolume(AUDIO_TYPE_MUSIC, 0);
            Audio_SetVolume(AUDIO_TYPE_VOICE, 0);
            Audio_SetVolume(AUDIO_TYPE_SFX, 85);
            SEQCMD_STOP_SEQUENCE(SEQ_PLAYER_BGM, 0);
            SEQCMD_STOP_SEQUENCE(SEQ_PLAYER_FANFARE, 0);
            SEQCMD_STOP_SEQUENCE(SEQ_PLAYER_VOICE, 0);
            Audio_KillAllSfx();
            for (int i = 0; i < 120; ++i) pump();
            for (int i = 0; i < 6; ++i) {
                if (peak(pump()) > 8) throw std::runtime_error("Sound renderer did not return to silence");
            }
            if (GetNumAudioChannels() != 2) throw std::runtime_error("Sound previews require stereo output");
            AUDIO_PLAY_SFX(id, gDefaultSfxSource, 4);
            std::vector<int16_t> output;
            bool started = false;
            int quiet = 0;
            for (int i = 0; i < 12 * 60; ++i) {
                if ((!(id & SFX_FLAG_27) && i == 120) || i == 600) Audio_KillSfxById(id);
                const int frames = pump();
                output.insert(output.end(), pcm, pcm + frames * 2);
                if (peak(frames) > 8) { started = true; quiet = 0; }
                else if (started) ++quiet;
                if (started && quiet >= 48) break;
            }
            if (!started) throw std::runtime_error("A sound could not be rendered from the extracted ROM");
            MAIN_THREAD_EM_ASM({
                window.STARSHIP_SFX_CLIP($0, HEAP16.slice($1 >> 1, ($1 >> 1) + $2));
            }, index, output.data(), output.size());
        }
        MAIN_THREAD_EM_ASM({ window.STARSHIP_SFX_COMPLETE(); });
    } catch (const std::exception& error) {
        MAIN_THREAD_EM_ASM({ window.STARSHIP_SFX_ERROR(UTF8ToString($0)); }, error.what());
    }
}
}
extern "C" EMSCRIPTEN_KEEPALIVE void Wasm_StartSfxRender() {
    std::thread(render).detach();
}
