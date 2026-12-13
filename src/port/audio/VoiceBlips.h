#pragma once
#include <stdint.h>

// Channel 15 uses ports 0 and 1 for playback, 4–6 for the message, and clears 7 on dispatch.
enum { VOICE_BLIPS_INSTRUMENT_PORT = 3 };

#ifdef __cplusplus
#include "crew_pilots.h"
#include <algorithm>
#include <array>
#include <cstddef>
#include <optional>
#include <utility>
#include <vector>

namespace VoiceAudio {
class BlipSettings {
  public:
    struct Route {
        uint16_t message, alternate;
        int role;
    };

  private:
    std::vector<Route> routes;
    std::array<uint8_t, CREW_ROSTER_PILOTS> instruments{};

  public:
    static std::optional<BlipSettings> Parse(const uint8_t* data, size_t size) {
        if (!data || size < 12 || data[0] != 'B' || data[1] != 'L' || data[2] != 'P' ||
            (data[3] != '1' && data[3] != '2')) return std::nullopt;
        auto word = [&](size_t at) {
            return uint32_t(data[at]) | uint32_t(data[at + 1]) << 8 |
                uint32_t(data[at + 2]) << 16 | uint32_t(data[at + 3]) << 24;
        };
        BlipSettings settings;
        const bool crew = data[3] == '2';
        const size_t header = 12 + (crew ? settings.instruments.size() : 0);
        const size_t stride = crew ? 5 : 4;
        const uint32_t mode = word(4), count = word(8);
        if (mode > 1 || count > 1000 || size != header + size_t(count) * stride || (!mode && (count || crew)))
            return std::nullopt;
        if (crew) {
            std::copy_n(data + 12, settings.instruments.size(), settings.instruments.begin());
            for (auto instrument : settings.instruments)
                if (!instrument || instrument >= 123) return std::nullopt;
        }
        for (size_t at = header; at < size; at += stride) {
            const auto id = uint16_t(data[at] | uint16_t(data[at + 1]) << 8);
            const auto alternate = uint16_t(data[at + 2] | uint16_t(data[at + 3]) << 8);
            const int role = crew ? data[at + 4] : -1;
            if (id < 4 || id == 1000 || id >= 24000 || alternate < 24000 || alternate >= 25000 ||
                role >= CREW_ROSTER_SLOTS || (!settings.routes.empty() && id <= settings.routes.back().message))
                return std::nullopt;
            settings.routes.push_back({id, alternate, role});
        }
        return settings;
    }

    const Route* Find(uint16_t message) const {
        auto it = std::lower_bound(routes.begin(), routes.end(), message,
            [](const Route& route, uint16_t id) { return route.message < id; });
        return it != routes.end() && it->message == message ? &*it : nullptr;
    }

    uint8_t Instrument(int pilot) const { return instruments.at(pilot); }
};
}
extern "C" {
#endif
int VoiceBlips_IsActive(void);
void VoiceBlips_ClearNarration(void);
uint16_t VoiceBlips_ResolveVoice(uint16_t message, int expertMode, uint8_t* leadInstrument);
#ifdef __cplusplus
}
#endif
