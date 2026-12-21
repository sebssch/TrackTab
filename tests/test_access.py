"""Freigabe des Browsers (app/access.py) am laufenden Server."""
import http.client
import json
import os
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from unittest import mock

from app import access, desktop, server


class Access(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        report = server.cfgmod.resolve("data/tracktab.html")
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text("<p>Bibliothek</p>", encoding="utf-8")
        handler = type("H", (server._Handler,), {"report_path": report})
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.flush = mock.patch.object(server.REPORT, "flush")
        cls.flush.start()

    @classmethod
    def tearDownClass(cls):
        cls.flush.stop()
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def setUp(self):
        access._request, access._pause_until = None, 0.0

    def call(self, path, method="GET", cookie="", body=None, origin=None, host=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        headers = {"Host": host or f"127.0.0.1:{self.port}"}
        if method == "POST":
            headers["Origin"] = origin or f"http://127.0.0.1:{self.port}"
        if cookie:
            headers["Cookie"] = cookie
        c.request(method, path, body=json.dumps(body) if body is not None else None, headers=headers)
        r = c.getresponse()
        out = (r.status, dict(r.getheaders()), r.read().decode("utf-8", "replace"))
        c.close()
        return out

    def cookie(self):
        return access.cookie_header(self.port).split(";")[0]

    def test_second_start_finds_only_its_own_instance(self):
        with mock.patch.object(desktop, "_PORT_TRIES", 1):
            self.assertEqual(desktop._existing_instance(self.port), self.port)
        # Anderes Benutzerkonto = anderer Datenordner = eigener Prozess.
        code = ("import sys; from app import config; config.use_base_dir(sys.argv[1]); from app import desktop; "
                "desktop._PORT_TRIES = 1; print(desktop._existing_instance(int(sys.argv[2])))")
        with tempfile.TemporaryDirectory() as other:
            res = subprocess.run([sys.executable, "-c", code, other, str(self.port)],
                                 capture_output=True, text=True, timeout=30)
        self.assertEqual(res.stdout.strip(), "None", res.stderr)

    def test_older_version_counts_as_own(self):
        answer = mock.MagicMock()
        answer.__enter__.return_value.read.return_value = b'{"ok": true, "version": "2.0"}'
        with mock.patch.object(desktop.urllib.request, "urlopen", return_value=answer):
            self.assertEqual(desktop._existing_instance(self.port), self.port)

    def test_locked_without_cookie(self):
        code, _, body = self.call("/tracktab.html")
        self.assertEqual(code, 401)
        self.assertNotIn("Bibliothek", body)
        for path, method in (("/api/ignored", "GET"), ("/api/audio?path=/etc/hosts", "GET"),
                             ("/api/trash", "POST"), ("/api/settings", "GET"), ("/api/quit", "POST")):
            with self.subTest(path):
                self.assertEqual(self.call(path, method, body={} if method == "POST" else None)[0], 401)

    def test_open_routes(self):
        for path in ("/api/ping", "/manifest.json", "/sw.js", "/icon-192.png"):
            with self.subTest(path):
                self.assertEqual(self.call(path)[0], 200)

    def test_cookie_opens(self):
        self.assertIn("Bibliothek", self.call("/tracktab.html", cookie=self.cookie())[2])
        self.assertEqual(self.call("/api/ignored", cookie=self.cookie())[0], 200)
        self.assertEqual(self.call("/api/ignored", cookie=self.cookie()[:-1] + "x")[0], 401)
        self.assertEqual(self.call("/api/ignored", cookie=f"tracktab_{self.port + 1}=" + self.cookie().split("=")[1])[0], 401)

    def test_cookie_does_not_replace_origin_check(self):
        for kw in ({"origin": "http://127.0.0.1:3000"}, {"host": "boese.example"}):
            self.assertEqual(self.call("/api/ignore", "POST", self.cookie(), {}, **kw)[0], 403)

    def test_key_works_once(self):
        path = access.with_key("/tracktab.html")
        code, head, _ = self.call(path)
        self.assertEqual((code, head["Location"]), (303, "/tracktab.html"))
        self.assertIn("HttpOnly", head["Set-Cookie"])
        self.assertIn("Bibliothek", self.call("/tracktab.html", cookie=head["Set-Cookie"].split(";")[0])[2])
        self.assertNotIn("Set-Cookie", self.call(path)[1])
        self.assertNotIn("Set-Cookie", self.call("/tracktab.html?k=1-2-3")[1])
        with mock.patch.object(access, "_KEY_TTL_S", -5):
            self.assertNotIn("Set-Cookie", self.call(access.with_key("/tracktab.html"))[1])

    def test_key_file_is_private(self):
        access._sign("x")
        self.assertEqual(stat.S_IMODE(os.stat(access.key_path()).st_mode), 0o600)

    def ask(self, answer):
        with mock.patch.object(access, "_ask", return_value=answer):
            code, _, body = self.call("/api/access-request", "POST", body={"lang": "de"})
            self.assertEqual(code, 200)
            rid = json.loads(body)["id"]
            for _ in range(50):
                _, head, body = self.call(f"/api/access-status?id={rid}")
                if json.loads(body)["state"] != "waiting":
                    return rid, json.loads(body)["state"], head
                time.sleep(0.02)

    def test_dialog_allow(self):
        rid, state, head = self.ask(True)
        self.assertEqual(state, "granted")
        self.assertEqual(self.call("/api/ignored", cookie=head["Set-Cookie"].split(";")[0])[0], 200)
        self.assertNotIn("Set-Cookie", self.call(f"/api/access-status?id={rid}")[1])

    def test_dialog_deny(self):
        _, state, head = self.ask(False)
        self.assertEqual(state, "denied")
        self.assertNotIn("Set-Cookie", head)
        self.assertEqual(self.call("/api/access-request", "POST", body={})[0], 429)
        self.assertNotIn("Set-Cookie", self.call("/api/access-status?id=falsch")[1])
