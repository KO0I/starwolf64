#include "global.h"
#include "reverse_fleet.h"
#include "assets/ast_solar.h"
#include <assert.h>

Actor gActors[60];
Effect gEffects[100];
Player* gPlayer;
f32 gPathVelZ = 40.0f;
u16 gEnemyShotSpeed = 100;
bool gKillEventActors;
f32 gNoHitbox[] = { 0 };
const char gStarFoxGreenLaserDL[] = "green";
static Effect laser;
static int shots;

void Actor_Initialize(Actor* actor) { *actor = (Actor){ 0 }; }
void Effect_Initialize(Effect* effect) { *effect = (Effect){ 0 }; }
void Object_SetInfo(ObjectInfo* info, u32 id) { info->damage = 39; }
void Object_Kill(Object* obj, f32* source) { obj->status = OBJ_FREE; }
s32 Animation_GetFrameCount(Animation* anim) { return 12; }
f32 Math_Atan2F(f32 y, f32 x) { return atan2f(y, x); }
f32 Math_SmoothStepToF(f32* p, f32 target, f32 scale, f32 max, f32 min) { return 0; }
void Solar_8019E9F4(f32 x, f32 y, f32 z, f32 vx, f32 vy, f32 vz, f32 size, s32 state) {}
void ActorEvent_800701E0(Actor* actor) {
    if (actor->dmgType == DMG_BEAM) actor->health -= actor->damage;
    actor->dmgType = DMG_NONE;
}
Effect* Effect_EnemyLaser(ObjectId id, f32 x, f32 y, f32 z, f32 speed) {
    assert(id == OBJ_EFFECT_ENEMY_LASER_1 && speed == gEnemyShotSpeed);
    shots++;
    return &laser;
}

#include "src/engine/reverse_solar.inc"

static void update(Object* obj, ObjectInfo* info, Vec3f velocity) {
    obj->pos.x += velocity.x;
    obj->pos.y += velocity.y;
    obj->pos.z += velocity.z;
    info->action(obj);
}

int main(void) {
    Player player = { .state = PLAYERSTATE_ACTIVE };
    gPlayer = &player;
    Actor* fighter = &gActors[2];
    *fighter = (Actor){ .index = 2, .health = 30, .itemDrop = DROP_BOMB,
        .obj = { .status = OBJ_ACTIVE, .id = OBJ_ACTOR_EVENT, .pos = { 489, -200, -5000 } },
        .eventType = EVID_FIREBIRD };
    Solar_ReverseBird(fighter);
    Actor* bird = &gActors[59];
    assert(fighter->eventType == EVID_CORNERIAN_FIGHTER && fighter->info.targetOffset != 0);
    assert(fighter->itemDrop == DROP_BOMB && fighter->obj.pos.x == 489);
    assert(bird->obj.status == OBJ_ACTIVE && bird->eventType == EVID_FIREBIRD);
    assert(bird->info.hitbox == gNoHitbox && !bird->info.damage && !bird->info.targetOffset);
    assert(bird->obj.pos.y < 0 && fighter->obj.pos.y > 1200);
    assert(bird->vel.y > 0 && bird->vel.y == -fighter->vel.y);
    assert(bird->vel.z < -gPathVelZ && fighter->vel.z > -gPathVelZ);
    assert(bird->obj.rot.y == 180 && fighter->obj.rot.y == 0);
    for (int t = 1; t <= 80; ++t) {
        player.trueZpos -= gPathVelZ;
        update(&fighter->obj, &fighter->info, fighter->vel);
        update(&bird->obj, &bird->info, bird->vel);
        for (int i = 0; i < ARRAY_COUNT(gEffects); ++i) {
            Effect* ember = &gEffects[i];
            if (ember->obj.status == OBJ_ACTIVE) {
                assert(ember->info.damage == 0);
                update(&ember->obj, &ember->info, ember->vel);
            }
        }
    }
    assert(fighter->health == 15);
    assert(shots == 1 && laser.unk_74 == (Gfx*) gStarFoxGreenLaserDL);
    gKillEventActors = true;
    bird->info.action(&bird->obj);
    fighter->info.action(&fighter->obj);
    assert(bird->obj.status == OBJ_FREE && fighter->obj.status == OBJ_FREE);
    return 0;
}
