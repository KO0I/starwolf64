# Opening cards

The shared startup sequence runs after the original boot logo/save check and
before the normal title intro. It runs once per boot, including a soft reset.
Returning to the title from a game does not replay it.

The disclaimer reads:

> THE FOLLOWING IS A NON-PROFIT, FAN-BASED PARODY, AND IS IN NO WAY AFFILIATED WITH NINTENDO CO.

The dedication follows on a silent card.

> In memory of<br>
> Jock Blaney<br>
> 1949 - 2026<br>
> Voice of Wolf and Bill

On a 30 Hz timeline (hardware Count timing during the cartridge boot scene):

| Frames | Display |
| --- | --- |
| 0–179 | Disclaimer (six seconds) |
| 180–329 | Dedication (five seconds) |
| 330–359 | ROMhack provided by: |
| 360–366 | Heading and CHIP with the start of the spoken cue |
| 367–419 | Heading, CHIP and CHIRP with continuous audio |
| 420 | Continue into the existing title intro |

Native and WASM compile `src/engine/intro_cards.inc` into the shared game loop.
The cartridge uses the same textures/drawing code in a startup-only payload
loaded with `ast_logo`. The original logo bytes, save handling, title scenes,
and gameplay remain in place. Textures are drawn in 2 KiB strips for N64 TMEM.

`tools/build_intro_cards.py` uses Sand Regular from
`~/.local/share/fonts/Sand30ppm-Regular.otf` for the dedication and Noto Sans
for the disclaimer and credit. It emits preview PNGs and IA8 C arrays.
Regenerate the artwork and startup payload with these commands.

```sh
python3 -B tools/build_intro_cards.py
python3 -B tools/intro_cards_rom.py --compile
```

Compilation uses the existing `/opt/libdragon/bin` toolchain. Normal ROM builds
use the checked-in payload and validate its source and binary hashes; they do
not need this toolchain just to add the cards. Final Wolfen, standard/6DOF,
Bolse, and reverse-story builders install the payload. `--no-intro-cards` on
the Wolfen builder is for intermediate ROMs consumed by audited gameplay builds.
Those final builders add the cards after their own patches and reserve the full
injected module images, including zero-filled data.

`tools/sync_intro_cards.py --all-worktrees` preflights propagation; `--apply`
updates only the intro additions and saves backups under `build/intro-cards`.
It does not rebuild, publish, or commit those versions.

Validation tools in the integration worktree:

```sh
python3 -B tools/check_intro_cards_native.py
node tools/check_intro_cards_rom.mjs --rom build/intro-cards/preview.z64 --output build/intro-cards/rom-check
node tools/wasm/check-webgl.mjs --game --preloaded --output build/intro-cards/wasm-check
```

Native and cartridge checks capture all five display stages and require the
normal title scene afterward. Cartridge screenshots are emulator evidence;
physical N64 testing has not been performed.

## CHIP CHIRP audio

The user's complete 1.067375-second clip plays once from frame 360. Its original
word spacing and ending are retained; revealing CHIRP does not restart the audio.
The CHIRP label follows seven frames later, near the original 0.230-second split
point, while the recording itself remains continuous.
`tools/intro_audio.py` uses the existing `voice_blips_codec` N64 ADPCM encoder:
32 kHz mono, 16 samples per 9-byte block, with its zero predictor book. The
runtime stores compressed samples (19,215 bytes rather than 68,312 PCM bytes).
`cue.wav` is the decoded preview; `source-audio.wav` preserves the supplied cue.
The credit remains on screen until frame 420, after the complete clip has ended.

Run `python3 -B tools/intro_audio.py` before recompiling the ROM payload when
changing the audio. `python3 -B tools/check_intro_audio.py` verifies every source
sample through the real mixer across visual transitions and repeat boots.
Native/WASM mix the complete cue once into the normal output buffer.
The cartridge temporarily hooks the verified US 1.1 audio submission call while
the logo scene is resident, restores it before leaving, and retains normal save
and gameplay audio handling. Instruction/data caches are maintained for hardware.
