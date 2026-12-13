# Play Starwolf64 in a browser

Choose your unmodified Star Fox 64 US v1.1 ROM, wait for preparation, then press Play. The default browser edition runs the native Starship engine compiled to WebAssembly with WebGL 2. ROM verification, extraction, and mod assembly happen on your device.

The public site contains the engine, extractor, and a mod recipe. It contains no ROM or extracted base archive. Raw .z64, .v64, and .n64 files are supported, along with a ZIP containing exactly one ROM. The normalized ROM must match the known US v1.1 SHA-256 before extraction.

The browser edition includes the current Wolf, Krystal, Kami, Panther, and Vitzy assets, crew HUD, Medusa updates, and Panther title-eye correction. It applies the Starwolf [dialogue-blip add-on](../docs/dialogue-blips.md) after the character mod. The lead's radio voice follows Pilot 1 and uses the native audio sequence timing and voice-volume setting. Wolf uses Vitzy's voice in Expert mode. The prologue plays the full reversed narration. The older PCM chatter mixer is suppressed while the blip add-on is active.

## Campaign and download choices

**Original**, **Custom forward**, and **Reverse** all run in the same Starship WebAssembly player. Original restores the retail route and missions. Custom forward includes the Bolse station and Pigma finale. Reverse starts at Venom, continues through the reversed map and ends at Corneria.

In Original and Custom forward, press **Start** during a mission intro to begin play, including on your first visit to the mission. The Pigma finale starts its battle when you skip its intro.

Choose **Local players** before pressing **Play**, then choose **Main Game**. Solo uses the full screen. With two to four players, the campaign uses split screen during play and a shared view for cutscenes. Player 1 controls the route, pauses and retries. Other pilots can reconnect and rejoin after a knockout. For keyboard or touch plus gamepads, choose **Keyboard or touch only** for Player 1 so the first gamepad controls Player 2.

All ten browser pilots are available in each campaign. Bill and Katt fly their original fighters and Vitzy flies her custom Bill-derived fighter. Story dialogue uses the selected crew names. The Reverse cartridge supports Wolf, Krystal, Kami, Panther, Bill, Katt and Vitzy. Its co-op entry remains under **Versus**.

Every campaign starts with **Wolf, Krystal, Kami, Panther** in slots 1–4. Those slots take the roles of Fox, Peppy, Slippy and Falco, respectively. New visits start with **Original campaign** and **ROM (.z64)** selected. Returning players keep their custom lineups. Choose a download format, then use **Download**; the in-game download button uses the same choice:

- **ROM (.z64)** reconstructs a cartridge image locally from the supplied base ROM. With the original co-op build included, one ROM offers **Main Game** for the original solo story and **Versus → Co-op Campaign** for 2–4 local players. Co-op requires an Expansion Pak or 8 MiB emulator setting. The Original cartridge uses all ten pilots in Main Game. Choose the four slots before downloading, or change the crew on the browser title screen and use the in-game download button. The title models, cockpit heads, radio portraits and name cards follow that lineup. Set the emulator to 8 MiB or install an Expansion Pak for the selected 3D models. Reverse includes the selected co-op pilot preset and requires 8 MiB RAM. The custom forward campaign currently requires the native browser engine.
- **Browser Edition Download (.zip)** includes the browser engine and a Python 3 localhost launcher, preserving the selected campaign and pilots. Unpack it and run `python3 start.py`. Each campaign has its own browser save. All three work without a remote emulator download.
- **Starship mod** packages the separate `.o2r` asset mod with character credits, installation instructions and a pilot preset. It excludes the base archive, ROM and executable. An O2R does not install custom campaign code or interactive character selection into stock Starship; those features require the matching engine. The preset instructions explain how to apply the settings in that build.

For a browser-only rebuild, retain the published cartridge downloads by passing a checkout of the current Pages site. The exporter checks both patch hashes and their base and target metadata. Fresh local cartridge builds take precedence.

```sh
python3 tools/wasm/run.py public
python3 tools/wasm/export_site.py --cartridge-site ../previous-pages
python3 tools/wasm/check-native-campaigns.py
node --test tools/wasm/web/*.test.mjs
```

