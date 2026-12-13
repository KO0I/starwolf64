# Play a browser-hosted match

The host prepares a Star Fox 64 US v1.1 ROM or imports a prepared game. Guests enter the room code and receive the three prepared archives over WebRTC. Each guest verifies the files and runs their own game view. The signaling server handles room membership and connection setup.

## Build and host

Use the pinned dependencies in [the WASM guide](../wasm/README.md):

```sh
python3 tools/wasm/run.py configure
python3 tools/wasm/run.py build
python3 tools/wasm/export_site.py --build-dir build/wasm/game --output build/wasm/site
node tools/multiplayer/server.mjs --host 127.0.0.1 --port 8670 --site-dir build/wasm/site
```

Open http://127.0.0.1:8670/ and enter **Multiplayer / Sargasso Lounge**. Create a room, share the code with your guests, then choose your ROM or import a prepared ZIP. Guests can enter the room while you prepare. Once their files arrive, each player confirms a pilot, aircraft, and hue. Valid confirmations register automatically; repeated pilots receive distinct hues.

Leaving the Lounge hands the room to the earliest guest still present. If the host closes their tab or loses the signaling connection, the server waits 30 seconds for their heartbeat before promoting a guest. The room code stays valid. A match in progress returns to the Lounge, where the new host can launch with the last synchronized settings and pilot selections. The room closes when its last player leaves or times out.

The roster shows **Logging in** on entry. During extraction, guests see the host’s **Hacking** progress. Guests receiving files appear as **Synchronizing** with rising rainbow glyphs. Verified players have a **?** portrait until they confirm a pilot. Pilot and ship stay private until confirmed. Editing before spawning withdraws confirmation. Active pilots remain fixed.

Each viewer derives confirmed portraits and hue-coordinated wireframes from their own archives. Unprepared viewers see code rain. Reduced-motion preferences use static glyphs. Main-page preparation survives entry into Sargasso and return.

**Remember this game on this device** opts into prepared archive storage. **Delete remembered game** deletes the saved copy and keeps the current in-memory game. The ROM is never retained. Individual O2Rs, an archive bundle, and a complete browser-game ZIP are generated locally. Imports must pass actual resource-set digests, even when their own manifests and hashes agree.

## Playable scope

For battle, choose **Points** and one of eight arenas. Corneria and Bolse Interior are joined by six campaign locations: Venom Showdown, Corneria Granga Battlefield, Fortuna Base, Katina Frontline Base, Sector Z Great Fox, and Bolse Exterior. Confirm your loadout and choose **Start game**. Guests confirm their pilots and choose **Join game** once the host starts.

For story, select **Main game co-op** and one crew. Players use that crew's matching aircraft. The host chooses missions on the native story map and controls supported cutscene skips. Guest Start presses stay local. Guests join once and follow supported transitions. Corneria supports rails and all-range flight with up to four total players. Other missions leave guests waiting while the host continues.

Each browser uses one camera and the single-player HUD. Arrow keys or WASD steer, Z or Space fires, X drops a bomb, Shift boosts, Ctrl brakes, and Q/E roll. Loading, timeout, or departure never pauses the host.

Selected hulls are Arwing, Wolfen, Katt's fighter, and Vitzy's fighter. Lasers use accepted hues. Arwing retains Star Fox engine colors and blue radar; other aircraft use selected engine hues and purple radar. Katt and Vitzy have intact hulls only. Vitzy's pilot is unavailable as **portrait pending**.

Bolse Interior is a contained aerial arena with the habitat's gardens, terraces, docking decks, and entrance barrier. It uses 6DOF flight, collision with the station, and arena-specific spawns and pickups. It shares the existing Points rules and selected ships. Its campaign AI, mission docking sequence, and on-foot play are outside this battle entry.

Rooms hold eight people; this engine admits the first four slots. The original Katina Time and Sector Z battle-menu layouts are separate from their playable campaign arenas. Those layouts, eight-player Venom team battles, vehicle switching, distinct in-game pilot heads, and remaining co-op missions need further work.

## Tailscale

```sh
node tools/multiplayer/server.mjs --host 127.0.0.1 --port 8670 --origin https://your-node.your-tailnet.ts.net:8670 --site-dir build/wasm/site
tailscale serve --bg --https=8670 http://127.0.0.1:8670
```

HTTPS or localhost is required for shared WASM memory. Restart after exporting: the server pins the audited snapshot at startup. It rejects prepared sites, missing receipts, changed files, and paths outside the manifest. Legacy archive, portrait, and geometry routes stay blocked. The old --game-dir and --game-assets options are removed.

Neb serves HTTPS and TURN over the same TLS-terminated Funnel listener on port 443. Set `LOUNGE_INGRESS_PORT=8671` to enable the loopback listener that routes HTTP to the Lounge and TURN to coturn on port 3478 (`LOUNGE_LOCAL_TURN_PORT`). Forward public port 443 with `tailscale funnel --bg --tls-terminated-tcp=443 tcp://127.0.0.1:8671`. Set `LOUNGE_TURN_URL` to the public `turns:` URL on port 443 and `LOUNGE_TURN_FALLBACK_URL` to the existing port 8443 URL. Forward port 8443 to the same ingress so both relay paths use the configured source address. Set `LOUNGE_TURN_SOURCE_ADDRESS` to a non-loopback IPv4 address assigned to the pod. Coturn reports that address to Firefox in the allocation response. Both URLs use credentials signed with `LOUNGE_TURN_SECRET_FILE`.

