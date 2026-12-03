Starwolf campaign player

Select a Star Fox 64 US v1.1 ROM in the browser builder, then choose a campaign and pilots.
Preparation happens on your device; the ROM is never uploaded.

Original restores the original missions and route order with the custom visual assets.
Custom forward uses the Bolse station and Pigma finale. Both use the included native browser engine.
Reverse uses the N64 cartridge build and loads EmulatorJS 4.2.3 from its CDN, so browser play requires an internet connection. Its downloaded .z64 also runs in a compatible N64 emulator with 8 MiB RAM.

Choose ROM (.z64), the default download, to save a cartridge image for your emulator.
Choose Browser Edition Download (.zip) for the local browser player and Python launcher.

For a downloaded Browser Edition ZIP, unpack it and run: python3 start.py
This uses only Python 3 and opens the game on localhost.
You can choose a different port with: python3 start.py --port 8666
The player needs HTTP hosting; opening index.html as a file will not run it.
Your campaign and pilot choices are saved in this copy. Original and Custom keep separate browser save data.

A prepared download contains assets extracted from your ROM. Keep it for your own use.
Source: https://github.com/KO0I/starwolf64/tree/starwolf/dev