The native tests use synthetic course records and simulated pilot updates. Before publishing, play through the Venom transition, both map exits, Titania vehicle selection and Corneria ending with an actual US v1.1 ROM. Check split-screen input, rejoining, pause, and both forward campaigns.

To include the Reverse ROM in an exported site, pass its path and keep its matching build report beside it:

```sh
python3 tools/export_browser_site.py --reverse-rom build/rom/starwolf64-reverse.z64
```

Build the original story/co-op cartridge with `make rom-original` before exporting. The exporter prefers `build/rom/starwolf64-original-coop.z64` and verifies its matching build report. If that build is absent, it falls back to the story-only `browser/wolfen.z64` and omits the co-op description. `--original-rom` overrides this choice.

The exporter links the selected crew from the same verified asset recipe used by the browser. The Original cartridge reserves four 80 KiB model slots in Expansion Pak RAM, starting at 0x807B0000. The portable loader in `tools/n64/roster_loader.bin` is assembled from the adjacent `.S` file. The exporter generates a verified patch, never a full public ROM download. The visitor supplies the base ROM. Reverse exports require the build report's `pilot_preset` descriptor.

Run the campaign/download check against the actual exported site:

```sh
node tools/wasm/check-campaign-options.mjs --site-dir build/wasm/site --rom '/path/to/base.z64' --output build/campaign-choice/browser-check
```

## Crew roster

On the title lineup, press **D-pad left/right** to show an upward selection arrow beneath a pilot. Left/right moves between the four slots; **up/down** cycles Wolf, Panther, Krystal, Kami, Leon, Andrew, and Pigma. Press **B** to close the selector and keep the changes, or **A/Start** to continue. The attract sequence pauses while the selector is open.

Any pilot can occupy any slot. Duplicate pilots receive distinct hue rotations of 0, 90, 180, and 270 degrees. The same selections and colors appear in the title sequence, cockpit heads, radio portraits, and on-foot models. Dialogue and gameplay roles remain tied to their original slots. Native settings and browser local storage remember the roster.

`python3 tools/build_wolfen.py` includes the roster resources in the character mod. For a separate development archive at `build/roster/roster.o2r`, run `python3 -B tools/roster_assets.py`. The normal game archive already includes the roster; keeping the separate archive outside `mods/` prevents an older duplicate from overriding future updates. Verify the asset graph with `python3 -B tools/roster_assets.py --check` and exercise all 2,401 roster combinations with `python3 -B tools/check_crew_roster.py`. The browser check accepts `--crew-roster` with `--game`; it covers every pilot in every slot, duplicate hues, reloading saved choices, and entering the normal menu.

## marain flavor text

Native and WASM builds have marain glyphs for flavor text authored later. ROM builds and ROM worktrees exclude marain. Content chooses the script explicitly per message. Existing dialogue, menus, and controls keep their current behavior.

The alphabet is in [`assets/marain/alphabet.json`](../assets/marain/alphabet.json). Run `python3 -B tools/marain_text.py` to regenerate glyph data, or use `--encode` with case-sensitive phoneme keys to produce an explicit message array. Those internal keys distinguish sounds; they are not Latin capitalization. No flavor dialogue is supplied yet.

## Build the browser edition

Prepare the pinned toolchain once:

```sh
python3 tools/wasm/run.py bootstrap
python3 tools/wasm/run.py dependencies
```

Build and export the ROM-free public site:

```sh
python3 tools/wasm/run.py public
python3 tools/export_browser_site.py --domain play.starwolf64.com
python3 browser/serve.py --port 8641
```

Open http://127.0.0.1:8641/. Both export and preview commands default to WASM. The site is written to `build/wasm/site/`. The exporter can package an existing non-preloaded build without compiling it again. Use `--output /path/to/site` for a separate output directory. It refuses to overwrite unrelated files.

Publish only the exported directory. Keep its licenses and `.nojekyll` file. The `--domain` option writes a CNAME. Omit it for project-path hosting. The WASM workflow builds the same package on `starwolf/dev` and uploads it as an artifact. It does not publish it automatically.

## Optional 6DOF flight mod

