#!/usr/bin/env python3
"""Render the menu and interface SFX as an offline listening playlist."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import wave
import zipfile
import numpy as np
from export_ost import build

ROOT = Path(__file__).resolve().parents[1]
FORMAT = "starship-sfx-playlist-v1"
from sfx_catalog import catalog, UNUSED

def read_pcm(path):
    with wave.open(str(path)) as stream:
        assert (stream.getframerate(), stream.getnchannels(), stream.getsampwidth()) == (32000, 2, 2)
        return np.frombuffer(stream.readframes(stream.getnframes()), dtype="<i2").reshape(-1, 2).copy()

def write_pcm(path, pcm):
    with wave.open(str(path), "wb") as stream:
        stream.setnchannels(2); stream.setsampwidth(2); stream.setframerate(32000)
        stream.writeframes(pcm.astype("<i2").tobytes())

def verify(output):
    report = json.loads((output / "manifest.json").read_text())
    assert report["format"] == FORMAT
    assert [(r["symbol"], r["sfx_id"]) for r in report["tracks"]] == [
        (r["symbol"], r["sfx_id"]) for r in catalog()]
    for row in report["tracks"]:
        path = output / row["file"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == row["sha256"], row["symbol"]
        pcm = read_pcm(path)
        assert len(pcm) == row["frames"], row["symbol"]
        assert np.max(np.abs(pcm.astype(np.int32))) > 8, row["symbol"]
        assert not np.any((pcm == 32767) | (pcm == -32768)), row["symbol"]
    playlist = (output / "Starship sound effects.m3u8").read_text()
    assert playlist.count("#EXTINF:") == len(report["tracks"])
    assert all(row["file"] in playlist for row in report["tracks"])
    mix = read_pcm(output / "Starship sound effects.wav")
    assert len(mix) == sum(r["frames"] + 16000 for r in report["tracks"])
    assert "__PLAYLIST_JSON__" not in (output / "index.html").read_text()
    bundle = output.parent / "Starship-sound-effects.zip"
    with zipfile.ZipFile(bundle) as archive:
        assert archive.testzip() is None
        for name in ["index.html", "manifest.json", "Starship sound effects.m3u8",
                     "Starship sound effects.wav"] + [r["file"] for r in report["tracks"]]:
            assert archive.read(name) == (output / name).read_bytes(), name
    print(json.dumps(dict(verified_tracks=len(report["tracks"]), channels=2, sample_rate=32000,
        mix_seconds=round(len(mix)/32000, 2), clipped_samples=0, archive_verified=True), indent=2))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "exports/starship-sfx")
    parser.add_argument("--build-dir", type=Path, default=ROOT / "build-cmake")
    parser.add_argument("--only", nargs="+", help="Trial-render these suffixes without packaging")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    output = args.output.resolve()
    if args.check:
        verify(output); return
    records = catalog()
    if args.only:
        unknown = set(args.only) - {r["symbol"][6:] for r in records}
        if unknown: parser.error("Unknown sounds: " + ", ".join(sorted(unknown)))
        records = [r for r in records if r["symbol"][6:] in args.only]
    work = output / "work"; work.mkdir(parents=True, exist_ok=True)
    (output / "WAV").mkdir(exist_ok=True)
    executable = build(work, args.build_dir.resolve(), ROOT / "tools/render_sfx.cpp", "Starship-sfx")
    session = work / "session"; session.mkdir(exist_ok=True); (session / "mods").mkdir(exist_ok=True)
    for name in ("sf64.o2r", "starship.o2r", "gamecontrollerdb.txt"):
        source = ROOT / name if name == "sf64.o2r" else args.build_dir.resolve() / name
        destination = session / name
        if source.exists() and not destination.exists(): destination.symlink_to(source)
    (session / "starship.cfg.json").write_text(json.dumps({"Window": {"Width": 320, "Height": 240}, "Audio": {"Channels": 2}}))
    env = dict(os.environ, SHIP_HOME=str(session), SDL_AUDIODRIVER="dummy", LIBGL_ALWAYS_SOFTWARE="1")
    source_hash = hashlib.sha256((ROOT / "sf64.o2r").read_bytes()).hexdigest()
    signature = hashlib.sha256((ROOT / "tools/render_sfx.cpp").read_bytes() + executable.read_bytes()).hexdigest()
    for row in records:
        name = row["symbol"][6:]
        raw = work / (name + ".wav"); log = work / (name + ".log"); capture = work / (name + ".json")
        key = dict(renderer=signature, source=source_hash, sfx_id=row["sfx_id"], audio_spec=row["audio_spec"])
        if not raw.exists() or not capture.exists() or json.loads(capture.read_text()) != key:
            print(f'Rendering {row["track"]:02d}: {row["title"]}', flush=True)
            with log.open("w") as stream:
                subprocess.run(["xvfb-run", "-a", str(executable), row["sfx_id"], str(row["audio_spec"]), str(raw)],
                    cwd=session, env=env, stdout=stream, stderr=subprocess.STDOUT, check=True)
            capture.write_text(json.dumps(key))
        assert "SFX_CAPTURE" in log.read_text(), name
        pcm = read_pcm(raw)
        active = np.flatnonzero(np.max(np.abs(pcm.astype(np.int32)), axis=1) > 8)
        if len(active) == 0: raise RuntimeError("Silent effect: " + name)
        pcm = pcm[max(0, int(active[0]) - 1600):min(len(pcm), int(active[-1]) + 9601)]
        destination = output / row["file"]; write_pcm(destination, pcm)
        peak = int(np.max(np.abs(pcm.astype(np.int32))))
        clipped = int(np.count_nonzero((pcm == 32767) | (pcm == -32768)))
        if clipped: raise RuntimeError("Clipped effect: " + name)
        row.update(frames=len(pcm), seconds=round(len(pcm)/32000, 3), peak=peak,
            capped="capped=1" in log.read_text(), sha256=hashlib.sha256(destination.read_bytes()).hexdigest())
        print(f'  {row["seconds"]}s, peak {peak}', flush=True)
    if args.only: return
    report = dict(format=FORMAT, tracks=records, source_archive_sha256=source_hash,
        sample_rate=32000, channels=2, sfx_volume=85,
        method="Native game SFX sequence interpreter, synthesizer, soundfonts and reverb; music and dialogue muted.",
        loop_policy="Sustained effects played for up to two seconds before release. One-shot effects retain their natural tail, with a ten-second safety cap.",
        unused_definitions=sorted("NA_SE_" + name for name in UNUSED))
    (output / "manifest.json").write_text(json.dumps(report, indent=2) + "\n")
    template = (ROOT / "tools/sfx_playlist.html").read_text()
    assert template.count("__PLAYLIST_JSON__") == 1
    (output / "index.html").write_text(template.replace("__PLAYLIST_JSON__", json.dumps(records).replace("<", "\\u003c")))
    (output / "Starship sound effects.m3u8").write_text("#EXTM3U\n" + "".join(
        f'#EXTINF:{r["seconds"]},{r["title"]} - {r["symbol"]}\n{r["file"]}\n' for r in records))
    mix = np.concatenate([part for r in records for part in
        (read_pcm(output/r["file"]), np.zeros((16000, 2), dtype="<i2"))])
    write_pcm(output / "Starship sound effects.wav", mix)
    (output / "README.txt").write_text("Starship sound effects\n\nOpen index.html and click Play all. No server or internet needed.\n"
        "The M3U8 playlist also opens in VLC and other local audio players.\n"
        "The continuous WAV contains the same clips with half-second gaps.\n"
        "Native game audio engine; stereo 16-bit PCM WAV at 32 kHz, no normalization.\n"
        + report["loop_policy"] + "\nUnused definitions are omitted.\n")
    bundle = output.parent / "Starship-sound-effects.zip"
    with zipfile.ZipFile(bundle, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(output.iterdir()):
            if path.is_file(): archive.write(path, path.name)
        for path in sorted((output / "WAV").glob("*.wav")): archive.write(path, path.relative_to(output))
    verify(output)
    print("Playlist: " + str(output / "index.html"), flush=True)
    print("Archive: " + str(bundle), flush=True)

if __name__ == "__main__":
    main()
