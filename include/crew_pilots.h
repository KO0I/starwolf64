#ifndef CREW_PILOTS_H
#define CREW_PILOTS_H

#ifdef __cplusplus
extern "C" {
#endif

enum { CREW_ROSTER_SLOTS = 4 };
enum {
    CREW_PILOT_WOLF = 0,
    CREW_PILOT_PANTHER,
    CREW_PILOT_KRYSTAL,
    CREW_PILOT_KAMI,
    CREW_PILOT_BILL = 7,
    CREW_PILOT_KATT,
    CREW_PILOT_VITZY,
    CREW_ROSTER_PILOTS
};
int CrewRoster_Pilot(int slot);

#ifdef __cplusplus
}
#endif

#endif
