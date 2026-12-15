// Keep script speaker IDs for triggers and priority. Replace the accepted line
// only after the radio has decided whether it can interrupt the current one.
static const char* Reverse_RadioLine(s32 id, RadioCharacterId speaker) {
    if (speaker == RCID_BILL) {
        switch (id) {
            case 5311: return "Cover me. I will open\nthe gate.";
            case 5313: return "Did you think I would\nmiss the fun?";
            case 5314: return "The gate is yours, Wolf.";
            case 10200: return "You look a little warm,\nWolf.";
            case 10220: return "Watch how it is done.";
            case 10230: return "Stay above the flames.";
            case 18000: return "You picked the wrong sky.";
            case 18005: return "Wolf. I saved a few\nfor you.";
            case 18007: return "Keep my squadron alive.\nI have plans for them.";
            case 18015: case 18018: return "Those are MY pilots!";
            case 18020: return "Husky unit, guard the base!";
            case 18021: return "Bulldogs, close the net!";
            case 18022: return "All units, report!";
            case 18030: return "A carrier. How generous.";
            case 18031: return "That one was mine.";
            case 18040: return "Watch the underside.";
            case 18045: return "Hatches open. Cut them\noff at the source!";
            case 18050: return "The core is exposed!";
            case 18055: return "One minute. Hit the core!";
            case 18060: return "Forget the fighters.\nTake out that core!";
            case 18065: return "Seconds left, Wolf!";
            case 18066: return "There goes their cover.";
            case 18070: return "Break away! It will fire!";
            case 18090: return "Next time, spare\nmy pilots.";
            case 18100: return "Every pilot accounted for.\nYou surprise me, Wolf.";
            case 18120: return "Just like old times, Wolf.";
            case 20085: return "Careful with the paint.";
            default: return "Green Wolfen on your wing.\nLeave the stragglers to me.";
        }
    }
    if (id == 5312) return "Leon! You made it.";
    if (gCurrentLevel == LEVEL_METEO && gBossActive) {
        switch (id) {
            case 3300: return "Wolf! Corneria gave me\ncommand of the Crusher.";
            case 2225: return "(Gasp) Andrew?! You\ncrossed our picket line?";
            case 3310: return "Pepper pays on time.";
            case 3315: return "(Gasp) That scab!\nHit the open shield!";
            case 17160: return "Two down! Keep firing!";
            case 3371: return "Stop wrecking my ship!";
            case 3320: return "I can still crush you!";
            case 3321: return "Come closer, Wolf.";
            case 3322: return "You wanted a raise?\nLook up!";
            case 3330: return "Uncle said I had to\nearn my stripes.";
            case 3340: return "You ungrateful\nnepo-baby!";
            case 3345: return "I earned this command!";
            case 3350: return "Gunners, open fire!";
            case 3370: return "Uncle! Pick up! Please!";
            case 3360: return "You sold us out, scab!";
        }
    }
    if (gCurrentLevel == LEVEL_KATINA) {
        switch (id) {
            case 18006: return "Leon! Take the left flank.";
            case 18095: return "Understood, Leon.";
            case 18105: return "Keep them flying, Leon.";
        }
    }
    if (!VenomMission_IsEscape()) return NULL;
    if (speaker == RCID_BOSS_CORNERIA) {
        switch (id) {
            case 2220: return "Get me back on my feet!";
            case 2240: return "Rucker here.\nSeal the city!";
            case 2250: return "You heard me. Comply!";
            case 2260: return "Try flying through this!";
            case 2263: case 2265: return "You missed my power pack!";
            case 2270: return "My power pack!";
            case 2275: return "I can still fire!";
            case 2280: return "Command, I need\nextraction!";
            default: return "Hold the line!";
        }
    }
    if (speaker == RCID_BOSS_CORNERIA2) {
        switch (id) {
            case 2290: return "General Pepper speaking.\nTurn back, Wolf.";
            case 2291: return "Launch all fighters!";
            case 2292: return "Bring the carrier around!";
            case 2293: return "Protect the bridge!";
            case 2294: return "Abandon ship!";
            case 2296: return "Bolse, the line is broken.";
            default: return "Hold formation!";
        }
    }
    return NULL;
}

static u16* Reverse_EncodeRadio(const char* text, s32 priority) {
    static u16 line[62];
    s32 n = 0;
    line[n++] = MSGCHAR_PRI0 + priority;
    while (*text && n < 60) {
        char ch = *text++;
        u16 glyph = MSGCHAR_SPC;
        if (ch >= 'A' && ch <= 'Z') glyph = MSGCHAR_A + ch - 'A';
        else if (ch >= 'a' && ch <= 'z') glyph = MSGCHAR_a + ch - 'a';
        else if (ch == '\n') glyph = MSGCHAR_NWL;
        else if (ch == '(') glyph = MSGCHAR_LPR;
        else if (ch == ')') glyph = MSGCHAR_RPR;
        else if (ch == '?') glyph = MSGCHAR_QST;
        else if (ch == '-') glyph = MSGCHAR_DSH;
        else if (ch == '!') glyph = MSGCHAR_EXM;
        else if (ch == '.') glyph = MSGCHAR_PRD;
        else if (ch == ',') glyph = MSGCHAR_CMA;
        line[n++] = glyph;
    }
    line[n] = MSGCHAR_END;
    return line;
}
