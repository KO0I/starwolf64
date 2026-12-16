// The Solar scripts also create birds from invisible trigger actors. Take over
// after script initialization so these waves keep their timing and item drops.
enum { SOLAR_CLIMB_FRAMES = 40, SOLAR_PASS_FRAMES = 150 };

static bool Solar_IsFighter(const Actor* actor) {
    return actor->obj.status == OBJ_ACTIVE && actor->obj.id == OBJ_ACTOR_EVENT &&
           actor->eventType == EVID_CORNERIAN_FIGHTER;
}

static void Solar_UpdateEmber(Object* obj) {
    Effect* ember = (Effect*) obj;
    Actor* target = &gActors[ember->unk_48];
    if (!ember->timer_50 || !Solar_IsFighter(target)) {
        Object_Kill(obj, ember->sfxSource);
        return;
    }

    f32 dx = target->obj.pos.x - obj->pos.x;
    f32 dy = target->obj.pos.y - obj->pos.y;
    f32 dz = target->obj.pos.z - obj->pos.z;
    f32 distance = sqrtf(SQ(dx) + SQ(dy) + SQ(dz));
    if (distance < 125.0f) {
        // Leave a simultaneous player hit intact.
        if (target->dmgType == DMG_NONE) {
            target->dmgType = DMG_BEAM;
            target->dmgSource = 0;
            target->damage = 15;
            target->hitPos = obj->pos;
        }
        Object_Kill(obj, ember->sfxSource);
        return;
    }
    f32 speed = 115.0f / distance;
    ember->vel = (Vec3f) { dx * speed, dy * speed, dz * speed - gPathVelZ };
    ember->obj.rot.z += 12.0f;
}

static void Solar_SpitEmber(Actor* bird) {
    Actor* target = NULL;
    f32 nearest = SQ(6500.0f);
    for (s32 i = 0; i < ARRAY_COUNT(gActors); i++) {
        Actor* actor = &gActors[i];
        if (!Solar_IsFighter(actor) || actor->obj.pos.z >= bird->obj.pos.z) continue;
        f32 distance = SQ(actor->obj.pos.x - bird->obj.pos.x) + SQ(actor->obj.pos.y - bird->obj.pos.y) +
                       SQ(actor->obj.pos.z - bird->obj.pos.z);
        if (distance < nearest) {
            nearest = distance;
            target = actor;
        }
    }
    if (!target) return;

    for (s32 i = ARRAY_COUNT(gEffects) - 1; i >= 0; i--) {
        Effect* ember = &gEffects[i];
        if (ember->obj.status != OBJ_FREE) continue;
        Effect_Initialize(ember);
        ember->obj.status = OBJ_ACTIVE;
        ember->obj.id = OBJ_EFFECT_392;
        ember->obj.pos = bird->obj.pos;
        ember->obj.pos.z -= 100.0f;
        Object_SetInfo(&ember->info, ember->obj.id);
        ember->info.action = Solar_UpdateEmber;
        ember->info.damage = 0;
        ember->info.unk_16 = 1; // Ignore the bomb response for hostile prominences.
        ember->unk_48 = target->index;
        ember->timer_50 = 60;
        ember->scale2 = 5.0f;
        ember->unk_44 = 255;
        Solar_UpdateEmber(&ember->obj);
        return;
    }
}

