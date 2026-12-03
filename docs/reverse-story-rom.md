# Reverse-story ROM worktree

Use `/home/amber/proj/Starship-rom-reverse` on `rom/reverse-story` for reverse-story cartridge development.

Campaign source connections follow vanilla in reverse, including both Venom exits, every branch, and both warps. Venom defaults to Bolse for every mission result; Area 6 remains selectable through Change Course. The default blue route is Venom → Bolse → Titania → Sector X → Fortuna → Meteo → Corneria. Other missions retain their existing behavior until their reverse-story versions are added.

## Build the N64 campaign

```sh
make rom-reverse
```

The output is `build/rom/starwolf64-reverse.z64`. 6DOF starts enabled, and the cartridge requires 8 MiB Expansion Pak RAM. Bolse requires this flight mode, so this command has no standard-flight variant. A JSON report beside the cartridge records its input hash, enabled flight mode, route graph, resident module symbols, and verification status.

The cartridge boots through the normal title and campaign menus into Venom. It links the native reverse map, Venom cloud opening and rival battle, the original Venom 1 course in reverse, Bolse habitat and docking, and Titania vehicle selection and mission branches. Bolse and Area 6 return to the reversed map; Corneria leads to the ending. There are no LAN multiplayer changes.

The blue **M** power-up adds one charge-shot lock, up to three targets. Defeated Bolse station defenders can drop one. While below the cap, 20% of enemy silver-ring drops and every enemy laser upgrade dropped at hyper lasers become M pickups. The final available lock number is yellow. Death or a new campaign restores one lock. See [Multilock controls](n64-multilock.md).

The adapters compile mission functions from the native sources against the original cartridge's structures. Original assets and the authored Titania portraits reside in Expansion Pak memory. The build checks every patched instruction, keeps the Bolse and campaign memory regions separate, and rejects an image that exceeds 8 MiB.

The local worktree contains a private copy of Bolse's existing audited 6DOF input at `build/rom/6dof/starwolf64-flight.z64`, SHA-256 `023a3a5487f1631f905aec9b98233d447699f2219766a98fa750425432502db9`. To use that audited input from another location:

```sh
make rom-reverse BOLSE_INPUT=/absolute/path/to/audited-6dof.z64
```

Set `ROM_OUT` to choose an output directory and `N64_TOOLCHAIN` to choose a toolchain. The private inputs described in [the cartridge guide](ed64plus.md) are linked into this worktree: the US 1.1 base ROM, `sf64.o2r`, and `audio_data/`. Generated ROMs and private inputs remain ignored by Git.

If the cached input is absent, Make attempts the inherited ROM foundation build. The fresh asset/audio rebuild currently produces SHA-256 `dd6af...420a66`; the inherited Multilock builder rejects it with `Unrecognized 6DOF loader instructions`. Keep the audited-input checks intact and use the known Bolse input until the regenerated baseline is audited. The `make rom` and `make rom-6dof` builders are retained for that work.

## Imported map work

| Map | Source | Current target |
| --- | --- | --- |
| Venom | `starwolf/venom-start` at `cc0d8b4b`, including its cloud opening, Star Fox battle, escape, reversed campaign map, arena boundaries, and rival lock-on | Native source and N64 cartridge |
| Bolse | Venom's integrated station, plus the working ROM port from `Starship-rom-bolse` on `rom/bolse-experimental` at `3e0c45cf` | Native source and N64 cartridge |
| Titania | Working changes in `Starship-reverse-titania` on `starwolf/reverse-titania` at `15e68d6e`, including vehicle selection, the Goras escort, reunion, and Great Fox outcome | Native source and N64 cartridge |

The ROM foundation is `wolf_rom` at `63d9ad68`, with the existing cartridge builders and Multilock sources. The initial integration copied the mission sources without changing their source worktrees. The Titania branch at `15e68d6e` is now also merged into this branch; the combined Venom/Bolse preview builder and campaign flight-mode behavior are retained. `build/reverse-story/imports.json` records hashes of imported working files and the cached audited input.

The November 23 integration adds the remaining Venom commit and the checks from
`d3af6136`, preserving Venom's enemy portrait and radio-color overrides. It also
records the Titania speaker colors, cartridge radio patch helper, and
lower attitude-indicator placement. No LAN multiplayer branches or networking
changes are included. Bolse's cartridge source remains shared with the standalone experiment; reverse
campaign builds change docking completion to return to the reversed map.

The cartridge now uses the native radio portrait and allegiance logic, including Venom's Star Fox rivals, and restores the original text-color instruction block so that this logic controls the shared color flag. Titania retains its custom native dialogue rendering.

## Record automated playthroughs

Use `make record-rom-reverse` to record the title/map, full Venom intro, and a
short controller sequence. It saves screenshots, MP4, GIF, and an HTML playback
page in `build/recordings/`. See [the recording guide](record-reverse-rom.md)
for custom input scripts, timing, and limitations.

## Verify routes and missions

`make check-reverse-routes` compares every connection, path color, and warp length with the vanilla checkpoint, checks all complete paths, and writes `build/reverse-story/routes.json`. The ROM build runs this comparison before compiling.

