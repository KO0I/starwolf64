/* Full retail Venom 1, traversed from the temple corridor to its original start. */
#include "venom_course_data.inc"

f32 gVenomEscapeLength;
s32 gVenomEscapeObjectCount;
static bool VenomN64_InTemple(void) {
    return VENOM_TEMPLE && VenomMission_IsEscape();
}

void Reverse_OriginalLoadLevelObjects(void);
void Reverse_OriginalUpdatePath(Player*);
void VenomN64_StockTempleEntrance(Scenery*);
void VenomN64_StockGolemechDying(Boss*);

typedef struct {
    f32 end;
    s16 incoming, left, middle, right;
} ReverseJunction;

/* Original forward endpoints, then mirrored lane centers. Straight exits are
   retained where a merge had an existing center lane. */
static const ReverseJunction sJunctions[] = {
    {145000.203125f, 0, -4200, 0, 4200},
    {122282.5f, 0, -1400, -1400, 1400},
    {117455.5f, -4200, -2800, -2800, -2800},
    {117455.5f, -1400, -2800, -2800, 0},
    {117455.5f, 1400, 2800, 2800, 2800},
    {117455.5f, 4200, 2800, 2800, 2800},
    {102333.5f, -2800, -4200, -4200, -1400},
    {102333.5f, 0, -1400, -1400, -1400},
    {102333.5f, 2800, 1400, 1400, 4200},
    {90376.5f, -4200, -2800, -2800, -2800},
    {90376.5f, -1400, -2800, -2800, 0},
    {90376.5f, 1400, 0, 0, 0},
    {90376.5f, 4200, 2800, 2800, 2800},
    {78427.5f, -2800, -1400, -1400, -1400},
    {78427.5f, 0, -1400, -1400, 1400},
    {78427.5f, 2800, 1400, 1400, 1400},
    {67878.5f, -1400, 0, 0, 0},
    {67878.5f, 1400, 0, 0, 0},
};
static s32 sJunction;

ObjectInit* VenomMission_EscapeObjects(void) {
    gVenomEscapeObjectCount = ARRAY_COUNT(sCourseObjects) - 1;
    gVenomEscapeLength = COURSE_ENDPOINT + 6000;
    return sCourseObjects;
}

void VenomMission_InitEscape(Player* player) {
    if (!VENOM_TEMPLE) {
        VenomN64_InitCity(player);
        return;
    }
    gVenomMissionPhase = VENOM_ESCAPE;
    VenomMission_EscapeObjects();
    sJunction = 0;
    player->state = PLAYERSTATE_ACTIVE;
    player->pos.x = player->xPath = player->xPathTarget = player->yRot_114 = 0;
    player->pos.y = 350;
    player->pos.z = player->trueZpos = player->zPath = gPathProgress = 0;
    player->rot.x = player->rot.y = player->rot.z = 0;
    player->baseSpeed = gArwingSpeed;
    player->mercyTimer = 90;
    gLoadLevelObjects = true;
    gDrawGround = gDrawBackdrop = false;
    gGroundClipMode = 1;
    gFillScreenAlphaTarget = 0;
    gFillScreenAlphaStep = 16;
    gSavedPathProgress = 0;
    gSavedObjectLoadIndex = gObjectLoadIndex = 0;
    gLevelStartStatusScreenTimer = 0;
    Camera_UpdateArwingOnRails(player);
}

void Reverse_LoadLevelObjects(void) {
    if (!VenomN64_InTemple()) { Reverse_OriginalLoadLevelObjects(); return; }
    gLevelObjects = sCourseObjects;
    while (gObjectLoadIndex < ARRAY_COUNT(sCourseObjects) - 1) {
        s32 index = gObjectLoadIndex;
        ObjectInit* obj = &sCourseObjects[index];
        if (obj->zPos1 > gPathProgress + 200) break;
        gObjectLoadIndex++;
        /* Branch metadata is separate from the rotated actor orientation. */
        s32 branch = sCourseBranch[index];
        if ((branch > 0 && obj->xPos <= gPlayer[0].xPath) ||
            (branch < 0 && obj->xPos >= gPlayer[0].xPath)) continue;
        f32 side = gPlayer[0].pathChangeTimer ? 10000 : 3500;
        Object_Load(obj, side, -side, 3500, -3500);
    }
}

void Reverse_UpdatePath(Player* player) {
    s32 boss = gBossActive;
    /* The full authored corridor exceeds the retail non-boss wrap distance. */
    if (VenomN64_InTemple()) gBossActive = true;
    Reverse_OriginalUpdatePath(player);
    gBossActive = boss;
}

void VenomMission_UpdateEscape(void) {
    if (!VenomN64_InTemple() || gPlayer[0].state != PLAYERSTATE_ACTIVE) return;
    Player* p = &gPlayer[0];
    bool outside = gPathProgress >= COURSE_TEMPLE_EXIT;
    gDrawGround = gDrawBackdrop = outside;
    gGroundClipMode = outside ? 0 : 1;
    while (sJunction < ARRAY_COUNT(sJunctions) &&
           gPathProgress >= COURSE_ENDPOINT - sJunctions[sJunction].end) {
        f32 endpoint = sJunctions[sJunction].end;
        s32 selected = -1;
        for (; sJunction < ARRAY_COUNT(sJunctions) && sJunctions[sJunction].end == endpoint; sJunction++) {
            if (fabsf(p->xPathTarget - sJunctions[sJunction].incoming) < 100) selected = sJunction;
        }
        if (selected >= 0) {
            const ReverseJunction* j = &sJunctions[selected];
            f32 offset = p->pos.x - p->xPath;
            f32 target = offset < -100 ? j->left : offset > 100 ? j->right : j->middle;
            f32 delta = target - p->xPath;
            p->xPathTarget = target;
            p->pathStep = 0;
            p->pathChangeTimer = fabsf(delta) * .05f;
            p->pathChangeYaw = delta > 0 ? -30 : delta < 0 ? 30 : 0;
        }
    }
    if (gPathProgress >= gVenomEscapeLength && !gBossActive) {
        gVenomMissionPhase = VENOM_CLEAR;
        VenomN64_FinishEscape();
    }
}

void VenomN64_TempleEntrance(Scenery* scenery) {
    if (!VenomN64_InTemple()) VenomN64_StockTempleEntrance(scenery);
}

void VenomN64_GolemechDying(Boss* boss) {
    if (!VenomN64_InTemple()) { VenomN64_StockGolemechDying(boss); return; }
    boss->obj.pos.z = gPlayer[0].pos.z;
    if (boss->timer_052 <= 0 && gPlayer[0].state == PLAYERSTATE_ACTIVE) {
        Object_Kill(&boss->obj, boss->sfxSource);
        gBossActive = gShowBossHealth = false;
        AUDIO_PLAY_BGM(NA_BGM_STAGE_VE1);
    }
}
