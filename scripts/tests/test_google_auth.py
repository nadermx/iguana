"""Offline tests for scripts/google-auth.py (the consent link, the pasted address, the saved token). No network.

    python3 -m unittest discover -s scripts/tests -v
"""

import base64
import hashlib
import importlib.util
import io
import json
import os
import pathlib
import stat
import tempfile
import unittest
import urllib.parse
from contextlib import redirect_stdout
from unittest.mock import patch

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "google-auth.py"
spec = importlib.util.spec_from_file_location("google_auth", SCRIPT)
ga = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ga)

CREDS = {"client_id": "123-abc.apps.googleusercontent.com", "client_secret": "not-a-real-secret",
         "google_account": "hello@iguanacomedy.com"}


class GoogleAuthTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.creds = pathlib.Path(self.dir.name) / "google.json"
        self.creds.write_text(json.dumps(CREDS))
        patches = [patch.object(ga, "CREDENTIALS", self.creds),
                   patch.object(ga, "PENDING", self.creds.with_name(".google-auth-pending.json"))]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.dir.cleanup)

    def link(self):
        out = io.StringIO()
        with redirect_stdout(out):
            ga.cmd_link()
        return urllib.parse.parse_qs(urllib.parse.urlsplit(out.getvalue().strip()).query)

    def test_the_link_asks_for_what_the_server_needs(self):
        q = self.link()
        self.assertEqual(q["redirect_uri"], ["http://127.0.0.1:8765/"])
        self.assertEqual(q["access_type"], ["offline"])
        self.assertEqual(q["prompt"], ["consent"])
        self.assertEqual(q["login_hint"], ["hello@iguanacomedy.com"])
        self.assertEqual(sorted(q["scope"][0].split()), sorted(ga.SCOPES))
        verifier = json.loads(ga.PENDING.read_text())["verifier"]
        expected = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        self.assertEqual(q["code_challenge"], [expected])
        self.assertNotIn("not-a-real-secret", json.dumps(q), "the secret never goes in the link")

    def test_finish_saves_the_token_without_printing_it(self):
        state = self.link()["state"][0]
        token = {"refresh_token": "1//refresh-token-value", "access_token": "ya29.x",
                 "scope": " ".join(ga.SCOPES)}
        out = io.StringIO()
        with patch.object(ga, "exchange", return_value=token) as exchange, redirect_stdout(out):
            ga.cmd_finish(f"http://127.0.0.1:8765/?state={state}&code=4/0abc&scope=x")
        self.assertEqual(exchange.call_args[0][1], "4/0abc")
        saved = json.loads(self.creds.read_text())
        self.assertEqual(saved["refresh_token"], "1//refresh-token-value")
        self.assertEqual(saved["client_secret"], "not-a-real-secret", "the rest of the file is kept")
        self.assertEqual(stat.S_IMODE(os.stat(self.creds).st_mode), 0o600)
        self.assertNotIn("refresh-token-value", out.getvalue())
        self.assertFalse(ga.PENDING.exists(), "a link is good for one token")

    def test_an_address_from_an_older_link_is_refused(self):
        self.link()
        with patch.object(ga, "exchange") as exchange, self.assertRaises(SystemExit):
            ga.cmd_finish("http://127.0.0.1:8765/?state=someone-elses&code=4/0abc")
        exchange.assert_not_called()

    def test_a_refusal_on_the_consent_screen_is_said_plainly(self):
        with self.assertRaises(SystemExit) as raised:
            ga.parse_return("http://127.0.0.1:8765/?error=access_denied&state=x")
        self.assertIn("access_denied", str(raised.exception))

    def test_unticked_scopes_are_named(self):
        state = self.link()["state"][0]
        token = {"refresh_token": "1//r", "scope": ga.SCOPES[2]}
        out = io.StringIO()
        with patch.object(ga, "exchange", return_value=token), redirect_stdout(out):
            ga.cmd_finish(f"?state={state}&code=4/0abc")
        self.assertIn("NOT granted", out.getvalue())
        self.assertIn("adwords", out.getvalue())


if __name__ == "__main__":
    unittest.main()
