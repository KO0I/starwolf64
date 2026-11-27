# Record a reverse-campaign playthrough

Run from the reverse ROM worktree:

```sh
cd /home/amber/proj/Starship-rom-reverse
make record-rom-reverse
```

This builds the ROM, starts a local `parallel_n64` emulator in Chromium, navigates
the title and map using controller input, records Venom's full intro, and runs a
short firing, steering, braking, and boosting sequence. The tool prints the path
to an HTML playback page when it finishes.

To record an existing ROM without rebuilding:

```sh
node tools/record_reverse_rom.mjs \
  --rom build/rom/starwolf64-reverse.z64 \
  --output build/recordings/venom-intro \
  --gif --gif-start 60 --gif-seconds 20
```

The output directory must be new. Existing recordings are never overwritten.
The adjacent ROM build JSON supplies the reverse mission symbols. Node 22 or
newer, Chromium, and ffmpeg with libx264 are required. Set `CHROMIUM` to use a
different Chromium executable. The emulator executes locally; its pinned
EmulatorJS 4.2.3 runtime downloads from the CDN at startup, so internet access is
currently required. The ROM is served only on loopback and is not uploaded.

## Playback files

Open `index.html` in a browser. It contains a seekable MP4 and a timestamped
screenshot gallery. The directory also contains:

- `playthrough.mp4`: the complete recorded sequence, without audio.
- `preview.gif`: an optional short, looping preview, also without audio.
- `screenshots/`: PNGs at five-second intervals and named script checkpoints.
- `manifest.json`: ROM hash, requested capture rate, actual duration/frame count,
  script steps, state observations, and completion or error details.
- `plan.json`: the exact input plan used for the run.
- `inputs.json`: timestamped controller events actually sent to the emulator.

Capture defaults to 12 frames per second at 640×480. `--fps 20` increases the
capture rate; `--screenshots 2` saves more gallery images. The recording preserves
elapsed time even when individual captures are slow. The GIF defaults to the
first 20 seconds, is limited to 480 pixels wide and 10 fps, and can be placed
anywhere in the run using `--gif-start` and `--gif-seconds`.

The temporary Chromium profile is removed after each run. Source frames are
removed after successful encoding unless `--keep-frames` is set. Frames are
retained if encoding fails. Ctrl-C during playback releases script-held buttons
and exports the partial recording. Failed or interrupted sequences are marked
as such in the manifest and return a nonzero exit status.

## Automated sequences

A shorter example skips the intro and exercises flight controls:

```sh
node tools/record_reverse_rom.mjs \
  --script tools/recordings/flight-controls.json \
  --output build/recordings/flight-controls --gif
```

A custom plan is a JSON object with `version: 1`, an optional `name`, and ordered
`steps`. Each step has one action and can have a human-readable `label`:

```json
{
  "version": 1,
  "name": "Venom brake recording",
  "steps": [
    { "navigate": "flight", "skipIntro": true, "timeoutMs": 180000 },
    { "waitFor": { "level": 19, "playerState": 3 }, "timeoutMs": 10000 },
    { "hold": { "fire": 1, "right": 0.25 }, "durationMs": 1500 },
    { "hold": { "c-down": 1 }, "durationMs": 700, "label": "Brake" },
    { "waitMs": 2000 },
    { "screenshot": "After braking" }
  ]
}
```

| Action | Behavior |
| --- | --- |
| `navigate: "map"` | Presses title/menu buttons until the campaign map initializes. |
| `navigate: "flight"` | Navigates menus and launches the selected mission; waits for active flight. `skipIntro: true` sends START during the intro. |
| `hold: {button: strength}` | Holds one or more buttons for `durationMs`, then releases them. Strength is 0–1; stick directions support fractional values. |
| `waitMs: number` | Lets the game run without adding input. |
| `waitFor: {field: value}` | Waits until all specified state fields match; defaults to a 30-second timeout. |
| `screenshot: "label"` | Adds a named screenshot to the gallery. |

Buttons: `fire`, `bomb`, `start`, `r`, `z`, `right`, `left`, `down`, `up`,
`c-right`, `c-left`, `c-down`, and `c-up`. In this ROM, C-left boosts, C-down
brakes, and C-right toggles flight mode when the game's radio gating allows it.

State fields: `game`, `play`, `frame`, `level`, `playerState`, `map`,
`mapInitialized`, `current`, `mission`, `venom`, and `csFrame`. Values use the
original game's numeric enums. Useful values are `game: 4` for the map,
`game: 7` for gameplay, `play: 2` for the running mission, `playerState: 3` for
active flight, and `level: 19` for Venom 2. `venom` is the reverse mission phase:
0 cloud opening, 1 arrival, 2 battle, 3 departure, 4 escape.

`--seconds` sets a total recording safety limit (default 420 seconds, maximum
two hours). Step timeouts and holds use elapsed wall time, so they are not
frame-exact replays across machines. Prefer state waits for scene transitions.
`--headed` displays the emulator window while the script runs.

The built-in sequence covers entry, intro, and a short flight demonstration.
It does not defeat bosses or complete the campaign automatically. Longer runs
need authored controller sequences. The recorder reads game state for navigation
and observations; it does not write RAM, skip objectives through fixtures, or
claim a successful mission based on a completed script.

## Check the tool

```sh
node --test tools/record_reverse_rom.test.mjs
node tools/record_reverse_rom.mjs --help
```

For an end-to-end check, run one of the commands above, confirm `status` is
`completed` in `manifest.json`, inspect the screenshots, and play the exported
MP4. The ROM build report is required; this recorder targets the reverse cartridge,
not arbitrary N64 games.
