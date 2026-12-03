#!/usr/bin/env python3
"""Preview web/runtime changes against an existing verified ROM-free mod export."""
import argparse
import hashlib
import json
from pathlib import Path
from sfx_site import files as sound_files

ROOT=Path(__file__).resolve().parents[2]

def export(base,build,output):
    manifest=json.loads((base/"site.json").read_text())
    if manifest["format"]!="starwolf64-wasm-site-v1" or json.loads((base/"prepared-assets.json").read_text())["prepared"]:
        raise ValueError("Preview requires an existing ROM-free builder")
    contents={}
    for name,record in manifest["files"].items():
        relative=Path(name)
        if relative.is_absolute() or ".." in relative.parts or (base/name).is_symlink():
            raise ValueError("Invalid builder path")
        data=(base/name).read_bytes()
        if len(data)!=record["size"] or hashlib.sha256(data).hexdigest()!=record["sha256"]:
            raise ValueError("Existing builder failed verification: "+name)
        contents[name]=data
    if (build/"Starship.data").read_bytes()!=(ROOT/"build/wasm/inputs/gamecontrollerdb.txt").read_bytes():
        raise ValueError("Runtime must contain only the controller database")
    for name in ("index.html","app.mjs","sfx-audio.mjs","sfx-playlist.mjs"):
        contents[name]=(ROOT/"tools/wasm/web"/name).read_bytes()
    for suffix in ("html","js","wasm","data"):
        contents["runtime/Starship."+suffix]=(build/("Starship."+suffix)).read_bytes()
    contents["runtime/sfx-renderer.html"]=(ROOT/"tools/wasm/sfx-shell.html").read_bytes()
    contents.update(sound_files(ROOT))
    if any(Path(name).suffix.lower() in (".wav",".mp3",".flac",".o2r",".z64",".n64") for name in contents):
        raise ValueError("Original audio/game assets cannot be hosted")
    manifest["files"]={name:{"size":len(data),"sha256":hashlib.sha256(data).hexdigest()} for name,data in contents.items()}
    manifest["download"]=[name for name in contents if not name.startswith(("mod/","extractor/"))
        and name not in ("prepare-worker.mjs","CNAME",".nojekyll")]
    if output.exists() and any(output.iterdir()):
        previous=json.loads((output/"site.json").read_text())
        allowed=set(previous["files"])|{"site.json","prepared-assets.json"}
        if any(p.is_file() and p.relative_to(output).as_posix() not in allowed for p in output.rglob("*")):
            raise ValueError("Output contains unrelated files")
    for name,data in contents.items():
        path=output/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
    (output/"site.json").write_text(json.dumps(manifest,indent=2)+"\n")
    (output/"prepared-assets.json").write_text('{"format":"starwolf64-prepared-v1","prepared":false}\n')
    print("Verified ROM-free sound preview: "+str(output))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base",type=Path,default=ROOT/"build/wasm/site")
    p.add_argument("--build-dir",type=Path,default=ROOT/"build/wasm/public-build")
    p.add_argument("--output",type=Path,default=ROOT/"build/wasm/sfx-site")
    a=p.parse_args();export(a.base.resolve(),a.build_dir.resolve(),a.output.resolve())
