#include "VoiceBlips.h"
#include "campaign.h"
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
    if (settings && message == PEPPY_BARREL_ROLL_VOICE) {
        *leadInstrument = 0;
        return settings->Resolve(message, !Campaign_IsFichinaRematch());
    }
    int pilot = settings ? CrewRoster_Pilot(0) : 0;
    uint8_t instrument = pilot ? LeadInstruments()[pilot] : 0;
    uint16_t resolved = settings ? settings->Resolve(message, expertMode || instrument != 0) : message;
    *leadInstrument = resolved != message ? instrument : 0;
    return resolved;
}
