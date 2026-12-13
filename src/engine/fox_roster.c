#include "global.h"
#include "crew_roster.h"
#include <stdio.h>

static const char* sPilotNames[CREW_ROSTER_PILOTS] = {
    "WOLF", "PANTHER", "KRYSTAL", "KAMI", "LEON", "ANDREW", "PIGMA", "BILL", "KATT", "VITZY"
};
static const char* sPilotPaths[CREW_ROSTER_PILOTS] = {
    "wolf", "panther", "krystal", "kami", "leon", "andrew", "pigma", "bill", "katt", "vitzy"
};
static const char* sSlotKeys[CREW_ROSTER_SLOTS] = {
    "gCrewSlot0", "gCrewSlot1", "gCrewSlot2", "gCrewSlot3"
};
static const int sDefaultCrew[CREW_ROSTER_SLOTS] = {
    CREW_PILOT_WOLF, CREW_PILOT_KRYSTAL, CREW_PILOT_KAMI, CREW_PILOT_PANTHER
};

// Runtime role IDs follow the authored Fox, Falco, Peppy, Slippy assets.
// Player preferences and controllers follow Fox, Peppy, Slippy, Falco.
int CrewRoster_SelectionSlot(int role) {
    static const int slots[] = { 0, 3, 1, 2 };
    return slots[role];
}

static int CrewRoster_SelectedPilot(int slot) {
    int fallback = sDefaultCrew[slot];
    int pilot = CVarGetInteger(sSlotKeys[slot], fallback);
    return pilot >= 0 && pilot < CREW_ROSTER_PILOTS ? pilot : fallback;
}

int CrewRoster_Pilot(int role) {
    return CrewRoster_SelectedPilot(CrewRoster_SelectionSlot(role));
}

bool CrewRoster_UsesSmartBombs(int role) {
    return role >= 0 && role < CREW_ROSTER_SLOTS && CrewRoster_Pilot(role) == CREW_PILOT_VITZY;
}

bool CrewRoster_IsVitzyShip(int role) {
    if (role < 0 || role >= CREW_ROSTER_SLOTS) {
        return false;
    }
    int pilot = CrewRoster_Pilot(role);
    return pilot == CREW_PILOT_VITZY || (role == 0 && !gVersusMode && gExpertMode && pilot < CREW_PILOT_BILL);
}

int CrewRoster_Hue(int role) {
    int hue = 0;
    if (role <= 0 || role >= CREW_ROSTER_SLOTS) {
        return 0;
    }
    int slot = CrewRoster_SelectionSlot(role);
    int pilot = CrewRoster_SelectedPilot(slot);
    for (int i = 0; i < slot; i++) {
        hue += CrewRoster_SelectedPilot(i) == pilot;
    }
    return hue;
}

Gfx* CrewRoster_VehicleDL(int slot, const char* asset) {
    int hue = CrewRoster_Hue(slot);
    if (hue != 0) {
        char path[96];
        snprintf(path, sizeof(path), "vehicles/v%d/%s", hue, asset + sizeof("__OTR__") - 1);
        Gfx* painted = ResourceGetDataByName(path);
        if (painted != NULL) {
            return painted;
        }
    }
    return (Gfx*) asset;
}

const char* CrewRoster_Name(int slot) {
    return sPilotNames[CrewRoster_Pilot(slot)];
}

int CrewRoster_Cycle(int role, int direction) {
    int pilot = (CrewRoster_Pilot(role) + direction + CREW_ROSTER_PILOTS) % CREW_ROSTER_PILOTS;
    CVarSetInteger(sSlotKeys[CrewRoster_SelectionSlot(role)], pilot);
    CVarSave();
    return pilot;
}

bool CrewRoster_Ready(void) {
    static int state;
    if (!state) {
        state = ResourceGetDataByName("roster/wolf/v0/skeleton") != NULL ? 1 : -1;
    }
    return state > 0;
}

static void* CrewRoster_Resource(int slot, const char* kind, bool colored) {
    char path[100];
    if (!CrewRoster_Ready()) {
        return NULL;
    }
    if (colored) {
        snprintf(path, sizeof(path), "roster/%s/v%d/%s", sPilotPaths[CrewRoster_Pilot(slot)], CrewRoster_Hue(slot), kind);
    } else {
        snprintf(path, sizeof(path), "roster/%s/%s", sPilotPaths[CrewRoster_Pilot(slot)], kind);
    }
    return ResourceGetDataByName(path);
}

