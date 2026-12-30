# Run reverse Titania

In the reverse campaign, the team escorts Goras through Titania. At launch, choose a Wolfen flight or the original Landmaster approach.

From the repository root, build the preview using an existing native build in `build-cmake`.

```sh
python3 tools/preview_reverse_titania.py --native-build build-cmake
```

The helper reuses the existing native dependencies, compiles this worktree's changed sources, and creates a separate runtime directory. The runtime has its own save, configuration, and portrait archive.

Start the preview with its isolated runtime.

```sh
SHIP_HOME="$PWD/build/reverse-titania/runtime" ./build/reverse-titania/Starship
```

Choose Titania in the level selector. The original VS panel shows A for Wolfen and B for Landmaster. Press either button to choose and launch. Finish the approach, then destroy the Cornerian fighters before their lasers hit Goras. The escort takes 70 seconds. Player fire can also damage Goras.

If Goras survives, he releases Slippy and the full supplied dialogue plays before departure. If Goras dies, Slippy dies with him. The Great Fox attacks in six-second barrages, then exposes four systems for four seconds. Destroy all four systems to finish that route. ROB64 speaks for the Great Fox.

Run the native checks for both vehicles.

```sh
python3 tools/check_reverse_titania.py --native-build build-cmake --vehicle wolfen
python3 tools/check_reverse_titania.py --native-build build-cmake --vehicle landmaster
```

The checks use Xvfb and GDB to reach the encounter, exercise real laser collisions, and verify both outcomes. Screenshots and `verification-wolfen.json` and `verification-landmaster.json` are written to `build/reverse-titania`.

Dialogue uses subtitles and static portraits. Goras has no portrait, and the reunion uses existing ship models. For N64, follow the [reverse cartridge guide](reverse-story-rom.md) and run `node tools/check_reverse_titania_rom.mjs --rom build/rom/starwolf64-reverse.z64` to check both outcomes.
