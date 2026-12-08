"""Offline tests for scripts/tiktok-auth.py. No network.

    python3 -m unittest discover -s scripts/tests -v
"""

import importlib.util
import io
import os
import pathlib
import stat
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "tiktok-auth.py"
spec = importlib.util.spec_from_file_location("tiktok_auth", SCRIPT)
ta = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ta)


class TikTokAuthTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        p = patch.object(ta, "DIR", pathlib.Path(self.dir.name))
        p.start()
        self.addCleanup(p.stop)
        for name, value in (("app_id", "7000"), ("app_secret", "not-a-real-secret"), ("advertiser_id", "7697050080028737556")):
            (pathlib.Path(self.dir.name) / name).write_text(value)

    def test_the_code_is_read_from_the_landing_address(self):
        self.assertEqual(ta.auth_code("https://iguanacomedy.com/?auth_code=abc123&code=abc123&state="), "abc123")
        with self.assertRaises(SystemExit):
            ta.auth_code("https://iguanacomedy.com/")

    def test_finish_saves_the_token_without_printing_it(self):
        answer = {"code": 0, "data": {"access_token": "tok-value-xyz", "advertiser_ids": ["7697050080028737556"]}}
        out = io.StringIO()
        with patch.object(ta, "post", return_value=answer) as post, redirect_stdout(out):
            ta.cmd_finish("https://iguanacomedy.com/?auth_code=abc123")
        self.assertEqual(post.call_args[0][1], {"app_id": "7000", "secret": "not-a-real-secret", "auth_code": "abc123"})
        token = pathlib.Path(self.dir.name) / "access_token"
        self.assertEqual(token.read_text().strip(), "tok-value-xyz")
        self.assertEqual(stat.S_IMODE(os.stat(token).st_mode), 0o600)
        self.assertNotIn("tok-value-xyz", out.getvalue())
        self.assertNotIn("WARNING", out.getvalue())

    def test_a_refusal_with_http_200_is_still_a_refusal(self):
        with patch.object(ta, "post", return_value={"code": 40002, "message": "auth_code expired"}), \
                self.assertRaises(SystemExit) as raised:
            ta.cmd_finish("?auth_code=old")
        self.assertIn("40002", str(raised.exception))
        self.assertFalse((pathlib.Path(self.dir.name) / "access_token").exists())


if __name__ == "__main__":
    unittest.main()
