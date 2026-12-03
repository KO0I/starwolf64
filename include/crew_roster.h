#ifndef CREW_ROSTER_H
#define CREW_ROSTER_H

#include "gfx.h"

enum { CREW_ROSTER_SLOTS = 4, CREW_ROSTER_PILOTS = 7 };
int CrewRoster_Pilot(int slot);
int CrewRoster_Hue(int slot);
const char* CrewRoster_Name(int slot);
int CrewRoster_Cycle(int slot, int direction);
bool CrewRoster_Ready(void);
bool CrewRoster_Draw(int slot, int frame, bool running, Matrix* transform);
bool CrewRoster_DrawGround(int slot, int frame, bool running, Matrix* transform, Vec3f* muzzle);
Gfx* CrewRoster_Head(int face);
u16* CrewRoster_Portrait(int character);

#endif
