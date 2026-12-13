# Play N64 effects from MIDI

Plug the player's controller into the N64. Connect your MIDI controller to the ThinkPad. The mapper receives notes and control changes through ALSA and sends effect data over the GameShark Pro's parallel port. A sequencer on the laptop can play the same bindings.

## Try a set

Open a terminal in this directory. The mapper targets Python 3.4 or later and uses the standard library. These commands work offline without ALSA or a console.

```sh
python3 mapper.py list
python3 mapper.py demo
python3 mapper.py demo --game dk64-us
```

The demo prints the effect name, MIDI value, N64 address and bytes for each change. `Restore` shows the original bytes going back. The demo uses sample memory.

| Game and effect | Default control on channel 1 | What to play |
| --- | --- | --- |
| Mario 64, field-of-view kick | Note 36 | Strike a pad. Velocity sets the strength of a short, decaying lens pulse. |
| Mario 64, cap stripe | Note 38 | Hold a pad to scramble one row of pixels in the cap emblem. Release to restore it. Get the camera close enough to see the emblem. |
| Mario 64, cap and shirt color | CC 1 | Sweep a knob to change the lighting color of the cap, arms and shirt. |
| Mario 64, overalls color | CC 2 | Sweep a second knob to color the overalls independently. |
| Mario 64, music tempo | CC 3 | Turn from half speed at 1 through the original tempo at 64 to double speed at 127, up to the game's tempo limit. The song can set a new tempo during play. |
| DK64, top and bottom shutters | Notes 36 and 38 | Strike either pad to draw a black bar for one frame on player one's viewport. Velocity sets the inset from 1 to 32 pixels. Sequence repeated hits for a rhythmic shutter. |
| Star Fox 64 US v1.1, camera shake | Note 36 | Strike the pad during flight. The game counts down the shake as the player steers. |
| Star Fox 64 US v1.1, screen shade | CC 1 | Accent the picture using its current fade color. The mapper skips an existing fade, and the game can fade the shade away. |
| All games, release effects | Note 48 | Restore held effects and discard pending knob changes. The game handles the one-shot effects. |

## Learn your controller

Install the `alsa-utils` package from your Arch installation's package source. List its MIDI sources and use your controller's client and port in place of `24:0`.

```sh
python3 mapper.py ports
python3 mapper.py learn cap-stripe --input 24:0 --map my-set.json
python3 mapper.py learn music-tempo --input 24:0 --map my-set.json
python3 mapper.py list --map my-set.json
python3 mapper.py run --input 24:0 --map my-set.json
```

Press the pad or move the knob when prompted. Learning creates a JSON file with the game's default bindings and your changes. Subsequent commands update that set. If the chosen control already drives another effect, the mapper swaps the assignments when both effects accept the change. To start a DK64 set, use `learn shutter-top --game dk64-us --input 24:0 --map dk-set.json`.

The default output is a preview. Turn a knob or play a note to see the bytes it would send. Channel numbers in your map are **1 through 16**. A held effect accepts notes or knobs. Note velocity sets the amount, note-off releases it, and CC value zero restores the captured value. For reset or single hits, you can also learn a CC footswitch. A value of 64 or higher fires it once. Dropping below 64 arms the next hit.

To play the included two-bar clip from the ThinkPad, run `python3 mapper.py run` with the default bindings. ALSA creates a destination named `aseqdump`. In another terminal, play the clip. It alternates pad hits, moves the knobs, and ends on the reset pad. You can use the same command with your own MIDI file.

```sh
aplaymidi -p 'aseqdump:0' performance.mid
```

## Play on an emulator

On a computer that runs the N64 core in **ares**, enable **Settings > Debug > GDB Server**. Leave **Use IPv4** unchecked for a loopback connection. Load your game and let it run. Start the mapper on the same computer with the matching profile. These commands use the default ares port, 9123.

```sh
python3 mapper.py run --output ares --game starfox64-us-rev1 --input 24:0
python3 mapper.py run --output ares --game dk64-us --input 24:0
```

Run one mapper at a time. For Mario, use `sm64-us` and enter a level first. If you changed the server port, pass `--ares-port NUMBER`. The player keeps the ordinary emulator controller. The mapper uses ares's live memory API while the game runs. The emulator backend here is specific to ares. The T43 can handle MIDI and the parallel link while the N64 renders the game. [ares live API](https://github.com/ares-emulator/ares/blob/master/nall/nall/gdb/Readme.md#api-usage) · [ares N64 implementation](https://github.com/ares-emulator/ares/blob/master/ares/n64/system/system.cpp)

