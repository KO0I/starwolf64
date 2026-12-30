# Reverse campaign on N64

The selectable native and WebAssembly builds and the N64 cartridge share the reverse campaign source. Build the cartridge directly from this checkout. Both `make rom-reverse` and `make rom-kropotkin` use the local sources.

## Missions and routes

The first mission starts above Venom with the Star Fox battle. The team then enters Venom City at the city frontage, using the Corneria course in a separate mission phase. The load preserves equipment, teammates, and score. Clearing the city counts as one Venom mission.

| Venom City outcome | Next mission |
| --- | --- |
| Standard exit | Area 6 |
| Rescue the wingman, pass all seven arches, then take the waterfall route and defeat the carrier | Bolse |

The map honors the exit earned in the city. Later forks keep Change Course. The default run with standard outcomes goes from Venom through Area 6, Sector Z, Zoness, Aquas, and Sector Y to Corneria. The Bolse branch can reach Titania, Sector X, Fortuna, and Meteo. Clearing the final Corneria enters the ending.

The cartridge builds the reversed connections from the same 24 map records as the selectable campaigns. It includes Bolse docking, Titania vehicle selection and escort outcomes, and Andrew's Crusher fight in Meteo. Both builds use `include/reverse_crusher.h` for armor, the health bar, and six turrets that fire after the flip. The N64 adapters in `tools/n64/reverse/` handle the original engine's memory layout and asset addresses. The Aquas photography survey and the full fleet rendering changes currently run in the native and WebAssembly builds.

### Alternate temple course

To play the earlier reversed Venom 1 escape after the Star Fox battle, build the cartridge with `REVERSE_ESCAPE=temple`. That course starts at Golemech, defaults to Bolse, and permits Change Course to Area 6. The build records the selected escape in `venom_escape` in the JSON report. Use the same option when invoking a test or play target that rebuilds the cartridge.

## Build the N64 campaign

Use a full Git checkout, the N64 toolchain, and the private inputs described in [the cartridge guide](ed64plus.md). The reverse build requires the audited pre-Multilock 6DOF image at `build/rom/6dof/starwolf64-flight.z64` or an explicit `BOLSE_INPUT`. Its SHA-256 is `023a3a5487f1631f905aec9b98233d447699f2219766a98fa750425432502db9`. The standard 6DOF target includes its own weapons module and produces a different image.

```sh
make rom-reverse
make rom-reverse REVERSE_ESCAPE=temple ROM_OUT=build/temple BOLSE_INPUT=build/rom/6dof/starwolf64-flight.z64
```

The default output is `build/rom/starwolf64-reverse.z64`. It requires an 8 MiB Expansion Pak and starts with 6DOF enabled. Set `ROM_OUT` to choose the output directory and `N64_TOOLCHAIN` to choose the toolchain. The builder validates patch sites and memory bounds. Keep private inputs and generated cartridges out of Git.

The blue **M** power-up adds one charge-shot lock, up to three targets. Defeated Bolse station defenders can drop one. While below the cap, 20% of enemy silver-ring drops and every enemy laser upgrade dropped at hyper lasers become M pickups. The final available lock number is yellow. Death or a new campaign restores one lock. See [Multilock controls](n64-multilock.md).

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

The emulator checks can also run independently. Use the waterfall fixture to test the alternate city result.

```sh
node tools/check_reverse_radio_rom.mjs --rom build/rom/starwolf64-reverse.z64
node tools/check_reverse_visuals_rom.mjs --rom build/rom/starwolf64-reverse.z64 --expect-cloud-canopy
node tools/check_reverse_controls_rom.mjs --rom build/rom/starwolf64-reverse.z64 --skip-intro --hold-entry
node tools/check_reverse_rom.mjs --rom build/rom/starwolf64-reverse.z64
node tools/check_reverse_venom_rom.mjs --rom build/rom/starwolf64-reverse.z64
node tools/check_reverse_venom_rom.mjs --waterfall --output build/rom/reverse-campaign/waterfall
node tools/check_reverse_titania_rom.mjs --rom build/rom/starwolf64-reverse.z64
node tools/check_reverse_endings_rom.mjs --rom build/rom/starwolf64-reverse.z64
```

The route check starts with controller-only boot and Venom launch, then uses disclosed completion fixtures for route coverage. Mission checks record any timer, damage, or mission-entry fixtures separately from ordinary controller actions. Reports include the ROM hash and screenshots under `build/rom/reverse-campaign/`. These are emulator checks; physical hardware remains untested.

`make rom-bolse` and the standalone [Bolse checks](../tools/n64/bolse/README.md) remain available for the original Bolse experiment.

With an existing native build at `build-cmake`, run the following checks from the repository root.

```sh
python3 -B tools/venom_preview.py --native-build build-cmake
python3 -B tools/check_venom_native.py --native-build build-cmake --skip-opening
python3 -B tools/preview_reverse_titania.py --native-build build-cmake
python3 -B tools/check_reverse_titania.py --native-build build-cmake --vehicle wolfen
python3 -B tools/check_reverse_titania.py --native-build build-cmake --vehicle landmaster
```

This prepares a separate executable and runtime in `build/reverse-titania` with the Venom and Titania portrait archives.

## Earlier cartridge verification

The following notes describe earlier builds. Re-run the checks above for the current sources.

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

With `REVERSE_ESCAPE=temple`, the opening battle leads into the original Venom 1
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

The earlier four-player temple build passed the battle, reversed Venom 1, a reversed
fork, and the default campaign through Corneria's ending. It also checked
teammate knockout/rejoin, controller reconnect, pause/resume, bomb ownership,
and boost/brake changes in relative depth without restoring the formation.
Two- and three-player launch/input checks and ordinary Versus passed. The
course verifier checks all 1,628 retained objects and the 17 branch paths.
The build reserves larger graphics buffers for campaign split-screen scenes
and fixes the retail water-reflection loop's extra matrix pops for multiple
players. Physical hardware has not been tested.
