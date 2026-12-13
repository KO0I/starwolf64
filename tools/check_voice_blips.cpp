#include "port/audio/VoiceBlips.h"
#include <cassert>
#include <vector>

int main() {
    std::vector<uint8_t> marker{'B','L','P','1',0,0,0,0,0,0,0,0};
    auto original = VoiceAudio::BlipSettings::Parse(marker.data(), marker.size());
    assert(original && !original->Find(2050));
    marker[4] = 1;
    marker[8] = 1;
    marker.insert(marker.end(), {2,8,0xC0,0x5D});
    auto starwolf = VoiceAudio::BlipSettings::Parse(marker.data(), marker.size());
    assert(starwolf && starwolf->Find(2050)->alternate == 24000);
    assert(starwolf->Find(2050)->role == -1);
    assert(!starwolf->Find(2051));
    assert(!VoiceAudio::BlipSettings::Parse(marker.data(),marker.size()-1));
    marker[3] = '2';
    marker.insert(marker.begin() + 12, {109,110,111,112,113,114,115,116,117,118});
    marker.push_back(3);
    auto crew = VoiceAudio::BlipSettings::Parse(marker.data(), marker.size());
    assert(crew && crew->Find(2050)->role == 3 && crew->Find(2050)->alternate == 24000);
    for (int pilot = 0; pilot < CREW_ROSTER_PILOTS; ++pilot) assert(crew->Instrument(pilot) == 109 + pilot);
    marker.back() = CREW_ROSTER_SLOTS;
    assert(!VoiceAudio::BlipSettings::Parse(marker.data(), marker.size()));
    marker[0] = 'X';
    assert(!VoiceAudio::BlipSettings::Parse(marker.data(),marker.size()));
    assert(!VoiceAudio::BlipSettings::Parse(nullptr,0));
}
