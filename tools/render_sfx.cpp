// Capture isolated effects with the game's native sequence interpreter and mixer.
#include <libultraship.h>
#include "port/Engine.h"
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <vector>
extern "C" {
#include "sf64audio_provisional.h"
#include "sfx.h"
void Main_Initialize(void);
void AudioThread_CreateNextAudioBuffer(int16_t*, uint32_t);
}
static int step = 0;
static int16_t pcm[544 * MAX_NUM_AUDIO_CHANNELS];
static int pump() {
    if (step % 2 == 0) Audio_Update();
    const int frames = step % 3 == 2 ? 544 : 528;
    std::fill(std::begin(pcm), std::end(pcm), 0);
    AudioThread_CreateNextAudioBuffer(pcm, frames);
    ++step;
    return frames;
}
static void word(FILE* f, uint32_t n, int bytes) {
    for (int i = 0; i < bytes; ++i) std::fputc((n >> (8 * i)) & 255, f);
}
int main(int argc, char** argv) {
    if (argc != 4) return 2;
    const uint32_t id = std::strtoul(argv[1], nullptr, 0);
    const int spec = std::atoi(argv[2]);
    if ((id >> 28) >= 5 || spec < 0 || spec > 1023) return 2;
    GameEngine::Instance = new GameEngine();
    Main_Initialize();
    AudioLoad_Init();
    Audio_InitSounds();
    Audio_SetAudioSpec(0, spec);
    for (int i = 0; i < 180; ++i) pump();
    Audio_SetVolume(AUDIO_TYPE_MUSIC, 0);
    Audio_SetVolume(AUDIO_TYPE_VOICE, 0);
    Audio_SetVolume(AUDIO_TYPE_SFX, 85);
    SEQCMD_STOP_SEQUENCE(SEQ_PLAYER_BGM, 0);
    SEQCMD_STOP_SEQUENCE(SEQ_PLAYER_FANFARE, 0);
    SEQCMD_STOP_SEQUENCE(SEQ_PLAYER_VOICE, 0);
    Audio_KillAllSfx();
    for (int i = 0; i < 120; ++i) pump();
    if (GetNumAudioChannels() != 2) return 3;
    int baselinePeak = 0;
    for (int i = 0; i < 6; ++i) {
        const int frames = pump();
        for (int j = 0; j < frames * 2; ++j) baselinePeak = std::max(baselinePeak, std::abs(int(pcm[j])));
    }
    if (baselinePeak > 8) {
        std::fprintf(stderr, "Non-silent baseline: %d\n", baselinePeak);
        return 4;
    }
    AUDIO_PLAY_SFX(id, gDefaultSfxSource, 4);
    std::vector<int16_t> output;
    const bool sustained = !(id & SFX_FLAG_27);
    bool started = false, capped = false;
    int quiet = 0;
    for (int i = 0; i < 12 * 60; ++i) {
        if (sustained && i == 120) Audio_KillSfxById(id);
        if (!sustained && i == 10 * 60) { Audio_KillSfxById(id); capped = true; }
        const int frames = pump();
        output.insert(output.end(), pcm, pcm + frames * 2);
        int peak = 0;
        for (int j = 0; j < frames * 2; ++j) peak = std::max(peak, std::abs(int(pcm[j])));
        if (peak > 8) { started = true; quiet = 0; } else if (started) ++quiet;
        if (started && quiet >= 48) break;
    }
    if (!started) {
        std::fprintf(stderr, "Effect %08x is silent in spec %d\n", id, spec);
        return 5;
    }
    FILE* f = std::fopen(argv[3], "wb");
    if (!f) return 6;
    const uint32_t bytes = output.size() * sizeof(int16_t);
    std::fwrite("RIFF", 1, 4, f); word(f, bytes + 36, 4); std::fwrite("WAVEfmt ", 1, 8, f);
    word(f, 16, 4); word(f, 1, 2); word(f, 2, 2); word(f, 32000, 4);
    word(f, 128000, 4); word(f, 4, 2); word(f, 16, 2);
    std::fwrite("data", 1, 4, f); word(f, bytes, 4);
    const bool ok = std::fwrite(output.data(), 1, bytes, f) == bytes;
    std::fclose(f);
    std::printf("SFX_CAPTURE id=%08x spec=%d frames=%zu baseline_peak=%d sustained=%d capped=%d\n",
        id, spec, output.size()/2, baselinePeak, sustained, capped);
    std::fflush(stdout);
    std::_Exit(ok ? 0 : 7);
}
