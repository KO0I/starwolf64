#!/usr/bin/env python3
"""Export a ROM-free browser builder from a non-preloaded WASM build."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[2]
ROM = {"size": 12582912, "sha1": "09f0d105f476b00efa5303a3ebc42e60a7753b7a",
       "sha256": "385bcf1901ed12fb1152f3c227d1968cc54ae41e8566da66695df71af40a573f"}


def retain_cartridges(previous, payloads, choices):
    """Carry verified published patches into a ROM-free browser rebuild."""
    previous = Path(previous)
    manifest = json.loads((previous / "site.json").read_text())
    if manifest.get("rom") != ROM:
        raise ValueError("Cartridge base ROM mismatch")
    for campaign in ("original", "reverse"):
        if campaign in choices:
            continue
        choice = manifest["romDownloads"][campaign]
        name = f"rom/{campaign}.patch.json"
        data = (previous / name).read_bytes()
        metadata = manifest["files"][name]
        if (choice["patch"] != name or len(data) != metadata["size"] or
                hashlib.sha256(data).hexdigest() != metadata["sha256"]):
            raise ValueError("Cartridge patch integrity check failed: " + name)
        patch = json.loads(data)
        if (patch["format"] != "starwolf64-delta-v1" or patch["target"] != choice["target"] or
                any(patch["base"].get(k) != v for k, v in ROM.items())):
            raise ValueError("Cartridge patch manifest mismatch: " + name)
        payloads[name] = data
        choices[campaign] = choice


def export(build, output, *, domain=None, original_rom=None, reverse_rom=None, cartridge_site=None):
    build, output = Path(build).resolve(), Path(output).resolve()
    if output in (ROOT, ROOT / "build", ROOT / "build/wasm", build) or output in build.parents:
        raise ValueError("Choose a separate site output directory")
    if output.exists() and any(output.iterdir()):
        previous = output / "site.json"
        if not previous.is_file():
            raise ValueError("Site output contains unrelated files")
        metadata = json.loads(previous.read_text())
        allowed = set(metadata.get("files", {})) | {"site.json", "prepared-assets.json", "CNAME", ".nojekyll"}
        if metadata.get("format") != "starwolf64-wasm-site-v1" or any(
                path.is_symlink() or (path.is_file() and path.relative_to(output).as_posix() not in allowed)
                for path in output.rglob("*")):
            raise ValueError("Site output contains unrelated files")
    cache = (build / "CMakeCache.txt").read_text()
    preload = next((line.split("=", 1)[1] for line in cache.splitlines() if line.startswith("STARSHIP_WASM_PRELOAD_DIRECTORY:")), None)
    if preload != "":
        raise ValueError("Public export requires an explicitly non-preloaded build")
    if "STARSHIP_WASM_DIAGNOSTICS:BOOL=OFF" not in cache.splitlines():
        raise ValueError("Public export requires a release build")
    controller = ROOT / "build/wasm/inputs/gamecontrollerdb.txt"
    if (build / "Starship.data").read_bytes() != controller.read_bytes():
        raise ValueError("Runtime data must contain only the controller database")
    if 'window.STARSHIP_INSTALL_SELECTION=' not in (build / 'Starship.html').read_text():
        raise ValueError('Rebuild the browser runtime to support campaign and pilot selection')
    try:
        from .refresh_mod import verify_sources
    except ImportError:
        from refresh_mod import verify_sources
    verify_sources(ROOT)
    try:
        from .mod_recipe import verify_publication
        from .publication import audit_contents, verify_extractor_package
    except ImportError:
        from mod_recipe import verify_publication
        from publication import audit_contents, verify_extractor_package
    recipe_audit = verify_publication(ROOT)
    verify_extractor_package(build, ROOT)
    sources = {}
    for name in ("index.html", "app.mjs", "prepare-worker.mjs", "files.mjs", "zip.mjs",
                 "sfx-playlist.mjs", "sfx-audio.mjs", "campaigns.mjs", "game-serviceworker.mjs", "offline.mjs"):
        sources[name] = ROOT / "tools/wasm/web" / name
    for name in ("rom-file.mjs", "rom-patch.mjs", "coi-serviceworker.js"):
        sources[name] = ROOT / "browser" / name
    for directory, prefix in ((ROOT / "tools/shared", "shared"), (ROOT / "tools/multiplayer/web", "multiplayer")):
        for path in sorted(directory.iterdir()):
            if path.suffix == ".mjs" and ".test." not in path.name or path.name in ("index.html", "styles.css"):
                sources[prefix + "/" + path.name] = path
    for suffix in ("html", "js", "wasm", "data"):
        sources["runtime/Starship." + suffix] = build / ("Starship." + suffix)
    for suffix in ("mjs", "wasm", "data"):
        sources["extractor/extractor." + suffix] = build / ("extractor." + suffix)
    for name in ("recipe.json", "literals.dat", "restoration.bps", "provenance.json", "archives.json"):
        sources["mod/" + name] = ROOT / "assets/wasm/mod" / name
    sources.update({"start.py": ROOT / "tools/wasm/serve_site.py",
                    "licenses/Starship.md": ROOT / "LICENSE.md",
                    "licenses/Torch": ROOT / "tools/Torch/LICENSE",
                    "licenses/libultraship": ROOT / "libultraship/LICENSE",
                    "licenses/Fast3D.txt": ROOT / "libultraship/src/graphic/Fast3D/LICENSE.txt",
                    "licenses/coi-serviceworker": ROOT / "browser/coi-serviceworker.LICENSE"})
    sources["runtime/sfx-renderer.html"] = ROOT / "tools/wasm/sfx-shell.html"
    contents = {name: path.read_bytes() for name, path in sources.items()}
    try:
        from .sfx_site import files as sound_files
    except ImportError:
        from sfx_site import files as sound_files
    contents.update(sound_files(ROOT))
    try:
        from .downloads import files as download_files
    except ImportError:
        from downloads import files as download_files
    rom_files, rom_downloads = download_files(ROOT, original_rom, reverse_rom)
    if cartridge_site:
        retain_cartridges(cartridge_site, rom_files, rom_downloads)
    contents.update(rom_files)
    contents["README.txt"] = ("Starwolf campaign player\n\nSelect a Star Fox 64 US v1.1 ROM in the browser builder, then choose a campaign and pilots.\nPreparation happens on your device; the ROM is never uploaded.\n\nOriginal restores the original missions and route order with the custom visual assets.\nCustom forward uses the Bolse station and Pigma finale. All three campaigns use Starship. Select local players and start Main Game for co-op. The reverse campaign starts at Venom. Its downloaded .z64 also runs in a compatible N64 emulator with 8 MiB RAM.\n\nChoose ROM (.z64), the default download, to save a cartridge image for your emulator.\nChoose Browser Edition Download (.zip) for the local browser player and Python launcher.\n\nFor a downloaded Browser Edition ZIP, unpack it and run: python3 start.py\nThis uses only Python 3 and opens the game on localhost.\nYou can choose a different port with: python3 start.py --port 8666\nThe player needs HTTP hosting; opening index.html as a file will not run it.\nYour campaign and pilot choices are saved in this copy. All three campaigns keep separate browser save data.\n\nA prepared download contains assets extracted from your ROM. Keep it for your own use.\nSource: https://github.com/KO0I/starwolf64/tree/starwolf/dev\n").encode()
    contents["licenses/restoration-source.json"] = (ROOT / "assets/medusa/source.json").read_bytes()
    contents[".nojekyll"] = b""
    if domain:
        import re
        if not re.fullmatch(r"[a-zA-Z0-9.-]+", domain):
            raise ValueError("Use a domain name without a scheme, path, or port")
        contents["CNAME"] = (domain.lower() + "\n").encode()
    import zipfile
    with zipfile.ZipFile(ROOT / "assets/characters/starwolf64-character-assets.zip") as characters:
        for name in ("CREDITS.md", "README_TheRegressor.txt", "Vitzy_README.md"):
            contents["licenses/characters/" + name] = characters.read(name)
    recipe = json.loads(contents["mod/recipe.json"])
    if recipe["format"] not in ("starwolf64-native-mod-v1", "starwolf64-native-mod-v2") or hashlib.sha1(contents["mod/literals.dat"]).hexdigest() != recipe["literalsSha1"]:
        raise ValueError("Mod recipe integrity check failed")
    archive_digests = json.loads(contents["mod/archives.json"])
    import re
    if set(archive_digests) != {"sf64.o2r", "starship.o2r", "wolfen.o2r"} or any(
            not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value)
            for value in archive_digests.values()):
        raise ValueError("Invalid prepared resource-set identities")
    publication = audit_contents(contents, recipe_audit)
    audit_bytes = (json.dumps(publication, indent=2) + "\n").encode()
    contents["asset-audit.json"] = audit_bytes
    metadata = {name: {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()} for name, data in contents.items()}
    download = [name for name in contents if not name.startswith(("mod/", "extractor/", "rom/")) and name not in ("prepare-worker.mjs", "CNAME", ".nojekyll")]
    control_version = int(subprocess.check_output(["node", "--input-type=module", "-e",
        "import {VERSION} from "+json.dumps((ROOT/"tools/multiplayer/web/protocol.mjs").as_uri())+";process.stdout.write(String(VERSION))"], text=True))
    network = {"schema": 1, "capacity": 4, "controlVersion": control_version}
    identity = {"network":network, "rom":ROM["sha256"], "archives":archive_digests,
                "runtime":{name:metadata[name]["sha256"] for name in metadata if name.startswith("runtime/")}}
    fingerprint = hashlib.sha256(json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    manifest = {"format": "starwolf64-wasm-site-v1", "sourceRevision": subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(), "rom": ROM,
        "modAssetSetSha256": recipe["assetSetSha256"], "archiveDigests":archive_digests,
        "buildFingerprint":fingerprint, "network":network, "files":metadata, "download":download, "romDownloads":rom_downloads,
        "publication":{"format":publication["format"], "policy":"byorom", "audit":"asset-audit.json",
                       "sha256":hashlib.sha256(audit_bytes).hexdigest()}}
    contents["site.json"] = (json.dumps(manifest, indent=2) + "\n").encode()
    contents["prepared-assets.json"] = b'{"format":"starwolf64-prepared-v1","prepared":false}\n'
    staging = output.with_name(output.name + ".staging")
    if staging.exists():
        raise ValueError("Staging directory already exists; inspect it before retrying")
    for name, data in contents.items():
        path = staging / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    if output.exists():
        shutil.rmtree(output)
    staging.rename(output)
    print(f"Exported ROM-free browser builder: {output} ({sum(map(len, contents.values()))} bytes)")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-dir", type=Path, default=ROOT / "build/wasm/public-build")
    parser.add_argument("--output", type=Path, default=ROOT / "build/wasm/site")
    parser.add_argument("--cartridge-site", type=Path, help="Reuse verified ROM patches from an existing site")
    args = parser.parse_args()
    export(args.build_dir, args.output, cartridge_site=args.cartridge_site)


if __name__ == "__main__":
    main()
