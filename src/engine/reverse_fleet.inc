// Choose paint by role. Art is shared between the two sides, including the
// tanks defending Bolse and the fighters in Katina's opening formation.
static FleetPaint Reverse_ActorPaint(const Actor* actor) {
    switch (actor->obj.id) {
        case OBJ_ACTOR_ALLRANGE:
            if (actor->aiType == AI360_BILL) return FLEET_LEON;
            if (actor->aiType == AI360_MISSILE) return FLEET_CORNERIA;
            if (actor->aiType < AI360_ENEMY || actor->aiType >= AI360_GREAT_FOX) return FLEET_NORMAL;
            return gCurrentLevel == LEVEL_VENOM_ANDROSS ? FLEET_CORNERIA : FLEET_FIGHTERS;
        case OBJ_ACTOR_CUTSCENE:
            switch (actor->animFrame) {
                case ACTOR_CS_CORNERIAN_FIGHTER:
                    if (gCurrentLevel == LEVEL_KATINA &&
                        ((actor->index == 4 && gPlayer[0].state == PLAYERSTATE_LEVEL_INTRO) ||
                         (actor->index == 3 && gPlayer[0].state == PLAYERSTATE_LEVEL_COMPLETE))) return FLEET_LEON;
                    return FLEET_FIGHTERS;
                case ACTOR_CS_KA_ENEMY: case ACTOR_CS_SZ_INVADER: case ACTOR_CS_32:
                    return FLEET_FIGHTERS;
                case ACTOR_CS_COMMANDER: case ACTOR_CS_COMMANDER_GLOW:
                case ACTOR_CS_SY_SHIP_1_SHRINK: case ACTOR_CS_SY_SHIP_1: case ACTOR_CS_SY_SHIP_2:
                case ACTOR_CS_SY_ROBOT: case ACTOR_CS_40:
                    return FLEET_CORNERIA;
                default: return FLEET_NORMAL;
            }
        case OBJ_ACTOR_EVENT:
            switch (actor->eventType) {
                case EVID_BILL: return FLEET_LEON;
                case EVID_TRIPOD: return FLEET_TRIPOD;
                case EVID_VENOM_FIGHTER_1: case EVID_VENOM_FIGHTER_2: case EVID_VENOM_FIGHTER_3:
                case EVID_GRANGA_FIGHTER_1: case EVID_GRANGA_FIGHTER_2: case EVID_SX_BORZOI_FIGHTER:
                case EVID_CORNERIAN_FIGHTER:
                    return FLEET_FIGHTERS;
                case EVID_ATTACKER_1: case EVID_ATTACKER_2: case EVID_ATTACKER_3:
                case EVID_SPY_EYE: case EVID_COMMANDER: case EVID_FIREBIRD: case EVID_SPIDER:
                case EVID_GAMMA_ON: case EVID_GAMMA_OFF: case EVID_KILLER_BEE:
                case EVID_SPACE_MINE: case EVID_VENOM_TANK: case EVID_TI_BOMBER:
                case EVID_ME_FLIP_BOT: case EVID_ME_ROCK_GULL: case EVID_200:
                case EVID_SX_SPY_EYE: case EVID_SX_CANINE: case EVID_SX_WARP_ENMY:
                case EVID_SX_LASER: case EVID_SX_WATCH_POST: case EVID_SX_SPACE_MINE:
                case EVID_ZERAM_CLASS_CRUISER: case EVID_A6_HARLOCK_FRIGATE: case EVID_CRUISER_GUN:
                case EVID_A6_UMBRA_STATION: case EVID_A6_NINJIN_MISSILE: case EVID_A6_ROCKET:
                case EVID_ZO_PATROL_BOAT: case EVID_SARUMARINE_PERISCOPE: case EVID_ZO_BIRD:
                case EVID_MA_LASER_TURRET: case EVID_MA_RAILROAD_CART:
                case EVID_MA_GUILLOTINE_1: case EVID_MA_GUILLOTINE_2: case EVID_VE1_BLOCKER:
                case EVID_SY_SARUZIN: case EVID_SY_LASER_TURRET: case EVID_SY_SHIP_MISSILE:
                case EVID_SY_SHIP_1: case EVID_SY_SHIP_2: case EVID_SY_SHIP_3: case EVID_SY_SHIP_4:
                case EVID_SY_SHIP_3_2: case EVID_SY_SHIP_DESTROYED: case EVID_SY_SHIP_4_DESTROYED:
                case EVID_SY_SHIP_2_SPRITE: case EVID_SY_SHIP_3_SPRITE: case EVID_SY_SHIP_WINDOWS:
                case EVID_SY_ROBOT_1: case EVID_SY_ROBOT_2: case EVID_SY_ROBOT_3: case EVID_SY_ROBOT_4:
                case EVID_SY_ROBOT_SPRITE_SIDE: case EVID_SY_ROBOT_SPRITE_FRONT:
                    return FLEET_CORNERIA;
                default: return FLEET_NORMAL;
            }
        case OBJ_ACTOR_MISSILE_SEEK_TEAM: case OBJ_ACTOR_MISSILE_SEEK_PLAYER:
            // These slots also fly Granga fighters, which already have a replacement.
            if (actor->eventType == 1 && gCurrentLevel != LEVEL_AREA_6) return FLEET_FIGHTERS;
            return FLEET_CORNERIA;
        case OBJ_ACTOR_CO_GARUDA_1: case OBJ_ACTOR_CO_GARUDA_2: case OBJ_ACTOR_CO_GARUDA_3:
        case OBJ_ACTOR_CO_GARUDA_DESTROY: case OBJ_ACTOR_CO_SKIBOT: case OBJ_ACTOR_CO_MOLE_MISSILE:
        case OBJ_ACTOR_CO_RADAR: case OBJ_ACTOR_SY_ROBOT:
        case OBJ_ACTOR_ME_LASER_CANNON_1: case OBJ_ACTOR_ME_LASER_CANNON_2:
        case OBJ_ACTOR_ME_MORA: case OBJ_ACTOR_ME_METEO_BALL: case OBJ_ACTOR_ME_HOPBOT:
        case OBJ_ACTOR_MA_LOCOMOTIVE: case OBJ_ACTOR_207: case OBJ_ACTOR_MA_TRAIN_CAR_1:
        case OBJ_ACTOR_MA_TRAIN_CAR_2: case OBJ_ACTOR_MA_TRAIN_CAR_3: case OBJ_ACTOR_MA_TRAIN_CAR_4:
        case OBJ_ACTOR_MA_TRAIN_CAR_5: case OBJ_ACTOR_MA_TRAIN_CAR_6: case OBJ_ACTOR_MA_TRAIN_CAR_7:
        case OBJ_ACTOR_MA_BOMBDROP: case OBJ_ACTOR_MA_SPEAR: case OBJ_ACTOR_MA_SHOCK_BOX:
        case OBJ_ACTOR_TI_LANDMINE: case OBJ_ACTOR_TI_DESERT_ROVER: case OBJ_ACTOR_TI_DESERT_CRAWLER:
        case OBJ_ACTOR_TI_DELPHOR: case OBJ_ACTOR_TI_DELPHOR_HEAD: case OBJ_ACTOR_TI_BOMB:
        case OBJ_ACTOR_TI_RASCO: case OBJ_ACTOR_TI_FEKUDA:
        case OBJ_ACTOR_ZO_BIRD: case OBJ_ACTOR_ZO_DODORA: case OBJ_ACTOR_ZO_FISH:
        case OBJ_ACTOR_ZO_Z_GULL: case OBJ_ACTOR_ZO_TROIKA: case OBJ_ACTOR_ZO_SHRIMP:
        case OBJ_ACTOR_ZO_OBNEMA: case OBJ_ACTOR_ZO_MINE: case OBJ_ACTOR_ZO_BARRIER:
        case OBJ_ACTOR_ZO_TANKER: case OBJ_ACTOR_ZO_RADARBUOY: case OBJ_ACTOR_ZO_SUPPLYCRANE:
        case OBJ_ACTOR_ZO_CRANE_MAGNET: case OBJ_ACTOR_ZO_SEARCHLIGHT:
        case OBJ_ACTOR_BO_SHIELD_REACTOR: case OBJ_ACTOR_BO_LASER_CANNON:
        case OBJ_ACTOR_VE1_MONKEY_STATUE: case OBJ_ACTOR_AND_LASER_EMITTER:
            return FLEET_CORNERIA;
        default: return FLEET_NORMAL;
    }
}

