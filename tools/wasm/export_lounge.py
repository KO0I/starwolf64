#!/usr/bin/env python3
"""Build the Lounge web release from a checkout and an audited BYOROM runtime."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

from publication import audit_contents

ROOT = Path(__file__).resolve().parents[2]


def git(*args):
    return subprocess.check_output(["git", "-C", ROOT, *args], text=True).strip()


def metadata(data):
    return {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def json_bytes(value):
    return (json.dumps(value, indent=2) + "\n").encode()


def export(runtime_site, output):
    if git("status", "--porcelain"):
        raise ValueError("Use a clean, committed Lounge checkout")

    manifest = json.loads((runtime_site / "site.json").read_bytes())
    prepared = (runtime_site / "prepared-assets.json").read_bytes()
    if manifest.get("publication", {}).get("policy") != "byorom" or json.loads(prepared).get("prepared") is not False:
        raise ValueError("The runtime must be an audited bring-your-own-ROM release")
    contents = {}
    for name, entry in manifest["files"].items():
        path = runtime_site / name
        if not path.resolve().is_relative_to(runtime_site):
            raise ValueError(f"Runtime file is outside the site: {name}")
        data = path.read_bytes()
        if metadata(data) != entry:
            raise ValueError(f"Runtime file failed verification: {name}")
        contents[name] = data

    receipt = contents.pop("asset-audit.json")
    audit = json.loads(receipt)
    if metadata(receipt)["sha256"] != manifest["publication"]["sha256"] or audit_contents(contents, audit["mod"]) != audit:
        raise ValueError("The runtime publication audit failed verification")

    revision = git("rev-parse", "HEAD")
    protocol = ROOT / "tools/multiplayer/web/protocol.mjs"
    version = subprocess.check_output(
        ["node", "--input-type=module", "-e",
         f"import {{VERSION}} from {json.dumps(protocol.as_uri())}; process.stdout.write(String(VERSION));"],
        text=True,
    )
    if int(version) != manifest["network"]["controlVersion"]:
        raise ValueError("The runtime and Lounge have different multiplayer protocol versions")

    for name in ("index.html", "app.mjs"):
        contents[name] = (ROOT / "tools/multiplayer/site" / name).read_bytes()
    for name in ("rom-file.mjs", "rom-patch.mjs", "coi-serviceworker.js"):
        contents[name] = (ROOT / "browser" / name).read_bytes()
    contents["prepare-worker.mjs"] = (ROOT / "tools/wasm/web/prepare-worker.mjs").read_bytes()

    for prefix, directory in (("shared", "tools/shared"), ("multiplayer", "tools/multiplayer/web")):
        for name in tuple(contents):
            if name.startswith(prefix + "/"):
                del contents[name]
        for path in (ROOT / directory).iterdir():
            if path.suffix in (".mjs", ".css", ".html") and ".test." not in path.name:
                contents[f"{prefix}/{path.name}"] = path.read_bytes()

    contents["asset-audit.json"] = json_bytes(audit_contents(contents, audit["mod"]))
    manifest["publication"]["sha256"] = metadata(contents["asset-audit.json"])["sha256"]
    manifest["files"] = {name: metadata(data) for name, data in contents.items()}
    manifest["download"] = sorted(set(manifest["download"]) | {name for name in contents if name.startswith("shared/")})
    manifest["runtimeSourceRevision"] = manifest.get("runtimeSourceRevision", manifest["sourceRevision"])
    manifest["sourceRevision"] = revision
    manifest["sourceRepository"] = git("remote", "get-url", "origin")

    output.mkdir()
    for name, data in {
        **contents,
        "site.json": json_bytes(manifest),
        "prepared-assets.json": prepared,
    }.items():
        path = output / "site" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    for name in ("server.mjs", "web/protocol.mjs", "web/catalog.mjs"):
        path = output / name
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / "tools/multiplayer" / name, path)
    print(f"Exported Lounge {manifest['sourceRepository']} at {revision}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime_site", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    export(args.runtime_site.resolve(), args.output.resolve())