Tap **C-right** during flight to toggle **6DOF flight**. On a keyboard, use the **Right arrow**. 6DOF is off by default outside Bolse, and the browser remembers your choice. C-right is light blue when the toggle is available, including during ordinary dialogue. When ROB 64 calls, C-right turns yellow. Press it to answer. Holding C-right toggles once per press. Entering 6DOF plays the map window-open sound. Returning to normal flight plays the map window-close sound.

While enabled, a HUD attitude indicator shows a wireframe outline, a rotating horizon, and a fixed craft marker in the same green as the targeting reticle. A faint translucent green fill marks the ground-facing side; the sky-facing side stays clear. It disappears when the mode is disabled.

For Arwings and Wolfens, move the stick left or right to roll. Releasing it holds the roll angle, and the camera rolls with the ship. Push forward to pitch down and pull back to pitch up relative to the craft. Hold **Z** to yaw left or **R** to yaw right. The native **Invert Y Axis** setting reverses pitch. All-range stages allow full rotation. On-rails stages keep their forward corridor. Boost and brake retain their speed controls. Normal flight uses Z and R for banking and barrel rolls.

## Bolse station mission

Bolse is an enclosed habitat with Corneria's original billboard trees, grass and rock textures, and docks around its inner wall. The approach uses Venom's Andross entrance. Flight uses 6DOF throughout Bolse without changing your saved flight preference for other levels.

Defeat Pinkton and Rucker, two Granga robots at 90% of their original size, and clear the defending fighters. Pinkton is pink and uses a tinted Cyber-Pigma radio portrait. Rucker is blue and uses a cybernetic Pepper portrait. Friendly Andross strikers fire blue lasers that cannot damage you. The HUD shows the remaining hostile count.

Both landing pads stay locked until all hostiles are defeated. Then line up with either wireframe and hold **Brake**, normally **C-down** or the keyboard **Down arrow**. Enter slowly with your wings level and your nose aligned with the approach. Maintain braking and alignment inside the frame to begin touchdown and continue to Venom. A fast, inverted, or off-center approach does not trigger landing.

The native mission check captures the habitat, bosses, radio portraits, strikers, landing guides, and touchdown. It checks independent boss damage, friendly fire, locked pads, rejected approaches, successful landing, and campaign continuation:

```sh
python3 tools/check_bolse_station.py
```

## Refresh assets and audio

After changing mod sources, supply the verified base ROM, `sf64.o2r`, and its matching `audio_data` export, then run:

```sh
python3 tools/wasm/refresh_mod.py
python3 tools/wasm/refresh_mod.py --check
```

The refresh command freezes a reviewed native overlay against verified source resources and compares each reconstructed resource before saving. Supply --base, --rom, --overlay, and --private-project when those inputs are outside the default authoring tree. See the recipe guide for the shader-only port reference. Commit the source changes and all files under `assets/wasm/mod/` together. Public export and CI reject changed source inputs until the snapshot is refreshed. CI needs no private ROM or extracted assets.

See [character integration](../assets/characters/INTEGRATION.md), [the WASM build guide](../tools/wasm/README.md), and [snapshot details](../assets/wasm/README.md).

## Multiplayer and local preparation

Enter Multiplayer / Sargasso Lounge to host or join through WebRTC. Each player prepares their own ROM. Main-page preparation survives entry and return. The signaling service never receives a ROM or distributes prepared assets. See [hosting instructions](../tools/multiplayer/README.md).

Remember this game on this device opts into prepared archive storage. Delete remembered game removes that copy. The ROM itself is never retained. Imported ZIPs must pass actual resource verification. Individual O2Rs, an archive bundle, and the complete game ZIP are generated locally.

## Play and save

The N64 controller supports a proportional stick, A, B, Start, L, R, Z, a D-pad, and four C buttons. Keyboard controls and standard gamepads also work. In all browser campaigns, tap the game screen and press a gamepad button. **Controller captured** confirms the game has focus and can read the controller. Android handles system shortcuts such as Home. Touch gestures and **Enable sound** resume suspended audio.

### Play offline on this device

1. While connected, select your ROM and wait for preparation to finish.
2. Select **Save for offline** and wait for **Saved on this device**.
3. Reopen the same address in the same browser profile and select **Play**. You can switch between the campaigns available when you saved the copy.

The offline copy includes the prepared game and the shared Starship player. Select **Remove offline copy** to free its browser storage. Clearing the site's browser data also removes the offline copy.

