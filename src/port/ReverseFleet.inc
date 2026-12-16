// Scope replacements to the object being submitted. The original archive and
// display lists remain usable by versus, the normal campaign and other actors.
#include "reverse_fleet.h"
#include "FleetPalette.h"
#include "SolarShield.h"
#include <map>
#include <string_view>

FleetPaint gFleetPaint = FLEET_NORMAL;

static std::shared_ptr<Ship::IResource> BaseAsset(const char* path);

namespace {
using namespace std::literals;

const char* FighterReplacement(std::string_view name) {
    const auto model = name.substr(name.rfind('/') + 1);
    if (model == "aVenomFighter1DL" || model == "aKaEnemyDL" ||
        model == "aKaEnemyLowPolyDL" || model == "D_BO_6008770")
        return "ast_katina/aKaCornerianFighterDL";
    if (model == "aVenomFighter2DL" || model == "aVenomFighter3DL" ||
        model == "aSzInvaderIIIDL" || model == "D_FO_6006BE0")
        return "ast_corneria/aCoCornerianFighterDL";
    if (model == "aGrangaFighter1DL" || model == "aGrangaFighter2DL" ||
        model == "aSxBorzoiFighterDL")
        return "ast_allies/aBillShipDL";
    if (model == "aKaCornerianFighterDL" || model == "aCoCornerianFighterDL")
        return "ast_katina/aKaEnemyDL";
    return nullptr;
}

// Native 64x32 amber dot matrix, two centered rows on the building marquee.
bool StrikePixel(int x, int y) {
    static constexpr uint8_t glyphs[][7] = {
        {15,16,16,19,17,17,15}, {31,16,16,30,16,16,31}, {17,25,21,19,17,17,17},
        {30,17,17,30,20,18,17}, {14,17,17,31,17,17,17}, {16,16,16,16,16,16,31},
        {15,16,16,14,1,1,30}, {31,4,4,4,4,4,4}, {31,4,4,4,4,4,31}, {17,18,20,24,20,18,17},
    };
    constexpr auto alphabet = "GENRALSTIK"sv;
    auto row = y < 16 ? "GENERAL"sv : "STRIKE"sv;
    int col = x - (32 - int(row.size()) * 4);
    if (col < 0 || size_t(col / 8) >= row.size() || col % 8 >= 5 || (y % 16) >= 14) return false;
    return glyphs[alphabet.find(row[col / 8])][y % 16 / 2] & (16 >> (col % 8));
}

using Pixels = std::vector<uint8_t>;

// The articulated tips use orange metal. Map its highlights to blue while
// retaining the recessed seams and shading on the silver upper panels.
Pixels TripodTexture(std::string_view name, const uint8_t* source, size_t bytes) {
    bool tip = name == "ast_enmy_planet/D_ENMY_PLANET_4001298" || name == "ast_enmy_planet/D_ENMY_PLANET_40066E8";
    if (!tip && name != "ast_enmy_planet/D_ENMY_PLANET_4001698" && name != "ast_enmy_planet/D_ENMY_PLANET_4005E78")
        return {};
    Pixels pixels(bytes);
    for (size_t i = 0; i < bytes; i += 2) {
        int old = (source[i] << 8) | source[i + 1];
        int r = old >> 11, g = (old >> 6) & 31, b = (old >> 1) & 31;
        int gray = (std::min)(31, (r + g + b) * 2 / 5);
        int color = tip ? ((g / 2) << 11) | ((std::min)(31, r / 3 + g / 2) << 6) | (r << 1)
                        : (gray << 11) | (gray << 6) | (gray << 1);
        pixels[i] = color >> 8;
        pixels[i + 1] = (color & 255) | (old & 1);
    }
    return pixels;
}

// Dedicated trim materials. Several hulls use neutral textures for both
// armor and fins, so color alone cannot distinguish those surfaces.
bool BlueTrim(std::string_view path) {
    constexpr std::string_view trim[] = {
        "D_ENMY_PLANET_4001298", "D_ENMY_PLANET_40066E8", // Spy Eye, tank, Firebird
        "aCommanderTex4", "D_ENMY_SPACE_4002E50", "D_ENMY_SPACE_4002C50", // Attackers and Gamma
        "D_CO_60091C8", "D_CO_600E3D8", "D_CO_6021188", // Carrier, Granga, ground units and radar
        "D_ME_6004738", "D_ME_6006738", "D_ME_6004F38", // Crusher armor
        "D_ME_6009C28", "D_ME_6006F38", "D_ME_601A080", // Meteo robots and emplacements
        "D_SX_6023C30", "D_SX_6009548", // Canine, Spy Eye and Spyborg
        "D_SY_600DAC0", "D_SY_60073E0", "D_SY_6014040", // Sector Y ships and robots
        "D_A6_60144D8", "D_A6_6017B20", "D_A6_6009B18", // Frigate, cruiser and station
        "D_KA_60062F8", "D_BO_6008440", // Saucerer and Bolse defenses
        "D_TI1_7004E78", "D_TI1_700E1E8", "D_TI1_7008D10", // Titania bomber, crawler and rover
        "D_MA_600C3E0", // Guillotine housing
        "D_MA_6002078", "D_MA_60027F8", "D_MA_600EF38", // Train and turrets (palettes)
        "D_ZO_6005958", "D_ZO_6003288", "D_ZO_6010E58", "D_ZO_601C8E0",
    };
    auto name = path.substr(path.rfind('/') + 1);
    return std::find(std::begin(trim), std::end(trim), name) != std::end(trim);
}

Pixels PaintTexture(uint64_t hash, FleetPaint paint) {
    const char* path = ResourceGetNameByCrc(hash);
    if (!path) return {};
    std::string_view name(path);
    if (paint == FLEET_LEON && name != "ast_star_wolf/D_STAR_WOLF_F012700") return {};
    if (paint == FLEET_SECTOR_Z && name != "ast_corneria/D_CO_6012640") return {};
    // Scrolling treads and the train's animated cable must keep their live buffers.
    if (name == "ast_corneria/aCoGarudaTracksTex" || name == "ast_macbeth/D_MA_6012C98") return {};
    auto width = ResourceGetTexWidthByCrc(hash);
    auto height = ResourceGetTexHeightByCrc(hash);
    // Indexed hulls (notably Macbeth) use a single row of up to 256 RGBA16 entries.
    bool palette = height == 1 && width <= 256;
    if ((!palette && (width > 128 || height > 128)) || ResourceGetTexSizeByCrc(hash) != width * height * 2u)
        return {};
    auto source = static_cast<const uint8_t*>(ResourceGetDataByCrc(hash));
    if (!source) return {};
    if (paint == FLEET_TRIPOD) return TripodTexture(name, source, width * height * 2);
    if (paint == FLEET_LEON || paint == FLEET_SECTOR_Z || paint == FLEET_SOLAR_FIGHTER || paint == FLEET_SOLAR_HULL) {
        Pixels pixels(width * height * 2);
        for (size_t i = 0; i < pixels.size(); i += 2) {
            uint16_t sourcePixel = (source[i] << 8) | source[i + 1];
            uint16_t color;
            if (paint == FLEET_LEON) color = Fleet_LeonPixel(sourcePixel);
            else if (paint == FLEET_SECTOR_Z) color = Fleet_SectorZPixel(sourcePixel);
            else color = Fleet_SolarPixel(sourcePixel, paint == FLEET_SOLAR_FIGHTER);
            pixels[i] = color >> 8;
            pixels[i + 1] = color & 255;
        }
        return pixels;
    }
    bool trim = paint == FLEET_CORNERIA && BlueTrim(name);
    bool sign = paint == FLEET_CITY && name == "ast_corneria/D_CO_600CBD8";
    bool water = name == "ast_corneria/D_CO_60038F8" || name == "ast_corneria/D_CO_6028A60" ||
                 name == "ast_corneria/D_CO_603EB38";
    const char* donor = "ast_great_fox/D_GREAT_FOX_E0094B0";
    if (paint == FLEET_CITY) {
        donor = water ? "ast_zoness/D_ZO_600D990" : "ast_venom_1/D_VE1_60074E8";
        if (name == "ast_corneria/D_CO_601B6C0" || name == "ast_corneria/D_CO_6028260" ||
            name == "ast_corneria/D_CO_60049F0") donor = "ast_venom_1/D_VE1_6006750";
    } else if (width <= 16) {
        donor = "ast_katina/D_KA_600E7E8";
    } else if (hash & 1) {
        donor = "ast_great_fox/D_GREAT_FOX_E00ACB0";
    }
    auto panel = static_cast<const uint8_t*>(ResourceGetDataByName(donor));
    auto size = ResourceGetTexWidthByName(donor);
    if (!panel || !size || ResourceGetTexSizeByName(donor) != size * size * 2u) return {};
    Pixels pixels(width * height * 2);
    for (int y = 0; y < height; ++y) {
        for (int x = 0; x < width; ++x) {
            int i = 2 * (y * width + x);
            int j = 2 * ((y % size) * size + x % size);
            int old = source[i] * 256 + source[i+1];
            int tile = panel[j] * 256 + panel[j+1];
            int light = ((old >> 11) + ((old >> 6) & 31) + ((old >> 1) & 31)) / 3;
            int color;
            if (sign) {
                color = StrikePixel(x,y) ? 0xfd01 : 0x0843;
            } else if (paint == FLEET_CITY) {
                color = (tile & ~1) | (old & 1);
            } else {
                // Palette indices have no spatial relationship to the hull.
                color = Fleet_CornerianPixel(old, palette ? light : tile >> 11, trim);
            }
            pixels[i] = color >> 8;
            pixels[i+1] = color & 255;
        }
    }
    return pixels;
}

Gfx* FleetDisplayList(Gfx* dl, FleetPaint paint) {
    // Imported skeleton limbs are already resolved pointers. Their first
    // extended command identifies the originating display list.
    if (!dl || (dl[0].words.w0 >> 24) != G_MARKER) return dl;
    uint64_t id = (uint64_t(dl[1].words.w0) << 32) | dl[1].words.w1;
    const char* path = ResourceGetNameByCrc(id);
    if (!path) return dl;
    // The chain links and the center of the spiked ball are flat cutouts.
    // Outlining their rectangular cards would expose the transparent corners.
    if (paint == FLEET_SOLAR_HULL && (path == "ast_zoness/D_ZO_6018660"sv || path == "ast_zoness/D_ZO_6004380"sv))
        return dl;
    // The campaign mod replaces the standard Wolfen with an Arwing.
    // Use the retail geometry for Leon, including his cutscene appearances.
    if (paint == FLEET_LEON) {
        if (path != "ast_allies/aBillShipDL"sv && path != "ast_katina/aKaCornerianFighterDL"sv) return dl;
        path = "ast_star_wolf/aStarWolfStandardShipDL";
        id = ResourceGetCrcByName(path);
    }
    if (paint == FLEET_FIGHTERS || paint == FLEET_CORNERIA || paint == FLEET_SECTOR_Z) {
        if (auto replacement = FighterReplacement(path)) {
            auto model = static_cast<Gfx*>(ResourceGetDataByName(replacement));
            if (!model) return dl;
            if (paint != FLEET_SECTOR_Z) return model;
            dl = model;
            path = replacement;
            id = ResourceGetCrcByName(path);
        } else if (paint == FLEET_SECTOR_Z) {
            return dl;
        }
        if (paint == FLEET_FIGHTERS) return dl;
    }
    using Key = std::pair<FleetPaint, uint64_t>;
    static std::map<Key, std::vector<Gfx>> lists;
    static std::map<Key, Pixels> textures;
    auto [it, inserted] = lists.try_emplace(Key{paint,id});
    auto& list = it->second;
    if (!inserted) return list.empty() ? dl : list.data();
    if (paint == FLEET_LEON) {
        auto ship = BaseAsset(path);
        if (!ship) return dl;
        auto model = static_cast<Gfx*>(ship->GetRawPointer());
        list.assign(model, model + ship->GetPointerSize() / sizeof(Gfx));
    } else {
        if (ResourceGetDataByCrc(id) != dl) return dl;
        list.assign(dl, dl + ResourceGetSizeByCrc(id) / sizeof(Gfx));
    }
    static std::map<uint64_t, SolarShield> shields;
    auto shield = paint == FLEET_SOLAR_HULL ? &shields[id] : nullptr;
    for (size_t i = 0; i + 1 < list.size(); ++i) {
        auto& cmd = list[i].words;
        unsigned op = cmd.w0 >> 24;
        if (shield) {
            if (op == G_VTX_OTR_HASH) {
                auto& arg = list[i + 1].words;
                shield->Load(cmd.w0, cmd.w1, (uint64_t(arg.w0) << 32) | arg.w1);
            } else if (op == uint8_t(G_TRI2) || op == uint8_t(G_TRI1)) {
                if (op == uint8_t(G_TRI2)) shield->Triangle(cmd.w0);
                shield->Triangle(cmd.w1);
            }
        }
        if (op == G_MARKER || op == G_VTX_OTR_HASH || op == G_BRANCH_Z_OTR || op == G_MTX_OTR) {
            ++i;
            continue;
        }
        if (op != G_SETTIMG_OTR_HASH && op != G_DL_OTR_HASH) continue;
        auto& arg = list[++i].words;
        auto hash = (uint64_t(arg.w0) << 32) | arg.w1;
        if (op == G_DL_OTR_HASH) {
            auto child = static_cast<Gfx*>(ResourceGetDataByCrc(hash));
            if (!child) continue;
            cmd.w0 = (cmd.w0 & 0xffffff) | (uint32_t(G_DL) << 24);
            cmd.w1 = uintptr_t(FleetDisplayList(child, paint));
        } else {
            if (((cmd.w0 >> 21) & 7) != G_IM_FMT_RGBA || ((cmd.w0 >> 19) & 3) != G_IM_SIZ_16b) continue;
            auto [tex, fresh] = textures.try_emplace(Key{paint,hash});
            if (fresh) tex->second = PaintTexture(hash, paint);
            if (tex->second.empty()) continue;
            cmd.w0 = (cmd.w0 & 0xffffff) | (uint32_t(G_SETTIMG) << 24);
            cmd.w1 = uintptr_t(tex->second.data());
        }
        arg.w0 = uint32_t(G_RDPPIPESYNC) << 24;
        arg.w1 = 0;
    }
    if (shield) shield->Append(list);
    return list.data();
}
}

