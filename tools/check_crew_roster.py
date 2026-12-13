#!/usr/bin/env python3
"""Exercise the real C roster and title D-pad handler against all slot combinations."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DRAW_SOURCES = ('engine/fox_edisplay.c', 'overlays/ovl_i2/fox_sx.c', 'overlays/ovl_i3/fox_so.c',
                'overlays/ovl_i4/fox_ka.c', 'overlays/ovl_i5/fox_ma.c', 'overlays/ovl_i5/fox_ti_cs.c',
                'overlays/ovl_i6/fox_sy.c')
HARNESS = r'''#include "src/engine/fox_roster.c"
#include "src/overlays/ovl_menu/fox_title.c"
#include <stdio.h>
#include <stdlib.h>
static int values[4], saves, missingSlots, groupPanels;
static bool missResource;
static bool showTeamFaces = true;
bool gVersusMode;
Gfx* gMasterDisp;
void Lib_TextureRect_RGBA16(Gfx** gfx, u16* texture, u32 w, u32 h, f32 x, f32 y, f32 sx, f32 sy) { groupPanels++; }
Actor gActors[60];
s32 gTeamShields[6], gHitCount;
static Player player;
Player* gPlayer = &player;
void Actor_Initialize(Actor* a) { memset(a, 0, sizeof(*a)); }
void Object_SetInfo(ObjectInfo* info, u32 id) {}
void Rand_SetSeed(s32 a, s32 b, s32 c) {}
f32 Rand_ZeroOne(void) { return 0.5f; }
f32 Rand_ZeroOneSeeded(void) { return 0.5f; }
void SectorX_LevelStart_SetupTeam(Actor*, s32);
void Solar_801A0FD4(Actor*, s32);
void Solar_801A7750(void);
void Katina_SFTeamMissionAccomUpdate(Actor*, s32);
void Katina_SFTeamFleeUpdate(Actor*, s32);
void Macbeth_801AF27C(Actor*, s32);
void Macbeth_LevelComplete1_TeamSetup(Actor*, s32);
void Titania_801875D0(Actor*, s32);
void Titania_80188108(Actor*, s32);
void SectorY_80197B30(Actor*, s32);
void SectorY_8019EB80(void);
static char requested[128];
OSContPad gControllerPress[4];
#define pads gControllerPress
OSContPad* gInputPress = pads;
s32 gMainController;
u32 gControllerLock;
f32 gDefaultSfxSource[3], gDefaultMod = 1;
s8 gDefaultReverb;
void Audio_PlaySfx(u32 id, f32* source, u8 token, f32* frequency, f32* volume, s8* reverb) {}
int32_t CVarGetInteger(const char* key, int32_t fallback) {
    if (!strcmp(key, "gTeamFaces")) return showTeamFaces;
    if (strncmp(key, "gCrewSlot", 9)) return fallback;
    int slot = key[9] - '0';
    return (missingSlots & (1 << slot)) ? fallback : values[slot];
}
void CVarSetInteger(const char* key, int32_t value) { values[key[9]-'0'] = value; }
void CVarSave(void) { saves++; }
void* ResourceGetDataByName(const char* name) { snprintf(requested,sizeof(requested),"%s",name);return missResource ? NULL : (void*)1; }
#define CHECK(x) do { if (!(x)) {fprintf(stderr,"FAIL line %d: %s\n",__LINE__,#x);return 1;} } while(0)
static int checkFormations(void) {
    static const struct {
        void (*spawn)(Actor*, s32);
        int count, slots[4];
    } scenes[] = {
        {SectorX_LevelStart_SetupTeam, 3, {1,3,2}}, {Solar_801A0FD4, 3, {2,3,1}},
        {Katina_SFTeamMissionAccomUpdate, 3, {1,3,2}}, {Katina_SFTeamFleeUpdate, 4, {0,1,3,2}},
        {Macbeth_801AF27C, 4, {3,2,1,-1}}, {Macbeth_LevelComplete1_TeamSetup, 4, {3,2,1,-1}},
        {Titania_801875D0, 2, {1,2}}, {Titania_80188108, 4, {3,1,2,-1}},
        {SectorY_80197B30, 1, {0}}
    };
    Actor actor;
    for (int team = 0; team < 4; ++team) gTeamShields[team] = 255;
    for (int visible = 0; visible < 2; ++visible) {
        showTeamFaces = visible;
        for (int i = 0; i < ARRAY_COUNT(scenes); ++i) {
            for (int role = 0; role < scenes[i].count; ++role) {
                scenes[i].spawn(&actor, role);
                CHECK(CrewRoster_ActorShipSlot(&actor) == scenes[i].slots[role]);
            }
        }
    }
    // Each gate should spawn exactly the wingman who survived the mission.
    static void (*departures[])(void) = { Solar_801A7750, SectorY_8019EB80 };
    static const int slots[] = { 2, 3, 1 };
    gHitCount = 100;
    for (int i = 0; i < ARRAY_COUNT(departures); ++i) {
        for (int team = TEAM_ID_FALCO; team <= TEAM_ID_PEPPY; ++team) {
            memset(gActors, 0, sizeof(gActors));
            memset(gTeamShields, 0, sizeof(gTeamShields));
            gTeamShields[team] = 255;
            departures[i]();
            for (int j = 0; j < 3; ++j) {
                CHECK(CrewRoster_ActorShipSlot(&gActors[j]) == (j == TEAM_ID_PEPPY-team ? slots[j] : -1));
            }
            CHECK(CrewRoster_ActorShipSlot(&gActors[3]) == -1);
        }
    }
    actor.iwork[TEAM_FACE] = FACE_FALCO;
    actor.crewFace = FACE_FOX;
    actor.obj.id = OBJ_ACTOR_CUTSCENE;
    CHECK(CrewRoster_ActorShipSlot(&actor) == 0);
    for (int id = OBJ_ACTOR_ALLRANGE; id <= OBJ_ACTOR_TEAM_BOSS; ++id) {
        actor.obj.id = id;
        for (int team = AI360_FOX; team <= AI360_PEPPY; ++team) {
            actor.aiType = team;
            CHECK(CrewRoster_ActorShipSlot(&actor) == CrewRoster_FaceSlot(FACE_FOX + team));
        }
        actor.aiType = AI360_WOLF;
        CHECK(CrewRoster_ActorShipSlot(&actor) == -1);
    }
    actor.obj.id = OBJ_ACTOR_SX_SLIPPY;
    CHECK(CrewRoster_ActorShipSlot(&actor) == 3);
    return 0;
}
int main(void) {
    CHECK(checkFormations() == 0);
    static const int defaults[] = {0, 2, 3, 1};
    static const int roles[] = {TEAM_FOX, TEAM_PEPPY, TEAM_SLIPPY, TEAM_FALCO};
    static const char* names[] = {"WOLF", "KRYSTAL", "KAMI", "PANTHER"};
    static const int offsets[] = {0, 24, 48, 72};
    missingSlots = 15;
    for (int i = 0; i < 4; ++i) {
        CHECK(CrewRoster_SelectionSlot(roles[i]) == i);
        CHECK(CrewRoster_Pilot(roles[i]) == defaults[i] && CrewRoster_Hue(roles[i]) == 0);
        CHECK(!strcmp(CrewRoster_Name(roles[i]), names[i]));
    }
    CHECK(!CrewRoster_DrawGroup(CREW_PORTRAIT_PROLOGUE, 0, 0, 24, 52, offsets) && groupPanels == 0);
    CrewRoster_Portrait(RCID_FALCO); CHECK(!strcmp(requested, "roster/panther/v0/portrait"));
    CrewRoster_Portrait(RCID_PEPPY); CHECK(!strcmp(requested, "roster/krystal/v0/portrait"));
    CrewRoster_Portrait(RCID_SLIPPY); CHECK(!strcmp(requested, "roster/kami/v0/portrait"));
    missingSlots = 4;
    values[0] = values[3] = CREW_PILOT_VITZY;
    values[1] = 99;
    CHECK(CrewRoster_Pilot(TEAM_PEPPY) == 2 && CrewRoster_Pilot(TEAM_SLIPPY) == 3);
    CHECK(CrewRoster_Pilot(TEAM_FALCO) == CREW_PILOT_VITZY && CrewRoster_Hue(TEAM_FALCO) == 1);
    missingSlots = 0;
    static const char hull[] = "__OTR__ast_arwing/aAwBodyDL";
    for(int i=0;i<4;i++) values[i]=i;
    for(int i=0;i<4;i++){CHECK(CrewRoster_Pilot(roles[i])==i);CHECK(CrewRoster_Hue(roles[i])==0);}
    CHECK(CrewRoster_DrawGroup(CREW_PORTRAIT_PROLOGUE, 0, 0, 24, 52, offsets) && groupPanels == 4);
    for(int n=0;n<10000;n++) {
        int v=n;
        for(int i=0;i<4;i++){values[i]=v%CREW_ROSTER_PILOTS;v/=CREW_ROSTER_PILOTS;}
        for(int i=0;i<4;i++) {
            int count=0;for(int j=0;j<i;j++)count+=values[j]==values[i];
            CHECK(CrewRoster_Hue(roles[i])==count && CrewRoster_Pilot(roles[i])==values[i]);
            requested[0] = 0;
            Gfx* dl = CrewRoster_VehicleDL(roles[i], hull);
            if (count) {
                char expected[96];
                snprintf(expected, sizeof(expected), "vehicles/v%d/ast_arwing/aAwBodyDL", count);
                CHECK(dl == (Gfx*)1 && !strcmp(requested, expected));
            } else {
                CHECK(dl == (Gfx*)hull && !requested[0]);
            }
            for(int j=0;j<i;j++)if(values[j]==values[i])CHECK(CrewRoster_Hue(roles[j])!=CrewRoster_Hue(roles[i]));
        }
    }
    for(int i=0;i<4;i++)values[i]=i;
    values[0]=99;CHECK(CrewRoster_Pilot(0)==0);
    values[0]=-1;CHECK(CrewRoster_Pilot(0)==0);
    values[0]=CREW_PILOT_VITZY;CHECK(CrewRoster_Cycle(0,1)==0);CHECK(CrewRoster_Cycle(0,-1)==CREW_PILOT_VITZY);CHECK(saves==2);
    values[0]=0;
    sRosterSelection=-1;pads[0].button=U_JPAD;CHECK(!Title_Roster_Input());CHECK(values[0]==0);
    pads[0].button=R_JPAD;CHECK(Title_Roster_Input());CHECK(sRosterSelection==1);
    pads[0].button=U_JPAD;CHECK(Title_Roster_Input());CHECK(values[1]==2);
    pads[0].button=R_JPAD;Title_Roster_Input();CHECK(sRosterSelection==2);
    Title_Roster_Input();CHECK(sRosterSelection==0);
    Title_Roster_Input();CHECK(sRosterSelection==3);
    Title_Roster_Input();CHECK(sRosterSelection==1);
    pads[0].button=L_JPAD;Title_Roster_Input();CHECK(sRosterSelection==3);
    pads[0].button=B_BUTTON;CHECK(!Title_Roster_Input());CHECK(sRosterSelection==-1);CHECK(values[1]==2);
    gControllerLock=1;pads[0].button=R_JPAD;CHECK(!Title_Roster_Input());CHECK(sRosterSelection==-1);
    gControllerLock=0;sLevelStartState=1;CHECK(!Title_Roster_Input());CHECK(sRosterSelection==-1);
    sLevelStartState=0;
    static const int radioIds[4][3] = {
        {RCID_FOX,RCID_FOX_RED,RCID_FOX_EXPERT},
        {RCID_FALCO,RCID_FALCO_RED,-1},
        {RCID_PEPPY,RCID_PEPPY_RED,-1},
        {RCID_SLIPPY,RCID_SLIPPY_RED,-1}
    };
    static const char* pilots[] = {"wolf", "panther", "krystal", "kami", "leon", "andrew", "pigma", "bill", "katt", "vitzy"};
    for (int i=0; i<4; ++i) {
        gVersusMode = true; CHECK(CrewRoster_PlayerSlot(i) == roles[i]);
        gVersusMode = false; CHECK(CrewRoster_PlayerSlot(i) == roles[i]);
    }
    Actor actor = {0};
    actor.obj.id = OBJ_ACTOR_CUTSCENE;
    showTeamFaces = false;
    Actor_SetOptionalTeamFace(&actor, FACE_SLIPPY);
    CHECK(actor.iwork[TEAM_FACE] == FACE_NONE && CrewRoster_ActorShipSlot(&actor) == 3);
    showTeamFaces = true;
    Actor_SetOptionalTeamFace(&actor, FACE_PEPPY);
    CHECK(actor.iwork[TEAM_FACE] == FACE_PEPPY && CrewRoster_ActorShipSlot(&actor) == 2);
    static const char* frames[] = {"portrait", "portrait-open", "status", "briefing", "briefing-mouth", "prologue", "expert", "invoice", "signature"};
    char expected[128];
    for(int pilot=0;pilot<CREW_ROSTER_PILOTS;pilot++) for(int slot=0;slot<4;slot++) {
        for(int i=0;i<4;i++) values[i]=(pilot+1)%CREW_ROSTER_PILOTS;
        values[slot]=pilot;
        int role = roles[slot];
        CHECK(CrewRoster_StatusSlot(slot)==role);
        for(int frame=0;frame<ARRAY_COUNT(frames);frame++) {
            snprintf(expected,sizeof(expected),"roster/%s/v0/%s",pilots[pilot],frames[frame]);
            CrewRoster_SlotPortrait(role,frame,NULL);
            CHECK(!strcmp(requested,expected));
            if(frame>1) continue;
            for(int id=0;id<3;id++) if(radioIds[role][id]>=0) {
                CrewRoster_Portrait(radioIds[role][id]+frame);
                CHECK(!strcmp(requested,expected));
            }
        }
    }
    u16 fallback;
    missResource=true;
    values[0]=values[1]=CREW_PILOT_KATT;
    CHECK(CrewRoster_VehicleDL(TEAM_PEPPY, hull)==(Gfx*)hull);
    CHECK(CrewRoster_VehicleDL(-1, hull)==(Gfx*)hull);
    CHECK(CrewRoster_SlotPortrait(0,CREW_PORTRAIT_STATUS,&fallback)==&fallback);
    missResource=false;
    // Repeated pilots keep their established alternate hue resources.
    for(int i=0;i<4;i++)values[i]=2;
    CrewRoster_Portrait(RCID_FOX);CHECK(!strcmp(requested,"roster/krystal/v0/portrait"));
    CrewRoster_Portrait(RCID_FALCO+1);CHECK(!strcmp(requested,"roster/krystal/v3/portrait-open"));
    for(int i=0;i<4;i++)values[i]=4;
    CrewRoster_Head(2);CHECK(!strcmp(requested,"roster/leon/v2/head"));
    CHECK(CrewRoster_Head(-1)==NULL);CHECK(CrewRoster_Head(4)==NULL);
    CrewRoster_Portrait(RCID_PEPPY_RED+1);CHECK(!strcmp(requested,"roster/leon/v1/portrait-open"));
    CrewRoster_Portrait(RCID_FOX_RED);CHECK(!strcmp(requested,"roster/leon/v0/portrait"));
    CHECK(CrewRoster_Portrait(RCID_ANDROSS)==NULL);
    puts("PASS: 10000 rosters, vehicle paint, hidden cockpit ownership, versus pilot order, D-pad selection, portrait and radio frames");
    return 0;
}
'''

def main():
    lines = subprocess.check_output(['ninja','-C',str(ROOT/'build-cmake'),'-t','commands',
        'CMakeFiles/Starship.dir/src/engine/fox_roster.c.o'],text=True).splitlines()
    command = shlex.split(next(line for line in lines if '/usr/bin/cc ' in line and 'fox_roster.c' in line))
    flags=[v for v in command[1:] if v.startswith(('-I','-D','-std='))]
    output=ROOT/'build/crew-roster-check';output.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output) as name:
        work=Path(name);source=work/'roster.c';binary=work/'roster'
        source.write_text(HARNESS)
        log = output/'compile.log'
        with log.open('w') as stream:
            result = subprocess.run([command[0],*flags,'-Wno-incompatible-pointer-types','-Wno-int-conversion','-O0','-ffunction-sections','-fdata-sections',str(source),
            *(str(ROOT/'src'/name) for name in DRAW_SOURCES),'-Wl,--gc-sections','-lm','-o',str(binary)],cwd=ROOT,env=dict(os.environ,TMPDIR=str(work)),stdout=stream,stderr=subprocess.STDOUT)
        if result.returncode:
            raise RuntimeError('Roster harness compile failed: '+str(log)+'\n'+'\n'.join(log.read_text().splitlines()[-12:]))
        subprocess.run([str(binary)],check=True)

if __name__=='__main__': main()
