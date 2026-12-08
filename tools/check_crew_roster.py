#!/usr/bin/env python3
"""Exercise the real C roster and title D-pad handler against all slot combinations."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
HARNESS = r'''#include "src/engine/fox_roster.c"
#include "src/overlays/ovl_menu/fox_title.c"
#include <stdio.h>
#include <stdlib.h>
static int values[4], saves;
static bool missResource;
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
    return !strncmp(key,"gCrewSlot",9) ? values[key[9]-'0'] : fallback;
}
void CVarSetInteger(const char* key, int32_t value) { values[key[9]-'0'] = value; }
void CVarSave(void) { saves++; }
void* ResourceGetDataByName(const char* name) { snprintf(requested,sizeof(requested),"%s",name);return missResource ? NULL : (void*)1; }
#define CHECK(x) do { if (!(x)) {fprintf(stderr,"FAIL line %d: %s\n",__LINE__,#x);return 1;} } while(0)
int main(void) {
    for(int i=0;i<4;i++) values[i]=i;
    for(int i=0;i<4;i++){CHECK(CrewRoster_Pilot(i)==i);CHECK(CrewRoster_Hue(i)==0);}
    for(int n=0;n<10000;n++) {
        int v=n;
        for(int i=0;i<4;i++){values[i]=v%CREW_ROSTER_PILOTS;v/=CREW_ROSTER_PILOTS;}
        for(int i=0;i<4;i++) {
            int count=0;for(int j=0;j<i;j++)count+=values[j]==values[i];
            CHECK(CrewRoster_Hue(i)==count);
            for(int j=0;j<i;j++)if(values[j]==values[i])CHECK(CrewRoster_Hue(j)!=CrewRoster_Hue(i));
        }
    }
    for(int i=0;i<4;i++)values[i]=i;
    values[0]=99;CHECK(CrewRoster_Pilot(0)==0);
    values[0]=-1;CHECK(CrewRoster_Pilot(0)==0);
    values[0]=CREW_PILOT_VITZY;CHECK(CrewRoster_Cycle(0,1)==0);CHECK(CrewRoster_Cycle(0,-1)==CREW_PILOT_VITZY);CHECK(saves==2);
    values[0]=0;
    sRosterSelection=-1;pads[0].button=U_JPAD;CHECK(!Title_Roster_Input());CHECK(values[0]==0);
    pads[0].button=R_JPAD;CHECK(Title_Roster_Input());CHECK(sRosterSelection==TEAM_PEPPY);
    pads[0].button=U_JPAD;CHECK(Title_Roster_Input());CHECK(values[2]==3);
    pads[0].button=R_JPAD;Title_Roster_Input();CHECK(sRosterSelection==TEAM_SLIPPY);
    Title_Roster_Input();CHECK(sRosterSelection==TEAM_FOX);
    Title_Roster_Input();CHECK(sRosterSelection==TEAM_FALCO);
    Title_Roster_Input();CHECK(sRosterSelection==TEAM_PEPPY);
    pads[0].button=L_JPAD;Title_Roster_Input();CHECK(sRosterSelection==TEAM_FALCO);
    pads[0].button=B_BUTTON;CHECK(!Title_Roster_Input());CHECK(sRosterSelection==-1);CHECK(values[2]==3);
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
    static const int panelSlots[] = {0, 2, 3, 1};
    static const char* frames[] = {"portrait", "portrait-open", "status", "briefing", "briefing-mouth", "prologue", "expert", "invoice", "signature"};
    char expected[128];
    for(int pilot=0;pilot<CREW_ROSTER_PILOTS;pilot++) for(int slot=0;slot<4;slot++) {
        for(int i=0;i<4;i++) values[i]=(pilot+1)%CREW_ROSTER_PILOTS;
        values[slot]=pilot;
        CHECK(CrewRoster_StatusSlot(slot)==panelSlots[slot]);
        for(int frame=0;frame<ARRAY_COUNT(frames);frame++) {
            snprintf(expected,sizeof(expected),"roster/%s/v0/%s",pilots[pilot],frames[frame]);
            CrewRoster_SlotPortrait(slot,frame,NULL);
            CHECK(!strcmp(requested,expected));
            if(frame>1) continue;
            for(int id=0;id<3;id++) if(radioIds[slot][id]>=0) {
                CrewRoster_Portrait(radioIds[slot][id]+frame);
                CHECK(!strcmp(requested,expected));
            }
        }
    }
    u16 fallback;
    missResource=true;
    CHECK(CrewRoster_SlotPortrait(0,CREW_PORTRAIT_STATUS,&fallback)==&fallback);
    missResource=false;
    // Repeated pilots keep their established alternate hue resources.
    for(int i=0;i<4;i++)values[i]=2;
    CrewRoster_Portrait(RCID_FOX);CHECK(!strcmp(requested,"roster/krystal/v0/portrait"));
    CrewRoster_Portrait(RCID_FALCO+1);CHECK(!strcmp(requested,"roster/krystal/v1/portrait-open"));
    for(int i=0;i<4;i++)values[i]=4;
    CrewRoster_Head(2);CHECK(!strcmp(requested,"roster/leon/v3/head"));
    CHECK(CrewRoster_Head(-1)==NULL);CHECK(CrewRoster_Head(4)==NULL);
    CrewRoster_Portrait(RCID_PEPPY_RED+1);CHECK(!strcmp(requested,"roster/leon/v2/portrait-open"));
    CrewRoster_Portrait(RCID_FOX_RED);CHECK(!strcmp(requested,"roster/leon/v0/portrait"));
    CHECK(CrewRoster_Portrait(RCID_ANDROSS)==NULL);
    puts("PASS: all 10000 rosters; duplicate hues; wrap; D-pad activation, swaps, B, input locks; cockpit/radio slot mapping; supplied friendly artwork and mouth frames");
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
            '-Wl,--gc-sections','-lm','-o',str(binary)],cwd=ROOT,env=dict(os.environ,TMPDIR=str(work)),stdout=stream,stderr=subprocess.STDOUT)
        if result.returncode:
            raise RuntimeError('Roster harness compile failed: '+str(log)+'\n'+'\n'.join(log.read_text().splitlines()[-12:]))
        subprocess.run([str(binary)],check=True)

if __name__=='__main__': main()
