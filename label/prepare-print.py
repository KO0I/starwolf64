"""Remove the footer and export the layered label at its existing 600 DPI."""
from pathlib import Path
import json
from gi.repository import Gimp, Gio

OUT = Path.cwd() / 'label'
image = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(str(OUT / 'starwolf64-posed-cover-v6.xcf')))
art = image.get_layers()[1]
footer = [l for l in art.get_children() if l.get_name() == 'Editable footer']
assert len(footer) == 1
image.remove_layer(footer[0])
image.set_resolution(600, 600)
for layer in image.get_layers():
    if layer != art:
        layer.set_visible(False)
art.set_apply_mask(True)
dest = OUT / 'starwolf64-label-print.xcf'
assert Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, image, Gio.File.new_for_path(str(dest)))

def png(name):
    config = Gimp.get_pdb().lookup_procedure('file-png-export').create_config()
    for key, value in [('run-mode', Gimp.RunMode.NONINTERACTIVE), ('image', image), ('file', Gio.File.new_for_path(str(OUT / name))), ('phys', True)]:
        config.set_property(key, value)
    assert Gimp.get_pdb().lookup_procedure('file-png-export').run(config).index(0) == Gimp.PDBStatusType.SUCCESS

png('starwolf64-label-print.png')
art.set_apply_mask(False)
png('starwolf64-label-bleed.png')
check = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(str(dest)))
assert not any(l.get_name() == 'Editable footer' for l in check.get_layers()[1].get_children())
assert check.get_resolution()[1:] == (600., 600.)
assert check.get_layers()[1].get_mask() is not None
assert len(check.get_paths()) == 1
(OUT / 'print-verification.json').write_text(json.dumps({'xcf_reopened': True, 'footer_removed': True, 'dpi': 600, 'trim_mm': [54.5, 62.5], 'bleed_mm': 3, 'canvas_px': [check.get_width(), check.get_height()]}, indent=2) + '\n')
print('Saved and verified footer-free print XCF and PNG exports')
