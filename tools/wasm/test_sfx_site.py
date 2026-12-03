from pathlib import Path
import json
import unittest
import sfx_site

ROOT=Path(__file__).resolve().parents[2]

class SoundSiteTests(unittest.TestCase):
    def test_public_playlist_contains_only_metadata_and_a_locked_player(self):
        files=sfx_site.files(ROOT)
        page=files["sound-effects.html"].decode()
        catalog=json.loads(files["sound-effects.json"])
        self.assertTrue(catalog)
        self.assertIn('id="playlist-controls" hidden',page)
        self.assertIn('id="rom-required"',page)
        self.assertIn("window.STARSHIP_INSTALL_PLAYLIST=",page)
        self.assertNotIn("__PLAYLIST_JSON__",page)
        self.assertNotIn('href="Starship sound effects.wav"',page)
        self.assertNotIn('href="Starship sound effects.m3u8"',page)
        self.assertTrue(all(set(row).isdisjoint({"sha256","bytes","pcm"}) for row in catalog))
        self.assertTrue(all(not name.endswith((".wav",".mp3",".o2r",".z64",".zip")) for name in files))

if __name__=="__main__":
    unittest.main()
