/* Called after stock Player_Setup and before the first frame of a mission. */
void VenomN64_PlayerSetup(Player* player) {
    if (!VenomMission_IsEscape()) return;
    if (D_ctx_80177C9C) {
        player->shields = D_ctx_80177C9C - 1;
        gGoldRingCount[0] = D_ctx_80177C94;
        player->arwing.rightWingState = D_ctx_80177CAC;
        player->arwing.leftWingState = D_ctx_80177CB4;
        gRightWingHealth[0] = D_ctx_80177CBC;
        gLeftWingHealth[0] = D_ctx_80177CC4;
    }
    gHitCount = gSavedHitCount = D_ctx_80177CA4;
    VenomMission_InitEscape(player);
    if (VENOM_TEMPLE) gLevelObjects = VenomMission_EscapeObjects();
}

/* Run at the stock object loader selection join before it consumes the list. */
bool VenomN64_SelectObjects(void) {
    if (!VenomN64_InTemple()) return false;
    gLevelObjects = VenomMission_EscapeObjects();
    return true;
}

extern void VenomN64_StockEvents(Actor* actor);
extern void VenomN64_StockIntro(Player* player);
extern void VenomN64_StockDeparture(Player* player);

void VenomN64_Events(Actor* actor) {
    if (VenomMission_IsArena()) VenomMission_ArenaEvents(actor);
    else VenomN64_StockEvents(actor);
}
void VenomN64_Intro(Player* player) {
    if (VenomMission_IsArena()) VenomMission_Intro(player);
    else VenomN64_StockIntro(player);
}
void VenomN64_Departure(Player* player) {
    if (!VenomMission_IsArena()) {
        VenomN64_StockDeparture(player);
        return;
    }
    VenomMission_Departure(player);
    if (gNextGameState == GSTATE_PLAY && gNextLevel == VENOM_ESCAPE_LEVEL &&
        gNextLevelPhase == VENOM_ESCAPE_LEVEL_PHASE) {
        /* Stock Venom transitions stop the persistent engine before Play_Init
           replaces the player and clears its audio source pointers. */
        Audio_StopPlayerNoise(0);
        Audio_KillSfxBySource(player->sfxSource);
    }
}

extern void VenomN64_StockBackdrop(void);
void VenomN64_Backdrop(void) {
    Player* player = &gPlayer[gPlayerNum];
    f32 eyeY = player->cam.eye.y;
    if (VenomMission_IsArena() && gVenomMissionPhase == VENOM_CLOUD_OPENING)
        player->cam.eye.y -= VENOM_CLOUD_ALTITUDE_OFFSET;
    VenomN64_StockBackdrop();
    player->cam.eye.y = eyeY;
}

extern void VenomN64_StockRadioName(void);
void VenomN64_RadioNameDraw(void) {
    const char* name = VenomMission_RadioName(gRadioMsgRadioId);
    if (gGameState != GSTATE_PLAY || name == NULL) {
        VenomN64_StockRadioName();
        return;
    }
    RCP_SetupDL(&gMasterDisp, SETUPDL_76);
    gDPSetPrimColor(gMasterDisp++, 0, 0, 255, 255, 0, 255);
    Graphics_DisplaySmallText(73, 173, 1.0f, 1.0f, (char*)name);
}

extern void VenomN64_StockCarrierInit(Boss*);
extern void VenomN64_StockCarrierUpdate(Boss*);
static s32 sHullRemainder;

void VenomN64_CarrierInit(Boss* carrier) {
    VenomN64_StockCarrierInit(carrier);
    sHullRemainder = 0;
    if (!VenomMission_IsEscape()) return;
    for (s32 i = 1; i <= 3; i++) gBosses[i].health *= 2;
}

void VenomN64_CarrierUpdate(Boss* carrier) {
    // The retail smoke-effect indices and health bar assume a 601-unit hull.
    // Halve damage with a carry so repeated single-point hits still count.
    if (VenomMission_IsEscape() && carrier->dmgType != DMG_NONE &&
        gBosses[1].state && gBosses[2].state && gBosses[3].state) {
        s32 damage = carrier->damage + sHullRemainder;
        carrier->damage = damage / 2;
        sHullRemainder = damage % 2;
    }
    VenomN64_StockCarrierUpdate(carrier);
}
