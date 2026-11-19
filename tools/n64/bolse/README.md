# Build and play the Bolse N64 experiment

Run these commands from the `Starship-rom-reverse` worktree on `rom/reverse-story`.
Use the local ROM, extracted audio, and `sf64.o2r` inputs described in
[the cartridge build guide](../../../docs/ed64plus.md).

```sh
make rom-bolse
node tools/serve_bolse_rom.mjs
```

Open `http://127.0.0.1:8668`. The launcher enables 8 MiB Expansion Pak RAM
and starts Bolse automatically. The first load builds the station mesh before flight starts.

The cartridge is `build/bolse/starwolf64-bolse-experimental.z64`.
For another N64 emulator, enable its Expansion Pak and load that file.

Use WASD or the arrow keys to steer, X to fire, C for bombs, Shift to boost,
Ctrl to brake, Q and E to bank, and F to toggle 6DOF. Flight starts with 6DOF enabled.
Enter the habitat, defeat both robots, and hold brake above your assigned docking port.

To check an existing build, run:

```sh
node tools/check_bolse_rom.mjs
```

The check records controller flight, rendering counters, firing, and ground ally movement.
It arranges a target to check laser damage, then sets both robots' backpack HP to zero
to check docking, the descending lift, and continuation to Venom 1.
These scenario setup writes are listed separately in `build/bolse/proof/proof.json`.
Use `--smoke-only` for the check that writes no emulated RAM.

For an incremental cartridge rebuild after changing the mission, run:

```sh
python3 -B tools/build_bolse_rom.py
```

Keep hardware and save-persistence testing separate from emulator results.
