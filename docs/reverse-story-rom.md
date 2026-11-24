# Reverse-story ROM worktree

Use `/home/amber/proj/Starship-rom-reverse` on `rom/reverse-story` for reverse-story cartridge development.

Campaign source connections follow vanilla in reverse, including both Venom exits, every branch, and both warps. The default blue route is Venom → Bolse → Titania → Sector X → Fortuna → Meteo → Corneria. Other missions retain their existing behavior until their reverse-story versions are added.

## Build the ROM foundation

```sh
make rom-reverse
```

The output is `build/rom/starwolf64-reverse.z64`. 6DOF starts enabled, and the cartridge requires 8 MiB Expansion Pak RAM. Bolse requires this flight mode, so this command has no standard-flight variant. A JSON report beside the cartridge records its input hash, enabled flight mode, merged route graph, and pending N64 integrations.

This is the imported Bolse ROM foundation. It starts at Bolse and continues to vanilla Venom 1. The reversed campaign map and the custom Venom and Titania missions are merged source; they are not yet linked into this cartridge. Full campaign progression needs their N64 adapters and cartridge map hooks.

The local worktree contains a private copy of Bolse's existing audited 6DOF input at `build/rom/6dof/starwolf64-flight.z64`, SHA-256 `023a3a5487f1631f905aec9b98233d447699f2219766a98fa750425432502db9`. To use that audited input from another location:

```sh
make rom-reverse BOLSE_INPUT=/absolute/path/to/audited-6dof.z64
```

Set `ROM_OUT` to choose an output directory and `N64_TOOLCHAIN` to choose a toolchain. The private inputs described in [the cartridge guide](ed64plus.md) are linked into this worktree: the US 1.1 base ROM, `sf64.o2r`, and `audio_data/`. Generated ROMs and private inputs remain ignored by Git.

If the cached input is absent, Make attempts the inherited ROM foundation build. The fresh asset/audio rebuild currently produces SHA-256 `dd6af...420a66`; the inherited Multilock builder rejects it with `Unrecognized 6DOF loader instructions`. Keep the audited-input checks intact and use the known Bolse input until the regenerated baseline is audited. The `make rom` and `make rom-6dof` builders are retained for that work.

## Imported map work

| Map | Source | Current target |
| --- | --- | --- |
| Venom | `starwolf/venom-start` at `cc0d8b4b`, including its cloud opening, Star Fox battle, escape, reversed campaign map, arena boundaries, and rival lock-on | Native campaign source |
| Bolse | Venom's integrated station, plus the working ROM port from `Starship-rom-bolse` on `rom/bolse-experimental` at `3e0c45cf` | Native source and experimental 8 MiB N64 cartridge |
| Titania | Working changes in `Starship-reverse-titania` on `starwolf/reverse-titania` at `15e68d6e`, including vehicle selection, the Goras escort, reunion, and Great Fox outcome | Native campaign source |

The ROM foundation is `wolf_rom` at `63d9ad68`, with the existing cartridge builders and Multilock sources. The initial integration copied the mission sources without changing their source worktrees. The Titania branch at `15e68d6e` is now also merged into this branch; the combined Venom/Bolse preview builder and campaign flight-mode behavior are retained. `build/reverse-story/imports.json` records hashes of imported working files and the cached audited input.

The November 23 integration adds the remaining Venom commit and the checks from
`d3af6136`, preserving Venom's enemy portrait and radio-color overrides. It also
records the pending Titania speaker colors, cartridge radio patch helper, and
lower attitude-indicator placement. No LAN multiplayer branches or networking
changes are included. Bolse's cartridge sources already match the experimental
worktree, apart from the reverse builder's additional validation and metadata.

This source integration does not port the reversed map, Venom, or Titania to
N64. The audited cached ROM input also predates the cartridge radio-color fix;
adding that fix to the base-ROM builder does not update the cached input used
by `make rom-reverse`. The recorded static-Wolf radio-color failure remains a
separate cartridge issue. Native radio verification and Bolse gameplay proof
do not establish that the cartridge radio colors are correct.

## Verify routes and missions

`make check-reverse-routes` compares every connection, path color, and warp length with the vanilla checkpoint, checks all complete paths, and writes `build/reverse-story/routes.json`. The ROM build runs this comparison before compiling.

Check or play the generated ROM with the imported Bolse tools:

```sh
node tools/check_bolse_rom.mjs --rom build/rom/starwolf64-reverse.z64
node tools/serve_bolse_rom.mjs --rom build/rom/starwolf64-reverse.z64
```

The mission and emulator checks are described in [the Bolse guide](../tools/n64/bolse/README.md). `make rom-bolse` also remains available under its original artifact name.

The merged native missions can be built together against existing dependencies:

```sh
python3 -B tools/preview_reverse_titania.py --native-build /home/amber/proj/Starship/build-cmake
python3 -B tools/check_reverse_titania.py --native-build /home/amber/proj/Starship/build-cmake --vehicle wolfen
python3 -B tools/check_reverse_titania.py --native-build /home/amber/proj/Starship/build-cmake --vehicle landmaster
```

This prepares a separate executable and runtime in `build/reverse-titania` with the Venom and Titania portrait archives.

## Verified integration

The merged native executable compiled and linked. The Venom campaign check passed all 24 reversed connections and 25 complete seven-mission routes, including retry/selection behavior, Venom's battle and escape, and the Corneria ending. Titania passed its escort, reunion, Great Fox outcome, and checkpoint checks with both vehicles.

`make rom-reverse` produced the 32 MiB cartridge. Its compiled flight-state initializer is `6DOF, 1, 0, 0`, so 6DOF starts enabled. The Bolse emulator check passed natural flight, roll, firing, brake/boost, real laser damage, docking, lift descent, and continuation to vanilla Venom 1. Hardware testing remains pending. Evidence is under `build/reverse-story/validation.json` and `build/rom/reverse/proof/`.