Game saves persist in this browser for the site's address. The WASM player keeps a separate save from the legacy emulator. Choosing another ROM after reloading does not clear the WASM save. The runtime accepts a 512-byte native Starship save through its developer file picker. Browser storage restrictions can prevent persistence; the player reports that failure.

Select **Browser Edition Download (.zip)** to download your prepared assets and a Python 3 localhost launcher. Unpack it and run `python3 start.py`. Keep the prepared download for your own use. Opening its HTML through file:// is unsupported. The default **ROM (.z64)** download opens directly in a compatible N64 emulator.

WebGL 2, SharedArrayBuffer, and cross-origin isolation are required. Local preview supplies isolation headers. Static HTTPS hosting uses the included service worker and can reload once on first visit. Chromium gameplay and mobile viewport checks are automated. Actual iPhone Safari behavior and complete campaign play still require device testing.

## Verify the browser build

Run the offline check against an exported site with the Original and Reverse ROM options.

```sh
node tools/wasm/check-offline-play.mjs --site build/wasm/site --rom '/path/to/base.z64'
```

```sh
python3 tools/test_6dof_flight.py -v
python3 tools/check_6dof_native.py --native-build build-cmake
python3 -m unittest discover -s tools/wasm -p 'test_*.py' -v
node --test tools/wasm/web/zip.test.mjs browser/rom-file.test.mjs browser/rom-patch.test.mjs
node tools/wasm/check-webgl.mjs --site --rom '/path/to/base.z64' --site-invalid --site-download --audio-session --audio-resume --touch --voice-blips --save-persistence --output build/wasm/default-browser-check
```

Add `--six-dof` to the browser check to exercise the optional flight mod in Training, including the C-right toggle, radio gating, the rendered attitude indicator, roll retention, local pitch, its saved preference, and restoring standard controls.

The browser check prepares a local ROM, validates the download, enters Training, exercises touch input, measures audio, verifies voice routing and mute, and reloads to compare persisted save bytes. It rejects upload requests.

## Use the legacy emulator

The previous EmulatorJS player remains available explicitly:

```sh
python3 tools/export_browser_site.py --runtime emulator
python3 browser/serve.py --runtime emulator --port 8642
```

Its export remains `browser/runtime/site/`. Its checks are `browser/check-browser.mjs`, `browser/check-controls.mjs`, and `browser/check-audio.mjs`.

## Connect the game domain

The game is hosted at play.starwolf64.com. The main GitHub Pages site at chipchirp.digital has its own repository and settings.

In the starwolf64 repository's Settings, Pages, set Custom domain to play.starwolf64.com. This repository-level setting leaves the account's main site unchanged.

In the Squarespace Domains dashboard, open starwolf64.com, then DNS, DNS Settings, and Custom Records. Add this record:

| Host | Type | Data |
| --- | --- | --- |
| play | CNAME | ko0i.github.io |

Use the default TTL. The CNAME target has no repository path and no https:// prefix. A Git submodule is not needed; the game repository has its own Pages deployment. Keep unrelated email and verification records.

To send visitors from starwolf64.com to the game, open Website, Domain Forwarding Rules, Add rule:

| Field | Value |
| --- | --- |
| Subdomain | @ |
| Website URL | play.starwolf64.com |
| Redirect | Temporary 302 during setup |
| Path forwarding | Remove paths |

Save the forwarding rule and retain the play CNAME. Squarespace manages the root domain's forwarding records. This rule applies to starwolf64.com, not chipchirp.digital. No change to the www record is required.

Enable Enforce HTTPS for the game repository once GitHub has issued its certificate. DNS and forwarding changes can take 24 to 48 hours to appear everywhere.

For an interactive walkthrough, run:

~~~sh
bash tools/setup-domain.sh
~~~

References:

- [GitHub custom domains](https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/managing-a-custom-domain-for-your-github-pages-site)
- [Squarespace DNS settings](https://support.squarespace.com/hc/en-us/articles/360002101888-Edit-your-domain-s-DNS-records)
- [EmulatorJS options](https://emulatorjs.org/docs/options/)
- [coi-serviceworker](https://github.com/gzuidhof/coi-serviceworker)
