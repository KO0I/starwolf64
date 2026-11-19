#!/usr/bin/env python3
"""Build the reverse-story ROM foundation with the imported Bolse port and 6DOF on."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

from check_reverse_routes import verify

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-rom", type=Path, default=ROOT / "build/rom/6dof/starwolf64-flight.z64")
    parser.add_argument("--output", type=Path, default=ROOT / "build/rom/starwolf64-reverse.z64")
    parser.add_argument("--build-dir", type=Path, default=ROOT / "build/rom/reverse")
    parser.add_argument("--toolchain", type=Path, default=Path("/opt/libdragon/bin"))
    args = parser.parse_args()
    routes = verify()
    print("Building reverse-story ROM foundation. 6DOF starts enabled; Expansion Pak required.", flush=True)
    print("Venom, Titania, and the reversed map are merged native source; their N64 integration is pending.", flush=True)
    subprocess.run([sys.executable, "-B", str(ROOT / "tools/build_bolse_rom.py"),
                    "--input-rom", str(args.input_rom.resolve()), "--output", str(args.output.resolve()),
                    "--build-dir", str(args.build_dir.resolve()), "--toolchain", str(args.toolchain.resolve())],
                   cwd=ROOT, check=True)
    report = json.loads(args.output.with_suffix(".json").read_text())
    report["campaign"] = dict(name="reverse-story", status="rom-foundation", flight_mode="6dof",
        flight_starts_enabled=True, route_graph_target="vanilla-reversed", native_routes=routes,
        n64_missions=dict(bolse="ported", venom="native-source-merged", titania="native-source-merged"),
        n64_route_graph="pending", boot_mission="bolse", bolse_continuation="vanilla-venom-1")
    args.output.with_suffix(".json").write_text(json.dumps(report, indent=2) + "\n")
    print("Reverse-story ROM foundation:", args.output)


if __name__ == "__main__":
    main()
