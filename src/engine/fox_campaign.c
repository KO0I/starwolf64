#include "global.h"
#include "campaign.h"

bool Campaign_IsOriginal(void) {
    return CVarGetInteger("gOriginalCampaign", 0) != 0;
}

bool Campaign_IsReverse(void) {
    return !Campaign_IsOriginal() && CVarGetInteger("gReverseCampaign", 0) != 0;
}

bool Campaign_IsFichinaRematch(void) {
    return gCurrentLevel == LEVEL_FORTUNA && !gVersusMode && Campaign_IsReverse();
}
