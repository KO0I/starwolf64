# Verify radio colors and record the result

Run the configured reverse-campaign ROM check from the repository root.

```sh
./tools/worktree-verify --target kropotkin
./tools/worktree-status --target kropotkin
```

The verifier resolves the worktree through `tools/worktrees.json`. It opens the existing artifact in headless Chromium, runs the radio fixtures, and writes the latest result to that worktree's `build/worktree-status/radio-colors.json`. The status command remains read-only.

The ROM checker requires Node with built-in WebSocket support, Chromium at `/usr/bin/chromium`, Python with Pillow, and access to the pinned EmulatorJS 4.2.3 CDN. Its fixture uses US 1.1 RAM addresses. If a ROM boots elsewhere, the checker requests the title scene through the game's next-state variable. A failed transition does not establish whether its dialogue colors are correct.

To test a different existing ROM in the same worktree, supply its relative path.

```sh
./tools/worktree-verify --target kropotkin --artifact build/rom/standard/starwolf64-base.z64
```

The receipt names the exact artifact tested. An override does not verify the default release artifact. The verifier does not rebuild, patch, merge, or copy game files.

## Interpret the result

The ROM check requires red Wolf dialogue and blue enemy dialogue in both speaking and static frames. It seeds RAM fixtures and checks rendered pixels. It does not claim controller-only gameplay or test every campaign scene.

A `recorded-pass` requires the following evidence.

- The checker exited successfully and produced a new report in this run's unique output directory.
- The report identifies the actual artifact hash and all required rendered cases.
- Source snapshots, artifact hashes, and verifier hashes agree before and after the run.
- The status command can still match those source, artifact, verifier, and report hashes.

Each attempt replaces the old receipt with `running` before preflight. A missing file, checker error, timeout, or interrupted run cannot leave an earlier pass authoritative. Completed failures appear as `recorded-fail`. A force-killed verifier can leave `running`, which is nonpassing. Logs and reports remain under `build/worktree-status/runs/` for inspection.

The latest failure remains visible even if source subsequently changes. Rerun verification after fixing its cause. Source or artifact changes after a successful run make that result `stale`.

The exit codes are 0 for a completed pass, 1 for a failed attempt or another running verifier, and 2 for invalid configuration or an unsupported target. Use `--timeout SECONDS` to change the 240-second checker timeout. Same-target runs use a lock and cannot overwrite one another's active receipt.

## Configure a native diagnostic target

Use a separate native target or an integration target with a `radio_verification` profile. Specify `surface: "native"`, `campaign: "reverse"`, the worktree-relative executable in `artifact`, and the existing asset build directory in `native_build`. The current registry deliberately has no default native profile.

Include `src`, `include`, `tools/preview_reverse_titania.py`, `tools/crew_portraits.py`, and `assets/crew_portraits` in that target's radio input scope. The native runner refuses an incomplete helper scope. It also hashes the executable, required runtime archives, configuration, save, controller database, and all mod archives. These paths must remain inside the target worktree and cannot use symlinks.

The native checker needs GDB, Xvfb, ImageMagick's `import`, and Pillow. It creates an isolated runtime beneath its run directory. It checks 192 speaker, portrait, static, and arena combinations plus four rendered standard and Titania dialogue cases. It requires a reverse-campaign executable with the relevant debug symbols and scene support.

## Keep unsupported targets unverified

Voline's existing WASM exports can drive controls and audio but cannot select and identify radio speakers. It needs a browser speaker probe and its own renderer checker. A native result cannot verify a WASM target. OEM and selectable-campaign behavior also need distinct expectations before enabling profiles.

Existing artifacts have unknown build provenance. These receipts establish which local source and artifact were present during a test; they do not establish that the artifact was built from that source. No deployment is inspected.