// The browser extractor preserves these resources under venom_starfox/.
// Native installs can instead resolve them in the player's base archive.
static std::shared_ptr<Ship::IResource> BaseAsset(const char* path) {
    // LoadResourceProcess resolves by path even with a parent archive.
    // Read the base file directly and retain it for the raw graphics pointers.
    static std::map<std::string, std::shared_ptr<Ship::IResource>, std::less<>> assets;
    if (auto it = assets.find(path); it != assets.end()) return it->second;
    auto manager = Ship::Context::GetInstance()->GetResourceManager();
    auto archives = manager->GetArchiveManager()->GetArchives();
    for (const auto& archive : *archives) {
        if (!archive->HasFile(path)) continue;
        auto file = archive->LoadFile(path);
        if (file) return assets[path] = manager->GetResourceLoader()->LoadResource(path, file, nullptr);
    }
    return nullptr;
}

extern "C" void* Reverse_BaseData(const char* path) {
    auto resource = BaseAsset(path);
    return resource ? resource->GetRawPointer() : nullptr;
}

static Gfx* RivalModel(const char* path) {
    static std::map<std::string, std::vector<Gfx>> models;
    auto& list = models[path];
    if (!list.empty()) return list.data();
    auto resource = BaseAsset(path);
    if (!resource) return nullptr;
    auto data = static_cast<Gfx*>(resource->GetRawPointer());
    list.assign(data, data + resource->GetPointerSize() / sizeof(Gfx));
    for (size_t i = 0; i + 1 < list.size(); ++i) {
        auto& cmd = list[i].words;
        auto op = cmd.w0 >> 24;
        if (op == G_MARKER) { ++i; continue; }
        if (op != G_SETTIMG_OTR_HASH && op != G_VTX_OTR_HASH) continue;
        auto& arg = list[++i].words;
        auto name = ResourceGetNameByCrc((uint64_t(arg.w0) << 32) | arg.w1);
        if (!name) continue;
        auto raw = Reverse_BaseData(name);
        if (!raw) continue;
        if (op == G_VTX_OTR_HASH) {
            cmd.w1 = uintptr_t(raw) + cmd.w1;
        } else {
            cmd.w0 = (cmd.w0 & 0xffffff) | (uint32_t(G_SETTIMG) << 24);
            cmd.w1 = uintptr_t(raw);
            arg.w0 = uint32_t(G_RDPPIPESYNC) << 24;
            arg.w1 = 0;
        }
    }
    return list.data();
}