static void Solar_UpdatePair(Object* obj) {
    Actor* actor = (Actor*) obj;
    bool bird = actor->eventType == EVID_FIREBIRD;
    s32 age = actor->counter_04E++;
    if (gKillEventActors || gPlayer[0].state == PLAYERSTATE_LEVEL_COMPLETE || age >= SOLAR_PASS_FRAMES) {
        Object_Kill(obj, actor->sfxSource);
        return;
    }

    // Opposite passes relative to the moving camera. Both level out as
    // they enter the flight corridor, then bank apart.
    f32 direction = bird ? -1.0f : 1.0f;
    f32 climb = (age < SOLAR_CLIMB_FRAMES) ? (SOLAR_CLIMB_FRAMES - age) * actor->fwork[0] : 0.0f;
    actor->vel.y = -direction * climb;
    actor->vel.z = direction * 32.0f - gPathVelZ;
    obj->rot.x = direction * RAD_TO_DEG(Math_Atan2F(climb, 32.0f));
    if (age > 48) {
        f32 bank = obj->pos.x < gPlayer[0].xPath ? -1.0f : 1.0f;
        Math_SmoothStepToF(&actor->vel.x, 25.0f * bank, 0.1f, 2.0f, 0.01f);
        obj->rot.y = (bird ? 180.0f : 0.0f) + direction * RAD_TO_DEG(Math_Atan2F(actor->vel.x, 32.0f));
        obj->rot.z = direction * actor->vel.x;
    }

    if (bird) {
        actor->dmgType = DMG_NONE;
        if (++actor->animFrame >= Animation_GetFrameCount(&aSoGoreAnim)) actor->animFrame = 0;
        if (age % 6 == 0) {
            Solar_8019E9F4(obj->pos.x, obj->pos.y - 20.0f, obj->pos.z + 180.0f, 0, -6, 0, 4, 2);
        }
        if (age == 20 || age == 54) Solar_SpitEmber(actor);
    } else {
        ActorEvent_800701E0(actor);
        if (obj->status == OBJ_ACTIVE && age == 22 + actor->index % 8 && gPlayer[0].state == PLAYERSTATE_ACTIVE) {
            Effect* laser = Effect_EnemyLaser(OBJ_EFFECT_ENEMY_LASER_1, obj->pos.x, obj->pos.y, obj->pos.z,
                                              gEnemyShotSpeed);
            if (laser) laser->unk_74 = (Gfx*) gStarFoxGreenLaserDL;
        }
    }
}

static void Solar_ReverseBird(Actor* fighter) {
    // Keep the event slot and its rewards on the hostile ship. Some scripts
    // originally launch from behind the player, so allow room for the dive.
    f32 depth = gPlayer[0].trueZpos - fighter->obj.pos.z;
    if (depth < 3600.0f) depth = 3600.0f;
    f32 lateral = fighter->obj.pos.x - gPlayer[0].xPath;
    f32 launchY = -fmaxf(100.0f, fabsf(fighter->obj.pos.y) * 0.6f);
    // Ease into level flight on opposite sides of y = 600.
    f32 steps = SOLAR_CLIMB_FRAMES * (SOLAR_CLIMB_FRAMES + 1) * 0.5f;
    fighter->fwork[0] = (550.0f - launchY) / steps;
    fighter->eventType = EVID_CORNERIAN_FIGHTER;
    fighter->info.action = Solar_UpdatePair;
    fighter->info.targetOffset = 1.0f;
    fighter->state = EVSTATE_SCRIPT_END;
    fighter->counter_04E = 0;
    fighter->obj.pos.y = 1200.0f - launchY;
    fighter->obj.pos.z = gPlayer[0].trueZpos - depth;
    fighter->obj.rot = (Vec3f) { 0 };
    fighter->vel.x = -lateral / 110.0f;
    Solar_UpdatePair(&fighter->obj);

    for (s32 i = ARRAY_COUNT(gActors) - 1; i >= 4; i--) {
        Actor* bird = &gActors[i];
        if (bird->obj.status != OBJ_FREE) continue;
        Actor_Initialize(bird);
        bird->index = i;
        bird->obj.status = OBJ_ACTIVE;
        bird->obj.id = OBJ_ACTOR_EVENT;
        bird->eventType = EVID_FIREBIRD;
        bird->obj.pos = (Vec3f) { gPlayer[0].xPath + lateral * 0.65f, launchY, gPlayer[0].trueZpos - depth * 0.36f };
        bird->fwork[0] = fighter->fwork[0];
        bird->timer_0C2 = SOLAR_PASS_FRAMES + 1; // Bomb blasts bypass hitbox checks.
        bird->obj.rot.y = 180.0f;
        bird->state = EVSTATE_SCRIPT_END;
        Object_SetInfo(&bird->info, bird->obj.id);
        bird->info.action = Solar_UpdatePair;
        bird->info.damage = bird->info.bonus = 0;
        bird->info.hitbox = gNoHitbox;
        bird->info.targetOffset = 0.0f;
        Solar_UpdatePair(&bird->obj);
        break;
    }
}
