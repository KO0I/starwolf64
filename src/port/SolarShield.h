#pragma once

#include <cmath>
#include <vector>

// Read the imported F3DEX triangles once, before the renderer caches vertex
// addresses in the command stream. Each limb keeps its own shield geometry.
class SolarShield {
    const Vtx* slots[32]{};
    std::vector<Vtx> vertices;

    static float Distance(const Vtx& a, const Vtx& b) {
        auto p = a.v.ob;
        auto q = b.v.ob;
        return std::hypot(float(p[0]-q[0]), float(p[1]-q[1]), float(p[2]-q[2]));
    }

public:
    void Load(uint32_t command, uintptr_t offset, uint64_t hash) {
        unsigned count = (command >> 12) & 255;
        unsigned end = (command >> 1) & 127;
        if (end > 32 || count > end) return;
        auto data = static_cast<const uint8_t*>(ResourceGetDataByCrc(hash));
        auto size = ResourceGetSizeByCrc(hash);
        // The original campaign may have rendered this limb earlier.
        if (offset > 0xfffff) offset -= uintptr_t(data);
        if (!data || offset > size || count * sizeof(Vtx) > size - offset) return;
        auto v = reinterpret_cast<const Vtx*>(data + offset);
        for (unsigned i = 0; i < count; ++i) slots[end-count+i] = v + i;
    }

    void Triangle(uint32_t command) {
        const Vtx* p[3];
        for (int i = 0; i < 3; ++i) {
            unsigned index = (command >> (17 - i * 8)) & 127;
            if (index >= 32 || !slots[index]) return;
            p[i] = slots[index];
        }
        // Inset toward the incenter for a constant-width glow even on long,
        // narrow panels. Fade to transparent across the three edge strips.
        float a = Distance(*p[1], *p[2]), b = Distance(*p[2], *p[0]), c = Distance(*p[0], *p[1]);
        float s = (a + b + c) * 0.5f;
        if (s <= a || s <= b || s <= c) return;
        float radius = std::sqrt((s-a) * (s-b) * (s-c) / s);
        float inset = (std::min)(1.0f, 3.6f / radius);
        float center[3];
        for (int j = 0; j < 3; ++j) {
            center[j] = (a*p[0]->v.ob[j] + b*p[1]->v.ob[j] + c*p[2]->v.ob[j]) / (2*s);
        }
        for (auto point : p) {
            Vtx edge{}, inner{};
            for (int j = 0; j < 3; ++j) {
                float x = edge.v.ob[j] = point->v.ob[j];
                inner.v.ob[j] = std::lround(x + inset * (center[j] - x));
            }
            edge.v.cn[0] = 196;
            edge.v.cn[1] = 90;
            edge.v.cn[2] = edge.v.cn[3] = 255;
            inner.v.cn[0] = 96;
            inner.v.cn[2] = 255;
            vertices.push_back(edge);
            vertices.push_back(inner);
        }
    }

    void Append(std::vector<Gfx>& list) {
        if (vertices.empty() || uint8_t(list.back().words.w0 >> 24) != uint8_t(G_ENDDL)) return;
        list.pop_back();
        gDPPipeSync(&list.emplace_back());
        gDPSetCycleType(&list.emplace_back(), G_CYC_1CYCLE);
        gSPClearGeometryMode(&list.emplace_back(), G_LIGHTING | G_FOG);
        gSPSetGeometryMode(&list.emplace_back(), G_SHADE | G_SHADING_SMOOTH | G_ZBUFFER);
        // Scale the cached edge gradient by the current shield opacity.
        gDPSetCombineLERP(&list.emplace_back(), 0, 0, 0, SHADE, SHADE, 0, ENVIRONMENT, 0,
                          0, 0, 0, SHADE, SHADE, 0, ENVIRONMENT, 0);
        gDPSetRenderMode(&list.emplace_back(), G_RM_AA_ZB_XLU_DECAL, G_RM_AA_ZB_XLU_DECAL2);
        for (size_t i = 0; i < vertices.size(); i += 6) {
            __gSPVertex(&list.emplace_back(), vertices.data() + i, 6, 0);
            gSP2Triangles(&list.emplace_back(), 0, 2, 3, 0, 0, 3, 1, 0);
            gSP2Triangles(&list.emplace_back(), 2, 4, 5, 0, 2, 5, 3, 0);
            gSP2Triangles(&list.emplace_back(), 4, 0, 1, 0, 4, 1, 5, 0);
        }
        gSPEndDisplayList(&list.emplace_back());
    }
};
