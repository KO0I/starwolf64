#include "VoiceBlips.h"
#include "crew_pilots.h"
#include <libultraship.h>
#include <array>
#include <cstring>

namespace {
const std::optional<VoiceAudio::BlipSettings>& Settings() {
    static const auto settings = [] {
        const char* path = "audio/voice_blips";
        auto* data = static_cast<const uint8_t*>(ResourceGetDataByName(path));
        return VoiceAudio::BlipSettings::Parse(data, ResourceGetSizeByName(path));
    }();
    return settings;
}

const auto& LeadInstruments() {
    static const auto instruments = [] {
        std::array<uint8_t, CREW_ROSTER_PILOTS> slots{};
        const char* path = "audio/lead_voice";
        auto* data = static_cast<const uint8_t*>(ResourceGetDataByName(path));
        const size_t size = data ? ResourceGetSizeByName(path) : 0;
        if (size >= 4 && size - 4 < slots.size() && std::memcmp(data, "LDV1", 4) == 0) {
            for (size_t i = 1; i <= size - 4; i++) {
                auto slot = data[4 + i - 1];
                if (slot > 0 && slot < 123) slots[i] = slot;
            }
        }
        return slots;
    }();
    return instruments;
}
}

extern "C" int VoiceBlips_IsActive(void) {
    return Settings().has_value();
}

extern "C" uint16_t VoiceBlips_ResolveVoice(uint16_t message, int expertMode, uint8_t* leadInstrument) {
    const auto& settings = Settings();
    *leadInstrument = 0;
    const auto* route = settings ? settings->Find(message) : nullptr;
    if (!route) return message;
    if (route->role >= 0) {
        int pilot = CrewRoster_Pilot(route->role);
        if (pilot == route->role) return message;
        *leadInstrument = settings->Instrument(pilot);
        return route->alternate;
    }
    // Older add-ons contain alternate programs only for the lead.
    *leadInstrument = LeadInstruments()[CrewRoster_Pilot(0)];
    return expertMode || *leadInstrument ? route->alternate : message;
}