Nepthys can expose a third public ingress to the same authenticated coturn backend. Bind a private host directory into the Lounge container and set `LOUNGE_TURN_SOCKET` to the Unix socket inside that mount. A loopback-only systemd socket proxy forwards to the host path of that socket. Funnel can publish the loopback port on an unused public port. Set `LOUNGE_TURN_BACKUP_URL` to that public `turns:` URL. The listeners share the same TURN credentials, allocations, and allowed peer addresses.

Signaling carries membership, offers, answers, and ICE candidates. WebRTC carries status, confirmed choices, controls, and native world images. Neither carries ROMs or archives. Compatibility covers runtime, schema, ROM revision, and all three semantic resource sets. ZIP compression and timestamps do not change resource identity. Optional STUN/TURN uses --ice-config /path/to/ice-servers.json; local tests do not prove connectivity through every remote network.

## Verify

Supply a running audited service and a local ROM. Chromium is required at /usr/bin/chromium.

```sh
node --test tools/multiplayer/*.test.mjs tools/shared/*.test.mjs
python3 tools/multiplayer/generate-scene-schema.py --check
node tools/multiplayer/check-game-browser.mjs --sign-in --rom /path/base.z64 --url http://127.0.0.1:8670/multiplayer/ --output build/byorom-sign-in
node tools/multiplayer/check-game-browser.mjs --stage bolse_interior --ship-models --rom /path/base.z64 --url http://127.0.0.1:8670/multiplayer/ --output build/byorom-ships
node tools/multiplayer/check-game-browser.mjs --campaign --campaign-route --campaign-four --campaign-checkpoint --campaign-return-map --rom /path/base.z64 --url http://127.0.0.1:8670/multiplayer/ --output build/byorom-campaign
node tools/multiplayer/check-audio-browser.mjs --rom /path/base.z64 --url http://127.0.0.1:8670/multiplayer/ --output build/byorom-audio
```

Use --arena-preview with --stage bolse_interior for a focused starting-view check, or --stage corneria for a flight smoke check. The Bolse image check requires visible garden colors and varied station surfaces; a flat fog view fails.

Use --site-dir /path/to/audited/site instead of --url to have the gameplay checker start and stop its own signaling server on a free port. Reports and screenshots go to the selected directory. The campaign checkpoint starts near the end of rails. Return-map verification uses debug completion and does not prove a boss defeat. Omit those flags for an ordinary route flight. Use --native-menu to activate the actual native Multiplayer menu. The setup checker also accepts --rom and --url.

To test every playable Points map with a host and three guests, set `ROM` to your local US 1.1 ROM and run the following from the repository root. Each run saves native stage and rule values, controller and movement observations, and two gameplay screenshots.

```sh
for map in corneria bolse_interior venom_showdown corneria_granga fortuna_base katina_base sector_z_great_fox bolse_exterior; do
  node tools/multiplayer/check-game-browser.mjs --four-points --stage "$map" \
    --site-dir build/wasm/site --rom "$ROM" --output "build/points-tests/$map" || exit 1
done
```

For repeat runs, replace `--rom "$ROM"` with `--prepared-zip /path/to/Starwolf-archives.zip`. Each test browser opens the local bundle through Sargasso’s import control and verifies the archive digests against the build.

## Maintain assets

See [the recipe guide](../../assets/wasm/README.md) for source-bound mod freezing, [the bridge reference](../../docs/multiplayer-wasm-bridge.md) for scene ownership, and [merge readiness](../../docs/plans/multiplayer-merge-readiness.md) for campaign release checks. The offline wireframe exporter remains an authoring diagnostic. Its generated geometry is excluded from publication.

The authored habitat import is repeatable with python3 -B tools/multiplayer/import-bolse-interior.py --source-root /path/to/authoring/worktree. Its source receipt is tools/multiplayer/bolse-interior-source.json. The multiplayer implementation imports geometry and collision only. Textures still resolve from each browser's verified game archives. Imported C geometry and source tracking do not add extracted assets to the hosted site.

Set `LOUNGE_PASSWORD_FILE` to the path of a read-only secret file to require a shared password across the Lounge site, room API and relay credential endpoint. Serve the Lounge over HTTPS. One successful sign-in admits the public IP for 14 days. Set `LOUNGE_ADDRESS_FILE` to a writable SQLite path to keep grants through restarts. The database stores keyed address hashes. Rotating the passphrase invalidates existing grants. “Don’t”, “Don't” and “Dont” are interchangeable in the passphrase. When combining the password and shared ingress, configure both Funnel listeners with `--proxy-protocol=1` so the Lounge receives the client address.
