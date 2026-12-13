"""Sound identifiers and labels; contains no audio data."""
from pathlib import Path
import re
ROOT = Path(__file__).resolve().parents[1]
MENU = [
 ("CURSOR", "Move selection"), ("DECIDE", "Confirm selection"), ("CANCEL", "Cancel / back"),
 ("ARWING_CURSOR", "Main menu selection"), ("ARWING_DECIDE", "Main menu confirm"),
 ("ARWING_CANCEL", "Main menu back"), ("ERROR", "Invalid action"),
 ("PAUSE_ON", "Pause / resume"), ("COUNT_UP", "Count score / adjust value"),
 ("BACKUP_CLEAR", "Erase save data"), ("VOLUME_TEST", "Sound settings test"),
 ("ARWING_ENGIN_GRD", "Sound settings engine test"),
]
MAP = [
 ("MAP_WINDOW_OPEN", "Open map window"), ("MAP_WINDOW_CLOSE", "Close map window"),
 ("MAP_MOVE", "Move map"), ("MAP_MOVE_STOP", "Stop map movement"),
 ("MAP_ROLL", "Rotate map"), ("MAP_ZOOM_START", "Start map zoom"),
 ("MAP_ZOOM_END", "Finish map zoom"), ("MAP_ZOOM_OUT", "Zoom out"),
 ("MAP_LINE_DRAW", "Draw mission route"), ("MAP_ARWING_DASH", "Travel to mission"),
 ("MAP_ARWING_WARP_DASH", "Warp to mission"), ("COMPUTER_NOISE", "Briefing computer"),
 ("GOOD_LUCK", "Good luck"), ("GET_EMBLEM", "Award medal"),
 ("STARFOX_SEAL", "Stamp final invoice"), ("VO_PEPPER_CONSENT", "Pepper approves invoice"),
 ("VO_PEPPER_SURPRISE", "Pepper reacts to invoice"),
]
STATUS = [
 ("MESSAGE_MOVE", "Training text"), ("COMMU_REQUEST", "Incoming radio call"),
 ("READY", "Ready"), ("GO", "Go"), ("COUNTDOWN", "Countdown"), ("TIME_OVER", "Time expired"),
 ("MISSION_COMPLETE", "Mission complete"), ("MISSION_ACCOMPLISHED", "Mission accomplished"),
 ("BOSS_GAUGE_OPEN", "Boss health bar"), ("VIEW_MOVE_IN", "Camera view in"),
 ("VIEW_MOVE_OUT", "Camera view out"), ("SHIELD_WARNING0", "Low shields"),
 ("SHIELD_WARNING1", "Critical shields"), ("SHIELD_BUZZER", "Shield buzzer"),
 ("MISSILE_ALARM", "Missile alarm"), ("OVERHEAT_ALARM", "Overheating alarm"),
 ("LOCK_ON", "Target lock"), ("MAR_LOCKON", "Blue Marine target lock"),
]
PICKUPS = [
 ("ITEM_APPEAR", "Item appears"), ("TWIN_LASER_GET", "Laser pickup"),
 ("BOMB_GET", "Bomb pickup"), ("BOMB_GAUGE_UP", "Bomb gauge increase"),
 ("SHIELD_RING", "Shield ring"), ("SHIELD_RING_M", "Shield ring variant"),
 ("GOLD_RING", "Gold ring"), ("SHIELD_UPGRADE", "Shield upgrade"),
 ("TEAM_SHIELD_UP", "Teammate shields restored"), ("ONE_UP", "Extra life"),
 ("CHECKPOINT", "Checkpoint"), ("RING_PASS", "Ring success"), ("RING_MISS", "Missed ring"),
 ("SEARCHLIGHT_MISS", "Searchlight failure"),
]
TITLE = [
 ("GREATFOX_ENGINE", "Great Fox engine"), ("GREATFOX_BURNER", "Great Fox burner"),
 ("DEMO_SIREN", "Launch siren"), ("DEMO_RUNNING", "Crew running"),
 ("LIFT_UP", "Launch lift"), ("LIFT_UP_END", "Lift stops"),
 ("ARWING_HATCH", "Arwing hatch"), ("ENGINE_START", "Engine starts"),
 ("ARWING_BOOST", "Arwing boost"), ("PASS", "Arwing flyby"),
]
UNUSED = {"PAUSE_OFF", "DIR_WARNING", "VIEW_SITCHW_ON", "BANK4_UNK_1", "BANL4_UNK_2"}

def catalog():
    header = (ROOT / "include/sfx.h").read_text()
    definitions = {name: int(value, 16) for name, value in
                   re.findall(r"^#define\s+NA_SE_(\w+)\s+(0x[0-9A-Fa-f]+)", header, re.M)}
    groups = [("Menus", MENU), ("Map and results", MAP), ("HUD and alerts", STATUS),
              ("Pickups and feedback", PICKUPS), ("Title animation", TITLE)]
    records = []
    for category, items in groups:
        for symbol, title in items:
            number = len(records) + 1
            spec = 280 if symbol in {"MAP_MOVE", "MAP_MOVE_STOP", "MAP_ROLL", "MAP_ZOOM_START",
                "MAP_ZOOM_END", "MAP_ZOOM_OUT", "MAP_LINE_DRAW", "MAP_ARWING_DASH",
                "MAP_ARWING_WARP_DASH", "COMPUTER_NOISE", "GOOD_LUCK", "GET_EMBLEM"} else 23
            records.append(dict(track=number, title=title, symbol="NA_SE_" + symbol, category=category,
                sfx_id=f"0x{definitions[symbol]:08X}", audio_spec=spec,
                loop_preview=not bool(definitions[symbol] & (1 << 27)),
                file=f"WAV/{number:02d}-{symbol.lower()}.wav"))
    names = [r["symbol"][6:] for r in records]
    assert len(names) == len(set(names)), "Duplicate playlist symbols"
    bank4 = {name for name, value in definitions.items() if value >> 28 == 4}
    assert bank4 - UNUSED <= set(names), "Missing active system sound"
    menu = set().union(*(set(re.findall(r"\bNA_SE_(\w+)", p.read_text()))
                        for p in (ROOT / "src/overlays/ovl_menu").glob("*.c")))
    assert menu <= set(names), "Missing sound used in the menu overlay"
    return records
