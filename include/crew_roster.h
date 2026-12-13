#ifndef CREW_ROSTER_H
#define CREW_ROSTER_H

#include "gfx.h"
#include "sf64object.h"
#include "crew_pilots.h"
int CrewRoster_Hue(int slot);
const char* CrewRoster_Name(int slot);
int CrewRoster_Cycle(int slot, int direction);
bool CrewRoster_Ready(void);
bool CrewRoster_Draw(int slot, int frame, bool running, Matrix* transform);
bool CrewRoster_DrawGround(int slot, int frame, bool running, Matrix* transform, Vec3f* muzzle);
int CrewRoster_FaceSlot(int face);
bool CrewRoster_DrawShip(int slot);
bool CrewRoster_UsesSmartBombs(int role);
bool CrewRoster_IsVitzyShip(int slot);
Gfx* CrewRoster_VehicleDL(int slot, const char* asset);
int CrewRoster_ActorShipSlot(const Actor* actor);
Gfx* CrewRoster_Head(int face);
u16* CrewRoster_Portrait(int character);
// Status panels and versus screens list Fox, Peppy, Slippy, Falco.
int CrewRoster_StatusSlot(int index);
int CrewRoster_PlayerSlot(int playerNum);
int CrewRoster_SelectionSlot(int role);
typedef enum {
    CREW_PORTRAIT_CLOSED,
    CREW_PORTRAIT_TALKING,
    CREW_PORTRAIT_STATUS,
    CREW_PORTRAIT_BRIEFING,
    CREW_PORTRAIT_BRIEFING_MOUTH,
    CREW_PORTRAIT_PROLOGUE,
    CREW_PORTRAIT_EXPERT,
    CREW_PORTRAIT_INVOICE,
    CREW_PORTRAIT_SIGNATURE,
} CrewPortraitFrame;
u16* CrewRoster_SlotPortrait(int slot, CrewPortraitFrame frame, u16* fallback);
bool CrewRoster_DrawGroup(CrewPortraitFrame frame, f32 x, f32 y, int width, int height, const int offsets[CREW_ROSTER_SLOTS]);

#endif
