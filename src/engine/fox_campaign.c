#include "global.h"
#include "campaign.h"

bool Campaign_IsOriginal(void) {
    return CVarGetInteger("gOriginalCampaign", 0) != 0;
}
