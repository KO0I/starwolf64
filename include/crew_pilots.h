#ifndef CREW_PILOTS_H
#define CREW_PILOTS_H

#ifdef __cplusplus
extern "C" {
#endif

enum { CREW_ROSTER_SLOTS = 4, CREW_ROSTER_PILOTS = 7 };
int CrewRoster_Pilot(int slot);

#ifdef __cplusplus
}
#endif

#endif
