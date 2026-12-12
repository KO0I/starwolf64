#include "CrewChatter.h"
#include "crew_pilots.h"
#include "ChatterPlayer.h"
#include "VoiceBlips.h"
#include <libultraship.h>
#include <mutex>

namespace {
CrewAudio::Player player;
std::mutex mutex;
bool loaded = false;
bool attempted = false;
bool narrationActive = false;
bool narrationSeen = false;
}

extern "C" void Audio_PlayVoiceWithoutBGM(uint32_t message);

extern "C" int CrewChatter_Observe(int speaker, const void* message, int index, int glyph, float volume) {
    std::lock_guard<std::mutex> lock(mutex);
    if (VoiceBlips_IsActive()) {
        player.Stop();
        if (speaker == 1000) {
            narrationSeen = true;
            if (!narrationActive) {
                Audio_PlayVoiceWithoutBGM(1000);
                narrationActive = true;
            }
        }
        return 0;
    }
    if (!CVarGetInteger("gCrewChatter", 1)) {
        player.Stop();
        return 0;
    }
    if (!attempted) {
        attempted = true;
        const char* path = "audio/crew_chatter";
        auto* data = static_cast<const uint8_t*>(ResourceGetDataByName(path));
        if (!player.Load(data, ResourceGetSizeByName(path))) return 0;
        loaded = true;
    }
    if (!loaded) return 0;
    int profile = CrewAudio::Profile(speaker);
    if (profile >= 0 && profile <= 4) {
        // Radio profile order is Wolf, Panther, Kami, Krystal, Expert lead.
        static constexpr int roles[] = {0, 1, 3, 2, 0};
        static constexpr int profiles[CREW_ROSTER_PILOTS] = {0, 1, 3, 2, 6, 7, 8, 9, 10, 4};
        profile = profiles[CrewRoster_Pilot(roles[profile])];
    }
    return player.Observe(speaker, reinterpret_cast<uintptr_t>(message), index, glyph,
        volume * CVarGetFloat("gGameMasterVolume", 1.0f), profile);
}

extern "C" void CrewChatter_Commit() {
    std::lock_guard<std::mutex> lock(mutex);
    if (narrationActive && !narrationSeen) {
        VoiceBlips_ClearNarration();
        narrationActive = false;
    }
    narrationSeen = false;
    player.Commit();
}

extern "C" void CrewChatter_Mix(int16_t* samples, uint32_t frames, int channels) {
    std::lock_guard<std::mutex> lock(mutex);
    player.Mix(samples, frames, channels);
}