Build, verify, or play the campaign:

```sh
make test-rom-reverse
make play-rom-reverse
```

The seven emulator checks can also run independently:

```sh
node tools/check_reverse_radio_rom.mjs --rom build/rom/starwolf64-reverse.z64
node tools/check_reverse_visuals_rom.mjs --rom build/rom/starwolf64-reverse.z64 --expect-cloud-canopy
node tools/check_reverse_controls_rom.mjs --rom build/rom/starwolf64-reverse.z64 --skip-intro --hold-entry
node tools/check_reverse_rom.mjs --rom build/rom/starwolf64-reverse.z64
node tools/check_reverse_venom_rom.mjs --rom build/rom/starwolf64-reverse.z64
node tools/check_reverse_titania_rom.mjs --rom build/rom/starwolf64-reverse.z64
node tools/check_reverse_endings_rom.mjs --rom build/rom/starwolf64-reverse.z64
```

The route check starts with controller-only boot and Venom launch, then uses disclosed completion fixtures for route coverage. Mission checks record any timer, damage, or mission-entry fixtures separately from ordinary controller actions. Reports include the ROM hash and screenshots under `build/rom/reverse-campaign/`. These are emulator checks; physical hardware remains untested.

`make rom-bolse` and the standalone [Bolse checks](../tools/n64/bolse/README.md) remain available for the original Bolse experiment.

The merged native missions can be built together against existing dependencies:

```sh
python3 -B tools/preview_reverse_titania.py --native-build /home/amber/proj/Starship/build-cmake
python3 -B tools/check_reverse_titania.py --native-build /home/amber/proj/Starship/build-cmake --vehicle wolfen
python3 -B tools/check_reverse_titania.py --native-build /home/amber/proj/Starship/build-cmake --vehicle landmaster
```

This prepares a separate executable and runtime in `build/reverse-titania` with the Venom and Titania portrait archives.

## Verified integration

The merged native executable compiled and linked. The Venom campaign check passed all 24 reversed connections and 25 complete seven-mission routes, including retry/selection behavior, Venom's battle and escape, and the Corneria ending. Titania passed its escort, reunion, Great Fox outcome, and checkpoint checks with both vehicles.

The integrated N64 build produces a 32 MiB cartridge with 6DOF enabled. Emulator verification covers normal title/menu/map startup, 24 route records, 42 staged mission outcomes, and three-way branch selection and retry. Venom checks cover the cloud opening, rival damage and defeat, equipment carryover, 347 reversed escape objects, wingman followers, and return to Bolse. Titania checks cover both vehicles, Goras escort and reunion, Slippy's release, and all four Great Fox damage nodes. Completion fixtures exercise the actual Area 6 and Bolse routines and Corneria's transition to animated ending credits.

Damage, timer acceleration, mission entry, and boss-stage setup fixtures are disclosed in each report; these checks are not unaided playthroughs. The Titania fixture advances the object stream to its end before the boss asset swap, matching a normal arrival at Goras. Screenshots were reviewed in addition to state checks. Physical hardware remains untested. The selected reports and their common ROM hash are recorded in `build/rom/reverse-campaign/verification.json`.

## Cartridge controller regression (November 25)

Hardware testing reported an immediate C-down crash and occasional failure when
entering the first mission. The shipped ROM also crashes in the emulator when
C-down is pressed in 6DOF flight, or held through first-mission entry. The fault
is at `0x800b2d78`: the 6DOF brake shortcut skipped the stock `t2 = 0x80170000`
setup before the brake tail used it to read `gBoostButton`. The shortcut now
preserves that register contract.

The controller check uses ordinary button input, including START to skip the
intro when requested; it does not write RAM. It checks mission entry with C-down
held, braking in both flight modes, C-right toggling, and C-left acceleration.
It waits for the actual boost/brake cooldown before asserting speed changes.

C-right is shared with radio controls. As in the native build, flight mode only
toggles while the player is active and radio, calls, and voice playback are idle.
The original ROM passed that toggle check; the gating behavior is unchanged.
The held-C-down entry failure is reproducible, but this does not establish that
every intermittent hardware loading failure has the same cause. The corrected
cartridge still needs a physical-console retest.

## Cartridge ship rendering (November 26)

The map/menu Wolfen now uses the existing articulated ship's hull textures and
all 103 hull triangles. Its previous static fallback used vertex colors without
textures. The builder bakes the skeleton transforms, preserves shared wing-root
vertices, and relocates the textures into the map asset. This adds 22,800 bytes;
the build checks all 44 scene layouts against available memory.

Wingmen retain detailed rendering beyond the original distance cutoff, matching
the native renderer. Existing boss and unsupported-level fallbacks remain.
Venom already selected the detailed model regardless of distance, so this change
does not improve every friendly Wolfen appearance.

The reused cloud opening now selects the original cloud canopy rendering pass
on Venom, including its animated reflection texture. The cartridge previously
selected this pass only on Corneria. The hook preserves Corneria and restricts
the Venom addition to the cloud phase, after the original game/intro checks.
It stops applying before arrival and battle.

