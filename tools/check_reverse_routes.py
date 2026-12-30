#!/usr/bin/env python3
"""Compare the reverse campaign with every connection in the vanilla map."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
VANILLA = "d279d7b46de4f09fed6ad3e9feda3e2b7bbea67e"
MAP = "src/overlays/ovl_menu/fox_map.c"


def routes(source):
    table = re.search(r"PlanetPath sPaths\[24\] = \{(.*?)\n\};", source, re.S)
    if table is None:
        raise ValueError("Campaign route table is missing")
    return re.findall(r"\{\s*(PL_\w+),\s*(PLANET_\w+),\s*(PLANET_\w+),\s*(\d+),", table[1])


def verify(escape='city'):
    vanilla = subprocess.check_output(["git", "show", VANILLA + ":" + MAP], cwd=ROOT, text=True)
    source = (ROOT / MAP).read_text()
    original = routes(vanilla)
    # Map_SetDirection swaps the endpoints once on entry to Reverse.
    actual = [(kind, end, start, length) for kind, start, end, length in routes(source)]
    expected = [(kind, end, start, length) for kind, start, end, length in original]
    if Counter(actual) != Counter(expected) or len(actual) != 24:
        raise ValueError("Reverse routes differ from vanilla endpoints, colors, or warp lengths")
    graph = {}
    for _, start, end, _ in actual:
        graph.setdefault(start, []).append(end)
    if "PLANET_CORNERIA" in graph or any(end == "PLANET_VENOM" for exits in graph.values() for end in exits):
        raise ValueError("The campaign must start at Venom and finish at Corneria")
    paths = []
    def walk(path):
        if path[-1] == "PLANET_CORNERIA":
            paths.append(path)
            return
        if path[-1] not in graph:
            raise ValueError("Dead end: " + path[-1])
        for destination in graph[path[-1]]:
            if destination in path:
                raise ValueError("Campaign contains a route cycle")
            walk([*path, destination])
    walk(["PLANET_VENOM"])
    visited = {planet for path in paths for planet in path}
    if visited != {planet for _, start, end, _ in actual for planet in (start, end)}:
        raise ValueError("A planet cannot be reached from Venom")
    menu = source.split("void Map_Setup_Menu(void) {", 1)[1].split("void Map_PathStatus_Setup", 1)[0]
    for statement in ("gMissionPlanet[0] = PLANET_VENOM;", "gCurrentLevel = LEVEL_VENOM_2;", "sCurrentPlanetId = PLANET_VENOM;"):
        if statement not in menu:
            raise ValueError("New campaigns do not start at Venom: " + statement)
    blue = ["PLANET_VENOM"]
    while blue[-1] != "PLANET_CORNERIA":
        exits = [end for kind, start, end, _ in actual if kind == "PL_PATH_BLU" and start == blue[-1]]
        if not exits or exits[0] in blue:
            raise ValueError("Default blue route does not reach Corneria")
        blue.append(exits[0])
    default = ["PLANET_VENOM"]
    while default[-1] != "PLANET_CORNERIA":
        exits = graph[default[-1]]
        default.append("PLANET_AREA_6" if len(default) == 1 and escape == "city" else exits[0])
    assert default in paths
    return dict(vanilla_commit=VANILLA, routes=len(actual), planets=len(visited), complete_paths=len(paths),
                mission_counts=sorted({len(path) for path in paths}),
                default_route=default, blue_route=blue, connections=[dict(kind=kind, start=start, end=end, length=int(length))
                                                for kind, start, end, length in actual])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--escape", choices=("city", "temple"), default="city")
    args = parser.parse_args()
    report = verify(args.escape)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(f"Verified {report['routes']} reversed vanilla connections across {report['planets']} planets and {report['complete_paths']} complete paths.")
    print("Default: " + " -> ".join(planet.removeprefix("PLANET_").replace("_", " ") for planet in report["default_route"]))


if __name__ == "__main__":
    main()
