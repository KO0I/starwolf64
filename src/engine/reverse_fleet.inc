static FleetPaint Reverse_ActorPaint(const Actor* actor) {
    if (actor->obj.id == OBJ_ACTOR_ZO_CRANE_MAGNET || actor->obj.id == OBJ_ACTOR_SPIKEBALL) {
        return FLEET_SOLAR_HULL;
    }
    if (actor->obj.id == OBJ_ACTOR_EVENT && actor->eventType == EVID_CORNERIAN_FIGHTER) {
        return FLEET_SOLAR_FIGHTER;
    }
    return FLEET_NORMAL;
}

static FleetPaint Reverse_BossPaint(const Boss* boss) {
    return boss->obj.id == OBJ_BOSS_ZO_SARUMARINE ? FLEET_SOLAR_HULL : FLEET_NORMAL;
}