static bool CrewRoster_DrawRig(int slot, int frame, bool running, Matrix* transform, PostLimbDraw post, void* data) {
    Vec3f joints[50];
    Animation* animation = CrewRoster_Resource(slot, running ? "run" : "idle", false);
    Limb** skeleton = CrewRoster_Resource(slot, "skeleton", true);
    if (animation == NULL || skeleton == NULL) {
        return false;
    }
    Animation_GetFrameData(animation, frame % Animation_GetFrameCount(animation), joints);
    Animation_DrawSkeleton(1, skeleton, joints, NULL, post, data, transform);
    return true;
}

bool CrewRoster_Draw(int slot, int frame, bool running, Matrix* transform) {
    return CrewRoster_DrawRig(slot, frame, running, transform, NULL, NULL);
}

static void CrewRoster_Muzzle(s32 limb, Vec3f* rot, void* data) {
    if (limb == 2) {
        Vec3f offset = { 0, 0, 25 };
        Matrix_MultVec3f(gGfxMatrix, &offset, data);
    }
}

bool CrewRoster_DrawGround(int slot, int frame, bool running, Matrix* transform, Vec3f* muzzle) {
    return CrewRoster_DrawRig(slot, frame, running, transform, CrewRoster_Muzzle, muzzle);
}

int CrewRoster_FaceSlot(int face) {
    static const int slots[] = { 0, 1, 3, 2 };
    return face >= FACE_FOX && face <= FACE_PEPPY ? slots[face - FACE_FOX] : -1;
}

Gfx* CrewRoster_Head(int face) {
    int slot = CrewRoster_FaceSlot(face + FACE_FOX);
    return slot >= 0 ? CrewRoster_Resource(slot, "head", true) : NULL;
}

int CrewRoster_StatusSlot(int index) {
    static const int slots[] = { 0, 2, 3, 1 };
    return slots[index];
}

int CrewRoster_PlayerSlot(int playerNum) {
    return CrewRoster_StatusSlot(playerNum);
}

u16* CrewRoster_SlotPortrait(int slot, CrewPortraitFrame frame, u16* fallback) {
    static const char* frames[] = {
        "portrait", "portrait-open", "status", "briefing", "briefing-mouth", "prologue", "expert", "invoice", "signature",
    };
    u16* portrait = CrewRoster_Resource(slot, frames[frame], true);
    return portrait != NULL ? portrait : fallback;
}

bool CrewRoster_DrawGroup(CrewPortraitFrame frame, f32 x, f32 y, int width, int height, const int offsets[CREW_ROSTER_SLOTS]) {
    u16* panels[CREW_ROSTER_SLOTS];
    // The original composite depicts Wolf, Panther, Krystal and Kami in that order.
    bool useOriginalGroup = true;
    for (int slot = 0; slot < CREW_ROSTER_SLOTS; slot++) {
        if (CrewRoster_Pilot(slot) != slot) {
            useOriginalGroup = false;
            break;
        }
    }
    if (useOriginalGroup) {
        return false;
    }
    for (int slot = 0; slot < CREW_ROSTER_SLOTS; slot++) {
        panels[slot] = CrewRoster_SlotPortrait(slot, frame, NULL);
        if (panels[slot] == NULL) {
            return false;
        }
    }
    for (int slot = 0; slot < CREW_ROSTER_SLOTS; slot++) {
        Lib_TextureRect_RGBA16(&gMasterDisp, panels[slot], width, height, x + offsets[slot], y, 1.0f, 1.0f);
    }
    return true;
}

u16* CrewRoster_Portrait(int character) {
    static const int characters[4][3] = {
        { RCID_FOX, RCID_FOX_RED, RCID_FOX_EXPERT },
        { RCID_FALCO, RCID_FALCO_RED, -1 },
        { RCID_PEPPY, RCID_PEPPY_RED, -1 },
        { RCID_SLIPPY, RCID_SLIPPY_RED, -1 }
    };
    for (int slot = 0; slot < 4; slot++) {
        for (int i = 0; i < 3; i++) {
            int base = characters[slot][i];
            if (base >= 0 && (character == base || character == base + 1)) {
                return CrewRoster_SlotPortrait(slot, character == base ? CREW_PORTRAIT_CLOSED : CREW_PORTRAIT_TALKING, NULL);
            }
        }
    }
    return NULL;
}

#ifdef __EMSCRIPTEN__
int Title_GetRosterSelection(void);
void CrewRoster_GetStatus(double* state) {
    for (int i = 0; i < 4; i++) {
        int role = CrewRoster_PlayerSlot(i);
        state[i] = CrewRoster_Pilot(role);
        state[4 + i] = CrewRoster_Hue(role);
    }
    state[8] = CrewRoster_Ready();
    state[9] = Title_GetRosterSelection();
}
#endif
