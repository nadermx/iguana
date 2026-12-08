"""Offline tests for scripts/social-video.py (targets, caption checks, source checks). No network.

    python3 -m unittest discover -s scripts/tests -v
"""

import importlib.util
import pathlib
import tempfile
import unittest

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "social-video.py"
spec = importlib.util.spec_from_file_location("social_video", SCRIPT)
sv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sv)

URL = "https://api.iguanacomedy.com/site-videos/abc.mp4"


class TargetTests(unittest.TestCase):
    def test_aliases_and_order(self):
        self.assertEqual(sv.parse_targets("ig, yt,ig"), ["instagram", "youtube"])
        self.assertEqual(sv.parse_targets("all"), list(sv.PLATFORMS))

    def test_unknown_refused(self):
        with self.assertRaises(SystemExit):
            sv.parse_targets("tiktok")


class TextTests(unittest.TestCase):
    def test_clean_caption_passes(self):
        self.assertEqual(sv.text_problems("Esta noche en Playa.\nLink in bio", "Esta noche", list(sv.PLATFORMS)), [])

    def test_dash_blocked(self):
        self.assertTrue(any("dash" in p for p in sv.text_problems("Live \u2014 tonight", "t", ["facebook"])))

    def test_instagram_link_blocked(self):
        self.assertTrue(sv.text_problems("Tickets https://x.y", "t", ["instagram"]))
        self.assertEqual(sv.text_problems("Tickets https://x.y", "t", ["facebook"]), [])

    def test_youtube_title(self):
        self.assertTrue(sv.text_problems("c", "x" * 101, ["youtube"]))
        self.assertTrue(sv.text_problems("c", "a <b>", ["youtube"]))
        self.assertEqual(sv.default_title("\n  First line  \nsecond"), "First line")

    def test_length_limit(self):
        self.assertTrue(sv.text_problems("a" * 2201, "t", ["instagram"]))


class SourceTests(unittest.TestCase):
    def test_meta_needs_https_url(self):
        with tempfile.NamedTemporaryFile(suffix=".mp4") as fh:
            self.assertTrue(sv.source_problems(fh.name, ["instagram"]))
            self.assertEqual(sv.source_problems(fh.name, ["youtube"]), [])
        self.assertEqual(sv.source_problems(URL, list(sv.PLATFORMS)), [])
        self.assertTrue(sv.source_problems("http://x/y.mp4", ["facebook"]))

    def test_notes(self):
        notes = sv.media_notes({"width": 1080, "height": 1920, "seconds": 45, "bytes": 9e6}, ["instagram", "youtube"])
        self.assertTrue(any("Short" in n for n in notes))
        self.assertTrue(any("letterboxed" in n for n in sv.media_notes({"width": 1920, "height": 1080, "seconds": 30},
                                                                       ["instagram"])))

    def test_youtube_metadata(self):
        meta = sv.youtube_metadata("cap", "Title", "unlisted")
        self.assertEqual(meta["status"]["privacyStatus"], "unlisted")
        self.assertEqual(meta["snippet"]["categoryId"], "23")


if __name__ == "__main__":
    unittest.main()