static FleetPaint Reverse_BossPaint(const Boss* boss) {
    switch (boss->obj.id) {
        case OBJ_BOSS_CO_GRANGA: case OBJ_BOSS_CO_CARRIER: case OBJ_BOSS_CO_CARRIER_LEFT:
        case OBJ_BOSS_CO_CARRIER_UPPER: case OBJ_BOSS_CO_CARRIER_BOTTOM:
        case OBJ_BOSS_KA_SAUCERER: case OBJ_BOSS_ME_CRUSHER: case OBJ_BOSS_ME_CRUSHER_SHIELD:
        case OBJ_BOSS_A6_GORGON: case OBJ_BOSS_SX_SPYBORG: case OBJ_BOSS_SX_SPYBORG_LEFT_ARM:
        case OBJ_BOSS_SX_SPYBORG_RIGHT_ARM: case OBJ_BOSS_SY_SHOGUN: case OBJ_BOSS_ZO_SARUMARINE:
        case OBJ_BOSS_BO_BASE_CORE: case OBJ_BOSS_SO_VULKAIN: case OBJ_BOSS_VE1_GOLEMECH:
            return FLEET_CORNERIA;
        // Includes Goras, the Aquas survey subjects and the bases we defend.
        default: return FLEET_NORMAL;
    }
}

static FleetPaint Reverse_SceneryPaint(s32 id) {
    switch (id) {
        case OBJ_SCENERY_SY_SHIP_1: case OBJ_SCENERY_SY_SHIP_2: case OBJ_SCENERY_SY_SHIP_3:
        case OBJ_SCENERY_SY_SHIP_4: case OBJ_SCENERY_SY_SHIP_3_DESTROYED: case OBJ_SCENERY_SY_SHIP_2_DESTROYED:
        case OBJ_SCENERY_SY_SHIP_DEBRIS: case OBJ_SCENERY_SY_SHIP_WINDOWS: case OBJ_SCENERY_SY_SHIP_MISSILE:
        case OBJ_SCENERY_SY_SHOGUN_SHIP: case OBJ_SCENERY_MA_GUILLOTINE:
            return FLEET_CORNERIA;
        default: return VenomMission_IsEscape() ? FLEET_CITY : FLEET_NORMAL;
    }
}
