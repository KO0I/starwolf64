"""Prepare the audio-free playlist UI and metadata for BYOROM hosting."""
import json
from pathlib import Path
import sys

def files(root):
    sys.path.insert(0, str(root / "tools"))
    from sfx_catalog import catalog
    records = catalog()
    template = (root / "tools/sfx_playlist.html").read_text()
    start = template.index("<script>\n")
    end = template.index("</script>", start)
    code = template[start + len("<script>\n"):end]
    code = code.replace("const tracks = JSON.parse(document.querySelector('#tracks-data').textContent);\n", "")
    code = code.replace("download.download = ''", "download.download = track.filename")
    code = code.replace("download.download=''", "download.download=track.filename")
    bootstrap = """let installed=false;
window.STARSHIP_INSTALL_PLAYLIST=(tracks,downloads)=>{
  if(installed||!Array.isArray(tracks)||!tracks.length||tracks.some(t=>!t.file.startsWith('blob:'))) throw Error('Prepare your ROM first.');
  installed=true;
  document.getElementById('rom-required').hidden=true;
  document.getElementById('playlist-controls').hidden=false;
  const bundle=document.getElementById('download-clips');
  bundle.href=downloads.bundle;bundle.download='Starship-sound-effects.zip';
  const mix=document.getElementById('download-mix');
  mix.href=downloads.mix;mix.download='Starship sound effects.wav';
"""
    template = template[:start] + "<script>\n" + bootstrap + code + "\n};\n</script>" + template[end + len("</script>"):]
    template = template.replace('<script id="tracks-data" type="application/json">__PLAYLIST_JSON__</script>', '')
    template = template.replace('<section class="deck"', '<p id="rom-required">Choose and extract your ROM on the <a href="./index.html" target="_top">main page</a> to unlock these sounds.</p>\n<div id="playlist-controls" hidden>\n<section class="deck"', 1)
    template = template.replace('</footer>', '</footer>\n</div>', 1)
    template = template.replace('<a href="Starship sound effects.m3u8" download>Playlist for VLC</a>',
        '<a id="download-clips" download>Download all sounds</a>')
    template = template.replace('<a href="Starship sound effects.wav" download>Continuous audio mix</a>',
        '<a id="download-mix" download>Continuous audio mix</a>')
    return {"sound-effects.html": template.encode(),
            "sound-effects.json": (json.dumps(records) + "\n").encode()}
