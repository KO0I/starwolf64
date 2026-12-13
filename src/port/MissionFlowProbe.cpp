#include "MissionFlowProbe.h"
#if defined(__EMSCRIPTEN__) && defined(STARSHIP_GAMEPLAY_PROBES) && STARSHIP_GAMEPLAY_PROBES
#include <algorithm>
#include <atomic>
#include <cmath>
#include <emscripten.h>
#include <emscripten/threading.h>
#include <libultraship.h>
extern "C" {
#include "sf64context.h"
#include "fox_co.h"
#include "finale.h"
#include "multilock.h"
void Item_Load(Item*, ObjectInit*);
void Item_Update(Item*);
void Boss_Load(Boss*, ObjectInit*);
void Player_UpdateHitbox(Player*);
void Player_CheckItemCollect(Player*);
void Player_ApplyDamage(Player*, s32, s32);
bool Player_Uses6DOF(const Player*);
extern PlanetId sNextPlanetId;
extern s32 gBossFrameCount;
}

namespace {
enum Command { Launch=1, Checkpoint, FatalDamage, Granga, WeakenBackpack, BeamHit, FinaleLaunch, WeakenCore, CoreHit };
enum Error { Ok=0, InvalidSequence=-1, InvalidCommand=-2, InvalidLevel=-3, Busy=-4,
             StaleSequence=-5, WrongPhase=-6, LevelMismatch=-7, MissingResource=-8,
             InvalidResource=-9, MissingObject=-10, SavedCheckpoint=-11, WrongBoss=-12, Healing=-13 };
struct Mission { int level; const char* resource; };
constexpr Mission missions[] = {
    {LEVEL_CORNERIA,"ast_corneria/aCoOnRailsLevelObjects"},
    {LEVEL_METEO,"ast_meteo/D_ME_6026CC4"}, {LEVEL_SECTOR_X,"ast_sector_x/D_SX_602A164"},
    {LEVEL_AREA_6,"ast_area_6/D_A6_6023F64"}, {LEVEL_SECTOR_Y,"ast_sector_y/D_SY_602E4F4"},
    {LEVEL_VENOM_1,"ast_venom_1/D_VE1_6007E74"}, {LEVEL_SOLAR,"ast_solar/D_SO_601F234"},
    {LEVEL_ZONESS,"ast_zoness/D_ZO_6026714"}, {LEVEL_VENOM_ANDROSS,nullptr},
    {LEVEL_MACBETH,"ast_macbeth/D_MA_6031000"}, {LEVEL_TITANIA,"ast_titania/D_TI_6006C60"},
    {LEVEL_AQUAS,"ast_aquas/D_AQ_602E5C8"}, {LEVEL_FORTUNA,nullptr}, {LEVEL_KATINA,nullptr},
    {LEVEL_BOLSE,nullptr}, {LEVEL_SECTOR_Z,nullptr}, {LEVEL_VENOM_2,nullptr},
};
struct Request { int seq=0, command=0, level=0; };
enum class Mailbox { Idle, Writing, Ready, Executing };
std::atomic<Mailbox> mailboxState{Mailbox::Idle};
Request mailbox, acknowledged;
int lastSequence=0, acknowledgedError=0;
unsigned frame=0;
const char* fixtureResource="";
int fixtureIndex=-1;
float checkpointZ=0;

const Mission* FindMission(int level) {
    for (const auto& mission:missions) if (mission.level==level) return &mission;
    return nullptr;
}
Player* LivePlayer() {
    return gGameState==GSTATE_PLAY && gPlayState==PLAY_UPDATE ? gPlayer : nullptr;
}
void PrepareUpgrades() {
    CVarSetInteger("gInvincible",1);
    CVarSetInteger("gSixDofFlight",1);
    Multilock_Upgrade(0);
    Multilock_Upgrade(0);
}
Error Execute(const Request& request) {
    if (request.command==Launch || request.command==FinaleLaunch) {
        if (gGameState!=GSTATE_TITLE || gNextGameState!=GSTATE_NONE || gNextGameStateTimer) return WrongPhase;
        if (request.command==FinaleLaunch) {
            if (request.level!=LEVEL_CORNERIA) return InvalidLevel;
            gVersusMode=false;
            gPlayerNum=0;
            gClearPlayerInfo=false;
            PrepareUpgrades();
            Finale_Queue();
            return Ok;
        }
        CVarSetInteger("gInvincible",1);
        gVersusMode=false;
        gPlayerNum=0;
        gNextLevelPhase=0;
        gClearPlayerInfo=request.level!=LEVEL_TITANIA;
        if (request.level==LEVEL_TITANIA) {gSavedTeamShields[TEAM_ID_SLIPPY]=-2; gBombCount[0]=3;}
        gNextLevel=request.level;
        gNextGameState=GSTATE_PLAY;
        return Ok;
    }
    Player* player=LivePlayer();
    if (!player || player->state!=PLAYERSTATE_ACTIVE || player->csTimer || gVersusMode ||
        (gLevelPhase && !Finale_IsActive()) || gNextGameState!=GSTATE_NONE) return WrongPhase;
    if (gCurrentLevel!=request.level) return LevelMismatch;
    if (request.command==Checkpoint || request.command==Granga) {
        if (gLevelMode!=LEVELMODE_ON_RAILS) return WrongPhase;
        if (request.command==Checkpoint && gSavedObjectLoadIndex) return SavedCheckpoint;
        if (request.command==Granga && (gCurrentLevel!=LEVEL_CORNERIA || gBosses[0].obj.status!=OBJ_FREE)) return WrongBoss;
        const char* resource=FindMission(request.level)->resource;
        if (!resource) return MissingResource;
        auto* records=static_cast<ObjectInit*>(ResourceGetDataByName(resource));
        size_t bytes=ResourceGetSizeByName(resource);
        if (!records || !bytes) return MissingResource;
        if (bytes%sizeof(ObjectInit)) return InvalidResource;
        size_t count=0, capacity=bytes/sizeof(ObjectInit);
        while (count<capacity && records[count].id!=-1) {
            if (records[count].id<0 || !std::isfinite(records[count].zPos1) ||
                (count && records[count].zPos1<records[count-1].zPos1)) return InvalidResource;
            ++count;
        }
        if (count==capacity) return InvalidResource;
        int id=request.command==Checkpoint ? OBJ_ITEM_CHECKPOINT : OBJ_BOSS_CO_GRANGA;
        auto* record=std::find_if(records,records+count,[id](const auto& row){return row.id==id;});
        if (record==records+count) return MissingObject;
        if (request.command==Checkpoint) {
            float targetZ=-record->zPos1-3000+record->zPos2, playerZ=targetZ+1000;
            auto* future=std::lower_bound(records,records+count,-playerZ,
                [](const auto& row,float path){return row.zPos1<path;});
            int loadIndex=std::max(int(record-records)+1,int(future-records));
            if (loadIndex<40 || size_t(loadIndex)>=count) return InvalidResource;
            PrepareUpgrades();
            gObjectLoadIndex=loadIndex;
            gPathProgress=player->zPath=-playerZ;
            player->pos.x=record->xPos;
            player->pos.y=record->yPos-(player->form==FORM_LANDMASTER?40:0);
            player->pos.z=playerZ-player->camDist;
            player->trueZpos=playerZ;
            gHitCount=27;
            Item_Load(&gItems[0],record);
            if (player->form==FORM_LANDMASTER) {
                Item_Update(&gItems[0]);
                player->pos.z=targetZ-player->camDist;
                player->trueZpos=targetZ;
                Player_UpdateHitbox(player);
                Player_CheckItemCollect(player);
            }
            checkpointZ=targetZ;
        } else {
            PrepareUpgrades();
            Boss_Load(&gBosses[0],record);
        }
        fixtureResource=resource;
        fixtureIndex=record-records;
        return Ok;
    }
    if (request.command==FatalDamage) {
        if (!Finale_IsActive() && (gSavedObjectLoadIndex<40 || gSavedPathProgress<=0)) return WrongPhase;
        if (player->heal) return Healing;
        CVarSetInteger("gInvincible",0);
        player->shields=1;
        player->mercyTimer=0;
        gHasShield[0]=0;
        Player_ApplyDamage(player,0,8);
        return Ok;
    }
    Boss& boss=gBosses[0];
    if (request.command==WeakenCore || request.command==CoreHit) {
        if (!Finale_IsActive() || boss.obj.id!=OBJ_BOSS_A6_GORGON ||
            boss.obj.status!=OBJ_ACTIVE || boss.health<=0 || boss.dmgType!=DMG_NONE) return WrongBoss;
        if (request.command==WeakenCore) {
            CVarSetInteger("gInvincible",1);
            boss.health=1;
            boss.swork[25]=0;
            boss.fwork[0]=10;
            boss.fwork[29]=0;
        } else {
            if (boss.health!=1 || boss.swork[25] || boss.fwork[0]<=5 || boss.fwork[29]>=30) return WrongBoss;
            boss.dmgPart=0;
            boss.damage=1;
            boss.dmgType=DMG_BEAM;
        }
        return Ok;
    }
    if (gCurrentLevel!=LEVEL_CORNERIA || gLevelMode!=LEVELMODE_ALL_RANGE ||
        boss.obj.id!=OBJ_BOSS_CO_GRANGA || boss.obj.status!=OBJ_ACTIVE ||
        boss.swork[GRANGA_BACKPACK_HP]<=0 || boss.dmgType!=DMG_NONE) return WrongBoss;
    if (request.command==WeakenBackpack) {boss.swork[GRANGA_BACKPACK_HP]=1;return Ok;}
    if (request.command==BeamHit) {
        if (boss.swork[GRANGA_BACKPACK_HP]!=1) return WrongBoss;
        boss.dmgPart=GRANGA_DMG_BACKPACK;
        boss.damage=2;
        boss.dmgType=DMG_BEAM;
        return Ok;
    }
    return InvalidCommand;
}
void Publish() {
    const Player* p=LivePlayer();
    const Boss& b=gBosses[0];
    const double state[]={double(acknowledged.seq),double(acknowledged.command),double(acknowledgedError),double(frame),
        double(gGameState),double(gPlayState),double(gCurrentLevel),double(gLevelPhase),double(gLevelMode),
        double(p?p->state:-1),double(p?p->form:-1),double(p?p->csTimer:-1),double(gLifeCount[0]),gPathProgress,
        gSavedPathProgress,double(gSavedObjectLoadIndex),double(gSavedHitCount),double(gHitCount),
        double(gMultilockCapacity),double(gMissionStatus),double(gMissionNumber),double(sNextPlanetId),
        double(b.obj.id),double(b.obj.status),double(b.swork[GRANGA_BACKPACK_HP]),
        double(CVarGetInteger("gSixDofFlight",0)),double(p && p->state==PLAYERSTATE_ACTIVE && Player_Uses6DOF(p)),
        double(p?p->heal:0),double(gItems[0].collected),double(fixtureIndex),double(checkpointZ),double(b.health),double(b.state),double(gBossFrameCount),
        double(gGroundSurface),double(Finale_Completed()),
        double((b.swork[18]==2 && b.fwork[22]>1) || (b.swork[19]==2 && b.fwork[23]>1) ||
               (b.swork[20]==2 && b.fwork[24]>1))};
    MAIN_THREAD_EM_ASM({
        const s=HEAPF64.subarray($0/8,$0/8+37);
        window.STARSHIP_MISSION_PROBE=Object.freeze({
            version:1,seq:s[0],command:s[1],error:s[2],frame:s[3],game:s[4],play:s[5],level:s[6],
            levelPhase:s[7],mode:s[8],player:s[9],form:s[10],csTimer:s[11],lives:s[12],path:s[13],
            savedPath:s[14],savedIndex:s[15],savedHits:s[16],hits:s[17],capacity:s[18],missionStatus:s[19],
            missionNumber:s[20],nextPlanet:s[21],bossId:s[22],bossStatus:s[23],backpackHealth:s[24],
            preference:s[25],uses6dof:!!s[26],heal:s[27],itemCollected:s[28],fixtureRecord:s[29],
            fixtureCheckpointZ:s[30],bossHealth:s[31],bossState:s[32],bossFrame:s[33],
            surface:s[34],finaleCompleted:!!s[35],gorgonAttacking:!!s[36],fixtureResource:UTF8ToString($1)});
    },state,fixtureResource);
}
}
extern "C" EMSCRIPTEN_KEEPALIVE int Wasm_RequestMissionProbe(int sequence,int command,int level) {
    if (sequence<=0) return InvalidSequence;
    if (command<Launch || command>CoreHit) return InvalidCommand;
    if (!FindMission(level)) return InvalidLevel;
    auto expected=Mailbox::Idle;
    if (!mailboxState.compare_exchange_strong(expected,Mailbox::Writing,std::memory_order_acquire)) return Busy;
    if (sequence<=lastSequence) {mailboxState.store(Mailbox::Idle,std::memory_order_release);return StaleSequence;}
    mailbox={sequence,command,level};
    lastSequence=sequence;
    mailboxState.store(Mailbox::Ready,std::memory_order_release);
    return Ok;
}
extern "C" void MissionFlowProbe_Update(void) {
    ++frame;
    auto expected=Mailbox::Ready;
    if (mailboxState.compare_exchange_strong(expected,Mailbox::Executing,std::memory_order_acquire)) {
        acknowledged=mailbox;
        acknowledgedError=Execute(acknowledged);
        mailboxState.store(Mailbox::Idle,std::memory_order_release);
        Publish();
    } else if (frame%3==0) Publish();
}
#endif
