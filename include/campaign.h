#ifndef CAMPAIGN_H
#define CAMPAIGN_H

#include <stdbool.h>

#ifdef __cplusplus
extern "C" {
#endif

bool Campaign_IsReverse(void);
bool Campaign_IsOriginal(void);
bool Campaign_IsFichinaRematch(void);

enum { PEPPY_BARREL_ROLL_VOICE = 2110 };

#ifdef __cplusplus
}
#endif

#endif
