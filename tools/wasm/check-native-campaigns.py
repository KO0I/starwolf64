"""Run ROM-free campaign logic tests with the public build's actual WASM headers."""
from pathlib import Path
import json
import shlex
import subprocess

root = Path(__file__).resolve().parents[2]
build = root / "build/wasm/public-build"
commands = json.loads((build / "compile_commands.json").read_text())
command = next(c for c in commands if c["file"].endswith("/fox_campaign.c"))
flags = shlex.split(command["command"])
flags = flags[:flags.index("-o")]
for source in sorted(Path(__file__).resolve().with_name("tests").glob("*.c")):
    output = build / ("test-" + source.stem + ".js")
    subprocess.run([*flags, "-O2", "-UNDEBUG", "-w", str(source), "-o", str(output)],
                   cwd=command["directory"], check=True)
    subprocess.run(["node", str(output)], check=True, timeout=30)
    print("PASS", source.stem)
