// Keep retail opponents in the locally extracted base archive. The downloadable
// Star Wolf mod must never include copies of the player's original game assets.
#include <map>
#include <cstring>
#include <unordered_map>

static uint64_t assetHash(const std::string& path) {
    uint64_t value = UINT64_MAX;
    for (unsigned char byte : path) {
        value ^= uint64_t(byte) << 56;
        for (int bit = 0; bit < 8; ++bit)
            value = (value << 1) ^ (value >> 63 ? UINT64_C(0x42F0E1EBA9EA3693) : 0);
    }
    return value;
}

static uint64_t swapWords(uint64_t hash) {
    return (hash << 32) | (hash >> 32);
}

static void preserveReverseAssets() {
    std::map<std::string, std::string> copies;
    int error = 0;
    std::unique_ptr<zip_t, decltype(&zip_discard)> base(zip_open("/output/sf64.o2r", 0, &error), zip_discard);
    if (!base) throw std::runtime_error("Cannot reopen the extracted game");
    const std::string prefix = "venom_starfox/";
    std::unordered_map<uint64_t, std::string> paths;
    std::vector<std::string> pending = {"ast_enmy_planet/D_ENMY_PLANET_40018A0", "ast_common/D_101AED0"};
    for (zip_int64_t i = 0; i < zip_get_num_entries(base.get(), 0); ++i) {
        const char* name = zip_get_name(base.get(), i, 0);
        if (!name) throw std::runtime_error("Unreadable game resource name");
        paths.emplace(assetHash(name), name);
        if (std::string(name).find("ast_radio/gMsg_ID_") == 0)
            copies[prefix + name] = readArchive(base.get(), name);
    }
    // Ship display lists refer to nested resources by CRC64 in either word order.
    while (!pending.empty()) {
        const auto name = pending.back();
        pending.pop_back();
        if (copies.count(prefix + name)) continue;
        auto& bytes = copies[prefix + name];
        bytes = readArchive(base.get(), name);
        for (size_t i = 64; i + 8 <= bytes.size(); i += 4) {
            uint64_t id;
            std::memcpy(&id, bytes.data() + i, sizeof(id));
            auto it = paths.find(id);
            const bool swapped = it == paths.end();
            if (swapped) it = paths.find(swapWords(id));
            if (it == paths.end()) continue;
            pending.push_back(it->second);
            id = assetHash(prefix + it->second);
            if (swapped) id = swapWords(id);
            std::memcpy(bytes.data() + i, &id, sizeof(id));
        }
    }
    for (const char* portrait : {"aFoxPortraitTex","D_1006000","aFalcoPortraitTex","D_10041C0",
                                 "aSlippyPortraitTex","D_100E820","aPeppyPortraitTex","D_100C9E0"}) {
        const std::string path = std::string("ast_common/") + portrait;
        copies[prefix + path] = readArchive(base.get(), path);
    }
    for (auto [alias, path] : std::map<std::string,std::string>{
        {"fox","ast_common/aFoxPortraitTex"}, {"falco","ast_common/aFalcoPortraitTex"},
        {"peppy","ast_common/aPeppyPortraitTex"}, {"slippy","ast_common/aSlippyPortraitTex"},
        {"great_fox","ast_great_fox/aGreatFoxIntactDL"}, {"great_fox_damaged","ast_great_fox/aGreatFoxDamagedDL"}})
        copies["reverse_titania/" + alias] = readArchive(base.get(), path);
    for (const auto& [name, bytes] : copies) {
        auto* source = zip_source_buffer(base.get(), bytes.data(), bytes.size(), 0);
        if (!source || zip_file_add(base.get(), name.c_str(), source, ZIP_FL_ENC_UTF_8) < 0) {
            if (source) zip_source_free(source);
            throw std::runtime_error("Cannot preserve " + name);
        }
    }
    if (zip_close(base.get()) < 0) throw std::runtime_error("Cannot finish reverse campaign assets");
    base.release();
}
