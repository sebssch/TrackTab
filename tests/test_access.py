"""Freigabe des Browsers (app/access.py) am laufenden Server."""
import http.client
import json
import os
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from unittest import mock

from app import access, desktop, macapp, server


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

    def test_instance_without_proof_gets_no_key(self):
        # Fassung bis 2.6.0 oder ein fremdes Programm, das das Kennzeichen abgeschrieben hat.
        for extra in ({}, {"instance": access.instance_id()}, {"instance": access.instance_id(), "proof": "x"}):
            answer = mock.MagicMock()
            answer.__enter__.return_value.read.return_value = json.dumps({"ok": True, **extra}).encode()
            with self.subTest(extra), mock.patch.object(desktop.urllib.request, "urlopen", return_value=answer), \
                    mock.patch.object(desktop, "dialog") as dialog, mock.patch.object(access, "with_key") as key:
                with self.assertRaises(desktop.OutdatedInstance):
                    desktop._existing_instance(self.port)
                self.assertEqual(desktop.main(), 1)
                self.assertEqual((dialog.call_count, key.call_count), (1, 0))

    def test_proof_is_bound_to_port_and_nonce(self):
        nonce = "a" * 32
        got = json.loads(self.call(f"/api/ping?n={nonce}")[2])["proof"]
        self.assertEqual(got, access.ping_proof(nonce, self.port))
        self.assertNotIn(got, (access.ping_proof(nonce, self.port + 1), access.ping_proof("b" * 32, self.port)))
        self.assertEqual([access.ping_proof(n, 1) for n in ("", "a", "k" * 32, "A" * 32)], [""] * 4)

    def raw(self, data):
        with socket.create_connection(("127.0.0.1", self.port), timeout=5) as sock:
            sock.sendall(data)
            sock.shutdown(socket.SHUT_WR)
            out = b""
            while block := sock.recv(65536):
                out += block
        return out

    def test_body_is_never_read_as_next_request(self):
        inner = (f"GET /api/ping HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\n\r\n").encode()
        head = f"Host: 127.0.0.1:{self.port}\r\n"
        for name, start in (("ungelesener Koerper", f"GET /manifest.json HTTP/1.1\r\n{head}Content-Length: {len(inner)}\r\n\r\n"),
                            ("chunked", f"GET /manifest.json HTTP/1.1\r\n{head}Transfer-Encoding: chunked\r\n\r\n"),
                            ("doppelt", f"GET /manifest.json HTTP/1.1\r\n{head}Content-Length: 0\r\nContent-Length: 9\r\n\r\n"),
                            ("krumm", f"GET /manifest.json HTTP/1.1\r\n{head}Content-Length: +{len(inner)}\r\n\r\n")):
            with self.subTest(name):
                self.assertEqual(self.raw(start.encode() + inner).count(b"HTTP/1.1 "), 1)
        # Eine echte zweite Anfrage auf derselben Verbindung geht weiter.
        self.assertEqual(self.raw(f"GET /manifest.json HTTP/1.1\r\n{head}Content-Length: 3\r\n\r\nabc".encode()
                                  + inner).count(b"HTTP/1.1 200"), 2)

    def test_zip_form_is_possible(self):
        head = self.call("/api/ping")[1]
        self.assertIn("form-action 'self'", head["Content-Security-Policy"])
        self.assertEqual(head["Referrer-Policy"], "same-origin")
        self.assertEqual(self.call("/api/trash", "POST", self.cookie(), {}, origin="null")[0], 403)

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

    def test_foreign_cookies_do_not_lock_out(self):
        # Cookies gelten je Rechnername: andere Dienste auf 127.0.0.1 stehen mit in der Zeile.
        for other in ('prefs={"a":"b"}', "name=J\u00f6rg", "a=b c", "flag", "=x", 'q="offen'):
            for line in (f"{other}; {self.cookie()}", f"{self.cookie()}; {other}"):
                with self.subTest(line=other):
                    self.assertTrue(access.allowed(line, self.port))
        self.assertFalse(access.allowed(f"x{self.cookie()}", self.port))
        self.assertFalse(access.allowed(None, self.port))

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

    def test_page_title_shows_lock(self):
        # Daran erkennt macapp._focus_or_open() einen gesperrten Tab.
        self.assertIn(f"<title>{access.LOCKED_TITLE}", self.call("/tracktab.html")[2])

    def focus(self, *answers, browser=("com.apple.Safari", "Safari")):
        """_focus_or_open() mit vorgegebenen Antworten von osascript."""
        runs = [mock.Mock(returncode=0, stdout=a.encode()) for a in answers]
        with mock.patch.object(macapp.media, "browser_path", return_value=None), \
             mock.patch.object(macapp, "_default_browser", return_value=browser), \
             mock.patch.object(macapp.subprocess, "run", side_effect=runs) as run, \
             mock.patch.object(access, "with_key", return_value="http://x/?k=geheim") as key, \
             mock.patch.object(access, "_open_in_process", return_value=True) as opened:
            macapp._focus_or_open("http://x/")
        for c in run.call_args_list:
            self.assertNotIn("geheim", " ".join(c.args[0]))
        return [b"geheim" in c.kwargs["input"] for c in run.call_args_list], key.call_count, opened.call_count

    def test_key_only_when_needed(self):
        for browser in (("com.apple.Safari", "Safari"), ("com.google.Chrome", "Google Chrome")):
            with self.subTest(browser[1]):
                self.assertEqual(self.focus("open", browser=browser), ([False], 0, 0))
                self.assertEqual(self.focus("locked", "locked", browser=browser), ([False, True], 1, 0))
                self.assertEqual(self.focus("none", browser=browser), ([False], 1, 1))
        self.assertEqual(self.focus(browser=("org.mozilla.firefox", "Firefox")), ([], 1, 1))

    def test_fallback_opens_without_key(self):
        with mock.patch.object(access, "_open_in_process", return_value=False), \
             mock.patch.object(macapp.media, "open_url") as plain:
            access.open_browser("http://x/", "/Applications/B.app")
        plain.assert_called_once_with("http://x/", "/Applications/B.app")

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

    def test_granted_request_is_not_replaced(self):
        """Zwischen "Erlauben" und dem Abholen darf keine zweite Anfrage die Freigabe verdraengen."""
        with mock.patch.object(access, "_ask", return_value=True) as ask:
            rid = access.request("de")["id"]
            for _ in range(100):
                if access._request["state"] == "granted":
                    break
                time.sleep(0.02)
            self.assertEqual(self.call("/api/access-request", "POST", body={})[0], 429)
            self.assertEqual(ask.call_count, 1)
            self.assertIn("Set-Cookie", self.call(f"/api/access-status?id={rid}")[1])
            # Nie abgeholt (Tab geschlossen): nach kurzer Zeit geht es wieder.
            self.assertIsNotNone(access.request("de"))
            for _ in range(100):
                if access._request["state"] == "granted":
                    break
                time.sleep(0.02)
            access._request["ts"] -= access._GRANT_HOLD_S + 1
            again = access.request("de")
            self.assertIsNotNone(again)
            for _ in range(100):
                if access.status(again["id"]) != "waiting":
                    break
                time.sleep(0.02)

    def test_dialog_deny(self):
        _, state, head = self.ask(False)
        self.assertEqual(state, "denied")
        self.assertNotIn("Set-Cookie", head)
        self.assertEqual(self.call("/api/access-request", "POST", body={})[0], 429)
        self.assertNotIn("Set-Cookie", self.call("/api/access-status?id=falsch")[1])
