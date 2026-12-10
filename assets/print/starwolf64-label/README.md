# Star Wolf 64 cartridge label

The latest revision is **starwolf64-posed-cover-v6.xcf**, with **starwolf64-posed-cover-v6.png** for preview and **starwolf64-posed-cover-v6-bleed.png** for printing. Its editable scene is **starwolf64-cover-scene-v6.blend**. Only the nearer Arwing fires: its twin lasers originate at the modeled gun tips and follow its local forward axis. The two editable beam objects are parented to that ship in Blender. The label uses the same beams projected through the scene camera on a separate layer; their coordinates are recorded in `laser-alignment-v6.json`.

The original explosion is lowered by 0.55 scene units (about 130 pixels). A second horizontally mirrored explosion, at 62% of the original size, sits on the right with its center another 0.65 units lower. Each explosion has a separate Blender object and separate fire and glow layers in the XCF. `battle-v6-verification.json` records the scene checks.

The original silver/red title-menu “64” replaces the plain text digits. It is decoded directly from the seven CI8 textures and RGBA16 palettes used by `ast_title/a64LogoDL`, assembled in their original quad positions. The extracted artwork and source record are `title-menu-64.png` and `title-menu-64-source.json`. The title sprite is packed on a separate unlit card in Blender.

The Wolfen and two pursuing Arwings face more toward the camera; the second Arwing is farther back and smaller. Wolf's head is seated inside the cockpit using the game's neutral pilot transform. The explosion and Nintendo 64 badge are retained. All Blender textures are packed. Previous versions remain available.

The cockpit head uses the production compiler's original-head fit and 15% seat drop from `tools/site_characters.py`, followed by the runtime `1 / 70.925` scale and cockpit translation from `src/engine/fox_display.c`. In Blender coordinates, the raw imported head receives uniform scale `5 / 70.925` and translation `(0, 16.5, 1.394686313612)` beneath the Wolfen's placement parent. Its ship-space height is 7.62 units. The prior cover's 19-unit normalized head and extra head rotation have been removed. Ship rotations and placements are recorded in `cover-scene-v3.json`.

The logo SVG is sourced from [Nintendo 64 (logo).svg on Wikipedia](https://en.wikipedia.org/wiki/File:Nintendo_64_(logo).svg), whose source is Nintendo's Super Mario 64 manual. The original downloaded vector is retained in `nintendo64-logo.svg`.

Open **starwolf64-posed-cover.xcf** for the cover inspired by the supplied Japanese Star Fox 64 cartridge photo. It contains separate rendered layers for Wolf, Panther, Krystal, Kami, Wolfen and Pigma, plus a starfield, battle lighting, logo and editable text. Pigma's render is colorized red in GIMP. All six subjects were rendered from actual project geometry, not generated illustrations.

**starwolf64-cover-scene.blend** contains the posed 3D characters, ship, camera and lights. Textures are packed. Each subject has a named parent object for placement; its original limb hierarchy remains editable. The scene is rendered with Cycles on CPU. The independent transparent plates are in `cover-renders/`. The source capture and pose settings are recorded in `cover-models/models.json` and `cover-scene.json`.

The earlier crew-art prototype remains in **starwolf64-label-template.xcf**.

## Print dimensions

- Cut size: 54.5 mm wide × 62.5 mm high, measured at the central top apex.
- Top corners: 4 mm radius. Bottom corners: 3 mm radius.
- Top edge: 325 mm diameter circle (162.5 mm radius), tangent to the upper corner arcs.
- Bleed: 3 mm on each side; canvas nominally 60.5 × 68.5 mm.
- Resolution: 600 DPI, 1429 × 1618 pixels. Integer pixel rounding changes the canvas dimensions by less than 0.007 mm.

The Paths panel contains the cut contour. The magenta cut / cyan safe-area guide layer is hidden and must remain hidden for printing. Cyan marks a conservative rectangular content area. The artwork group's mask shows the trimmed silhouette; disable that mask to export the full bleed. The PNG files with `-bleed` in the name already include bleed. Print at 100% / actual size, without fitting to the page. Test-fit a paper print before cutting adhesive stock.

## Rebuild

From the project root, with the original game assets available:

```sh
python3 assets/print/starwolf64-label/prepare-cover-models.py
python3 assets/print/starwolf64-label/prepare-arwing.py
python3 assets/print/starwolf64-label/extract-title64.py
/tmp/blender-4.5.0-linux-x64/blender -b --factory-startup -t 12 --python assets/print/starwolf64-label/render-cover.py
/tmp/blender-4.5.0-linux-x64/blender -b --factory-startup --python assets/print/starwolf64-label/add-title64-to-scene.py
/tmp/blender-4.5.0-linux-x64/blender -b --factory-startup --python assets/print/starwolf64-label/align-arwing-lasers.py
/tmp/blender-4.5.0-linux-x64/blender -b --factory-startup -t 12 --python assets/print/starwolf64-label/revise-battle-v6.py
gimp-console -n -d --batch-interpreter=python-fu-eval -b 'exec(open("assets/print/starwolf64-label/assemble-cover.py").read())' --quit
```

The capture calls the existing production compiler in memory and writes only label assets. It includes the currently installed crew modifications and the complete Wolfen hull, wings and recessed cockpit. Pigma comes from `assets/characters/pigma-eyes/head.glb`. Source assets remain unchanged. Keep the character package's existing credits when sharing model files.

The XCF is reopened after saving to check its resolution, cut path, mask and editable heading/footer text layers. `posed-cover-v6-verification.json` records the latest result. The laser script checks the beam parents and muzzle origins; the v6 revision reopens the saved Blender scene to verify that only the nearer ship has beams and both explosions are visible, with the smaller one mirrored.