## Connect the GameShark on the T43

1. Use the T43's parallel port and a GameShark-compatible link cable. With the console off, fit the Expansion Pak, GameShark Pro 3.3, and an original US game. On Linux, check for `/dev/parport0`. If the device is missing, load `parport_pc` and `ppdev`. Your login needs read and write access to the device.
2. Build the small Linux client in this directory using Git, a C compiler, Linux ppdev headers, and GNU patch. You can copy the source checkout to an offline T43 before compiling. This command builds in a temporary directory and leaves the upstream source intact.

   ```sh
   git clone https://github.com/parasyte/n64rd.git /tmp/n64rd-source
   git -C /tmp/n64rd-source checkout --detach b7541d6708c17fdf82031a36cf6c455dc0ab0d6e
   sh compile-n64rd /tmp/n64rd-source
   ```

3. Power on the console. While the **GameShark main menu** is on screen, check that the cartridge answers.

   ```sh
   python3 mapper.py probe
   ```

4. For the first hardware test, select **Super Mario 64**, enable **Code Generator**, and start the game without codes. Enter the castle grounds. Leave the game on screen and start the mapper.

   ```sh
   python3 mapper.py run --input 24:0 --map my-set.json --output gameshark
   ```

   Strike the lens pad while the player runs. For DK64, use the US cartridge's working boot setup and select `--game dk64-us` or its saved map. DK64 also uses the Expansion Pak. A setup that boots DK64 only with Code Generator off cannot receive this in-game link. Hardware compatibility for DK64 is unconfirmed. [GameShark 3.3 manual](https://static.wikia.nocookie.net/gameshark/images/7/77/N64_GameShark_Pro_v3.3_manual.pdf/revision/latest?cb=20210921064424) · [N64 GameShark compatibility notes](https://gamehacking.org/faqs/hackv500c.html)

The mapper checks the stored cartridge CRC, region, and revision before writing. Mods can retain their original header. Use a stock profile on a mod only if its effect data is still at the listed addresses. Mario's profile also checks that his model is loaded. Each parallel-port transfer briefly interrupts the console. The mapper keeps the newest pending value per knob and sends up to eight knob updates per second across the set. Use `--cc-hz 3` if turns cause audible or visible hitches. Note hits and releases bypass the knob queue.

Press the reset pad or Ctrl+C before changing games. The mapper also releases held effects when it receives MIDI Stop, All Sound Off or All Notes Off on a mapped channel, an ALSA unsubscribe, or end of input. It checks the current data before restoring it so a song or scene can replace an effect. If the cable disconnects during a write, the console may stay paused and restoration may be incomplete. Power-cycle the console before starting another set.

The bundled patch fixes a missing write destination in the original `n64rd` CLI and returns device failures to the mapper. Stock v0.2 can exit successfully after transferring zero bytes. The mapper checks for the corrected client. Use `--n64rd /path/to/n64rd-midi` for a separate build or `--port /dev/parport1` for another parallel port. [Upstream write implementation](https://github.com/parasyte/n64rd/blob/b7541d6708c17fdf82031a36cf6c455dc0ab0d6e/n64rd.c#L386)

## Check a change

```sh
python3 -B -m unittest discover -s .
```

The integration tests send recorded ALSA events to the CLI and inspect the commands and bytes at the hardware client boundary. The suite passed on Python 3.4.10. In a separate test, ares ran the stock US v1.1 Star Fox ROM while the mapper applied and released the screen shade. The picture darkened and returned to its prior brightness. Physical GameShark timing and Mario and DK64 playback still need testing.

The Mario effects follow its model lights, cap texture layout, camera shake, and level music sequencer. The DK64 shutters use the renderer's own inset bytes. [Mario model](https://github.com/n64decomp/sm64/blob/master/actors/mario/model.inc.c) · [US camera addresses](https://github.com/SM64-TAS-ABC/STROOP/blob/dev/STROOP/Config/CameraData.xml) · [Mario sequence player](https://github.com/n64decomp/sm64/blob/master/src/audio/seqplayer.c) · [DK64 renderer](https://github.com/Unstripped/decomp_dk64/blob/e4e5d28ee4bc35e151a9dff85b943915ab148146/src/global/450_main_loop.c) · [Star Fox USA v1.1 symbols](https://github.com/sonicdcer/sf64/blob/main/linker_scripts/us/rev1/symbol_addrs_engine.txt)