The visual check boots through controller input, captures the map and complete
intro, and observes emitted display lists without changing RAM. It verifies
that the reflection pass appears in the close-up and ends by battle. Screenshots
confirm the textured map ship. The combined ROM also passes held-C-down mission
entry, braking, flight-mode toggles, and boost checks. These checks establish the
rendering change, not a physical-hardware flicker fix: the reported intro canopy
flickering still needs a console retest.

## Cartridge dialogue placement (November 26)

The cartridge adapter now initializes dialogue positions when an accepted radio
message starts. The original US 1.1 message function performed this setup; the
native source moved it to `Radio_CalculatePositions` in its drawing path. Importing
the native message function while keeping the cartridge text renderer omitted
that setup, leaving the portrait, text origin, and box width at zero. Speaker
names still drew at their normal location, detached from the rest of the dialogue.

The adapter compiles the native position helper for the cartridge's fixed 4:3
viewport and calls it before starting the message state machine. It preserves
the native gameplay, title, and ending layouts. The regression check observes
the first naturally triggered intro message without writing RAM. The previous
ROM fails with all layout values zero; the corrected ROM uses portrait (26,178),
box (74,178), text (79,180), and horizontal box scale 4.53. The speaker name stays
at (73,173), above the text box. Before/after screenshots accompany the check.

## Local Versus colors

Versus uses the single-player crew palette in player order: Wolf red, Krystal
blue, Kami teal-green, and Panther yellow. Lasers, charge glows, player names,
player numbers, lock alerts, and kill markers use those colors. Radar keeps the
shared crew palette, its multiplayer slot mapping, and its normal blinking.

`make rom-reverse` includes this palette. To update an existing reverse ROM
without rebuilding its campaign modules, retain its matching JSON metadata and
run `python3 -B tools/versus_colors_rom.py --input-rom input.z64 --output updated.z64`. The tool validates the inherited
color instructions and tables, preserves all other bytes except the cartridge
CRC, and writes updated build metadata beside the output.


## Local co-op campaign

Choose **Versus → Co-op Campaign**, select two, three, or four players, and connect
controllers to ports 1 through that number. The pilots are Wolf, Krystal, Kami,
and Panther. Each has a separate camera, controls, shields, bomb supply, and
character-colored name, laser, charge glow, and targeting HUD. Health bars use
the original Versus rainbow gradient. Friendly all-range badges identify the
other pilots in each camera.
Bomb icons show the remaining supply. Unused quadrants show the co-op label
in two- and three-player games.

Player 1 leads mission progression, route choices, cutscenes, and retries. The
team shares the campaign score and lives. Teammates automatically rejoin after
a knockout, and human shots do not damage other pilots. On rails, the team
shares the scrolling route; in all-range stages each pilot flies independently.
Player 1's C-right flight-mode toggle applies to the team. Titania uses the
vehicle selected for the mission. Wolf starts in front, followed by Krystal,
Kami, and Panther at 400-unit depth intervals when spawning or rejoining.
After joining, each pilot can boost or brake into another depth layer. Their
speeds and gaps are independent; the formation does not pull players together. Player 1 controls
the shared pause menu. Disconnected teammates leave and rejoin on reconnect.

The opening remains the Star Fox battle. It then enters the original Venom 1
course backward, starting with Golemech inside the temple. Defeating Golemech
continues the course through the temple exit and outdoor encounters, ending at
the original starting point before returning to the reversed campaign map.
The cartridge preserves 823 original event-script records and all 17 branch
routes. Its seven reversed junctions use Player 1's left, center, or right
position to choose the next lane. The 19 terminal wall caps are removed to open
the reverse entrance. This replaces the earlier scenery-only escape.

Run the artifact and emulator checks after building:

```sh
python3 -B tools/check_reverse_course.py --rom build/rom/starwolf64-reverse.z64
node tools/check_reverse_coop_rom.mjs --rom build/rom/starwolf64-reverse.z64 --players 4 --deep --course
node tools/check_reverse_coop_rom.mjs --rom build/rom/starwolf64-reverse.z64 --players 2
```

The emulator check uses controller input for launch, independent movement,
firing, bomb consumption, and pause/resume. Its deep mode checks independent
boost/brake depth and discloses damage, controller-connection, course-position,
and mission-completion fixtures in the report; it is not an unaided campaign
playthrough. Physical-console performance and compatibility require hardware
testing.

The four-player emulator check passed the battle, reversed Venom 1, a reversed
fork, and the default campaign through Corneria's ending. It also checked
teammate knockout/rejoin, controller reconnect, pause/resume, bomb ownership,
and boost/brake changes in relative depth without restoring the formation.
Two- and three-player launch/input checks and ordinary Versus passed. The
course verifier checks all 1,628 retained objects and the 17 branch paths.
The build reserves larger graphics buffers for campaign split-screen scenes
and fixes the retail water-reflection loop's extra matrix pops for multiple
players. Physical hardware has not been tested.
