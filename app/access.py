"""
Zugriffsschutz der Oberflaeche.

127.0.0.1 ist kein Benutzerkonto: jedes andere Konto und jeder Dienst auf
demselben Mac erreicht den Server und koennte Dateien lesen, umbenennen oder
in den Papierkorb legen. Herkunfts- und Host-Pruefung (server._same_origin())
halten nur fremde Webseiten ab, ein Programm setzt diese Kopfzeilen selbst.

Deshalb antwortet der Server nur Browsern, die einmal freigegeben wurden. Der
Schluessel liegt in <Datenordner>/access.key, lesbar nur fuer das eigene Konto,
und wird zu einem dauerhaften Cookie. Zwei Wege dorthin:

  - Die App oeffnet die Seite selbst: Einmal-Kennung in der Adresse (with_key(),
    60 s gueltig, einmal benutzbar). Sie darf nie in Programmargumenten stehen,
    die sind auf macOS fuer andere Konten sichtbar -- deshalb open_browser().
  - Jeder andere Browser (Lesezeichen, Web-App im Dock): Sperrseite, "Zugriff
    anfragen", Rueckfrage als macOS-Fenster mit einer Zahl zum Vergleichen.

Kein Schutz vor Programmen, die unter demselben Benutzerkonto laufen -- die
koennen die Musikdateien ohnehin direkt anfassen.
"""
from __future__ import annotations

import functools
import hashlib
import hmac
import os
import re
import secrets
import subprocess
import threading
import time
from pathlib import Path
from urllib.parse import urlencode

from . import config as cfgmod

# Ohne Freigabe erreichbar: Lebenszeichen (Einzelinstanz, Warten nach dem
# Beenden) und die festen Dateien der Web-App -- der Browser holt das Manifest
# ohne Cookies. Nichts davon traegt Daten der Bibliothek.
OPEN_ROUTES = frozenset({
    "/api/ping", "/manifest.json", "/sw.js", "/icon-192.png", "/icon-512.png",
    "/apple-touch-icon.png", "/api/access-request", "/api/access-status"})

_KEY_TTL_S = 60
_ASK_TTL_S = 90
_DENIED_PAUSE_S = 30
_GRANT_HOLD_S = 30                    # so lange verdraengt keine neue Anfrage eine erteilte Freigabe
_COOKIE_MAX_AGE = 400 * 86400         # mehr laesst Chrome nicht zu


def key_path() -> Path:
    return cfgmod.resolve(cfgmod.load()["db_path"]).parent / "access.key"


@functools.lru_cache(maxsize=4)
def _read_key(path: str) -> bytes:
    for _ in range(2):
        try:
            raw = Path(path).read_text("ascii").strip()
            if len(raw) >= 40:
                os.chmod(path, 0o600)
                return raw.encode("ascii")
            os.unlink(path)                       # leer oder abgeschnitten
        except FileNotFoundError:
            pass
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            time.sleep(0.05)                      # ein zweiter Prozess war schneller
            continue
        with os.fdopen(fd, "w", encoding="ascii") as fh:
            fh.write(secrets.token_urlsafe(32))
    return Path(path).read_text("ascii").strip().encode("ascii")


def _sign(text: str) -> str:
    return hmac.new(_read_key(str(key_path())), text.encode("utf-8"), hashlib.sha256).hexdigest()


def instance_id() -> str:
    """Kennzeichen dieses Datenordners, steht offen in /api/ping. Daran erkennt
    ein zweiter Start seine eigene Instanz: 127.0.0.1 teilen sich alle
    Benutzerkonten des Mac, dort kann auch das TrackTab eines anderen laufen.
    Der Schluessel laesst sich daraus nicht ablesen."""
    return _sign("instanz")[:16]


def ping_proof(nonce: str, port: int) -> str:
    """Beweis in /api/ping, dass die Gegenseite den Schluessel dieses Datenordners kennt.
    instance_id() steht offen da und laesst sich abschreiben: ein Programm eines anderen
    Kontos auf dem Port bekaeme sonst beim zweiten Start die Einmal-Kennung geschickt. Der
    Port steht mit drin, damit niemand die Frage an den echten Server weiterreicht."""
    return _sign(f"ping:{nonce}:{port}") if re.fullmatch(r"[0-9a-f]{32}", nonce or "") else ""


# ── Einmal-Kennung in der Adresse ─────────────────────────────────────────
_used: dict[str, float] = {}
_LOCK = threading.Lock()


def with_key(url: str) -> str:
    """Adresse zum Oeffnen im Browser. Auch aus einem zweiten Prozess (erneuter
    Doppelklick auf die App): beide kennen dieselbe Schluesseldatei. Erst
    erzeugen, wenn wirklich geoeffnet wird, und nie als Programmargument
    weitergeben (open_browser(), macapp._run_script())."""
    stamp = f"{int(time.time()) + _KEY_TTL_S}-{secrets.token_hex(8)}"
    return f"{url}?{urlencode({'k': f'{stamp}-{_sign("k" + stamp)}'})}"


def redeem(value: str) -> bool:
    stamp, _, signature = str(value or "").rpartition("-")
    if not stamp or not hmac.compare_digest(signature.encode("utf-8"), _sign("k" + stamp).encode("ascii")):
        return False
    until = int(stamp.split("-")[0])
    now = time.time()
    with _LOCK:
        for old in [s for s, t in _used.items() if t < now]:
            del _used[old]
        if until < now or stamp in _used:
            return False
        _used[stamp] = until
    return True


def open_browser(url: str, app_path: str | None = None) -> None:
    """Oeffnet url mit Einmal-Kennung im angegebenen Programm, sonst im
    Standardbrowser. Laeuft im eigenen Prozess ueber NSWorkspace statt ueber
    'open <adresse>', dort stuende die Kennung in den Programmargumenten. Geht
    das nicht (kein pyobjc), wird ohne Kennung geoeffnet: ein schon
    freigegebener Browser kommt hinein, jeder andere sieht die Sperrseite."""
    if not _open_in_process(with_key(url), app_path):
        from . import media
        media.open_url(url, app_path)


def _open_in_process(url: str, app_path: str | None) -> bool:
    try:
        import AppKit
        import Foundation
        ws = AppKit.NSWorkspace.sharedWorkspace()
        target = Foundation.NSURL.URLWithString_(url)
        app = (Foundation.NSURL.fileURLWithPath_(app_path) if app_path
               else ws.URLForApplicationToOpenURL_(target))
        if app is None:
            return False
        done, failed = threading.Event(), []

        def finished(_app, error) -> None:
            if error is not None:
                failed.append(error)
            done.set()

        ws.openURLs_withApplicationAtURL_configuration_completionHandler_(
            [target], app, AppKit.NSWorkspaceOpenConfiguration.configuration(), finished)
        # Ohne Antwort in der Zeit gilt es als geoeffnet: ein kalt startender
        # Browser braucht laenger, ein zweiter Tab waere dann falsch.
        done.wait(10)
        return not failed
    except Exception:                                    # noqa: BLE001
        return False


# ── Cookie ────────────────────────────────────────────────────────────────

def _cookie_name(port: int) -> str:
    # Cookies gelten je Rechnername, nicht je Port: installierte App und
    # eigener Build ueberschrieben sich sonst gegenseitig.
    return f"tracktab_{port}"


def cookie_header(port: int) -> str:
    # Lax statt Strict: ein Link auf die Seite soll wie ein Lesezeichen gehen.
    # Gegen fremde Seiten steht davor _same_origin().
    return (f"{_cookie_name(port)}={_sign('cookie')}; Path=/; Max-Age={_COOKIE_MAX_AGE}; "
            "HttpOnly; SameSite=Lax")


def allowed(cookie: str | None, port: int) -> bool:
    # Nicht http.cookies.SimpleCookie: Cookies gelten je Rechnername, hier
    # stehen also auch die anderer Dienste auf 127.0.0.1. Ein einziger Wert, den
    # es nicht lesen kann (JSON, Leerzeichen, Umlaut), verwirft dort alle anderen.
    want = _sign("cookie").encode("ascii")
    for part in (cookie or "").split(";"):
        name, _, value = part.strip().partition("=")
        if name == _cookie_name(port) and hmac.compare_digest(value.strip().encode("utf-8"), want):
            return True
    return False


# ── Anfrage ueber die Sperrseite ──────────────────────────────────────────
_request: dict | None = None
_pause_until = 0.0

_DIALOG = {
    "de": ("Ein Browser möchte TrackTab öffnen.\n\nNur erlauben, wenn dort gerade die Zahl {number} steht.",
           "Ablehnen", "Erlauben"),
    "en": ("A browser wants to open TrackTab.\n\nOnly allow this if it is showing the number {number} right now.",
           "Deny", "Allow"),
}


def _ask(number: str, lang: str) -> bool:
    """macOS-Rueckfrage im eigenen Benutzerkonto. True nur bei "Erlauben"."""
    text, no, yes = _DIALOG[lang]
    script = ("on run argv\n"
              "tell current application to activate\n"
              "set r to display dialog (item 1 of argv) with title \"TrackTab\" "
              "buttons {item 2 of argv, item 3 of argv} default button 1 cancel button 1 "
              f"with icon caution giving up after {_ASK_TTL_S - 10}\n"
              "return button returned of r\nend run")
    try:
        res = subprocess.run(["osascript", "-e", script, "--", text.format(number=number), no, yes],
                             capture_output=True, timeout=_ASK_TTL_S)
    except (OSError, subprocess.SubprocessError):
        return False
    return res.returncode == 0 and res.stdout.decode("utf-8", "replace").strip() == yes


def request(lang: str) -> dict | None:
    """Neue Anfrage: {"id", "number"}. None, solange eine andere offen oder erteilt, aber
    noch nicht abgeholt ist (der erlaubte Browser bekaeme sonst "abgelehnt"), und kurz
    nach einer Ablehnung (sonst liesse sich der Bildschirm zudecken)."""
    global _request
    with _LOCK:
        now = time.time()
        if now < _pause_until or (_request and (
                _request["state"] == "waiting"
                or _request["state"] == "granted" and now - _request["ts"] < _GRANT_HOLD_S)):
            return None
        req = {"id": secrets.token_urlsafe(16), "number": f"{secrets.randbelow(9000) + 1000}",
               "state": "waiting", "ts": now}
        _request = req

    def run() -> None:
        global _pause_until
        ok = _ask(req["number"], "de" if lang == "de" else "en")
        with _LOCK:
            req["state"] = "granted" if ok else "denied"
            req["ts"] = time.time()
            if not ok:
                _pause_until = time.time() + _DENIED_PAUSE_S

    threading.Thread(target=run, name="access-dialog", daemon=True).start()
    return {"id": req["id"], "number": req["number"]}


def status(request_id: str) -> str:
    """"waiting", "denied" oder "granted" -- letzteres genau einmal."""
    global _request
    with _LOCK:
        if (_request is None or time.time() - _request["ts"] > _ASK_TTL_S + 10
                or not hmac.compare_digest(_request["id"].encode(), str(request_id or "").encode("utf-8"))):
            return "denied"
        state = _request["state"]
        if state == "granted":
            _request = None
        return state


# Eigenstaendige Seite wie die Offline-Seite in sw.js: die Oberflaeche (und mit
# ihr das Sprachdaten-System) steckt im Report, den es hier noch nicht gibt.
# LOCKED_TITLE = Anfang ihres Titels in jeder Sprache: daran erkennt macapp.py
# einen Tab, der zwar offen, aber gesperrt ist.
LOCKED_TITLE = "TrackTab ("
LOCKED_HTML = """<!DOCTYPE html>
<html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>TrackTab (locked)</title>
<link rel="icon" href="/icon-192.png">
<link rel="manifest" href="/manifest.json">
<style>
  body { font: 15px/1.5 -apple-system, BlinkMacSystemFont, sans-serif; background: #24293a;
         color: #e6e9f2; display: flex; align-items: center; justify-content: center;
         min-height: 100vh; margin: 0; }
  main { text-align: center; max-width: 27em; padding: 1.5em; }
  img { width: 88px; height: 88px; }
  h1 { font-size: 1.15em; margin: .8em 0 .3em; }
  p { margin: .5em 0; }
  button { margin-top: 1em; padding: .6em 1.4em; border: 0; border-radius: .5em; background: #4d7cff;
           color: #fff; font: inherit; font-weight: 600; cursor: pointer; }
  button:focus-visible { outline: 3px solid #fff; outline-offset: 2px; }
  button[disabled] { opacity: .5; cursor: default; }
  #number { font-size: 2.6em; font-weight: 700; letter-spacing: .12em; margin: .3em 0 0;
            font-variant-numeric: tabular-nums; }
</style></head>
<body><main>
  <img src="/icon-192.png" alt="">
  <h1 id="title"></h1>
  <p id="text"></p>
  <p id="number" hidden></p>
  <button id="ask" type="button"></button>
  <p id="state" role="status"></p>
</main>
<script>
(() => {
  const de = (navigator.language || "").toLowerCase().startsWith("de");
  const T = de ? {
    title: "Dieser Browser ist noch nicht freigegeben",
    text: "TrackTab antwortet nur Browsern, die du einmal erlaubt hast. So kommt kein anderes Benutzerkonto auf diesem Mac an deine Musik.",
    ask: "Zugriff anfragen",
    wait: "Bestätige jetzt das macOS-Fenster. Dort muss dieselbe Zahl stehen.",
    denied: "Nicht freigegeben. Du kannst es gleich noch einmal versuchen.",
    busy: "Gerade nicht möglich. Bitte in einer halben Minute noch einmal versuchen.",
  } : {
    title: "This browser isn't allowed yet",
    text: "TrackTab only answers browsers you have allowed once. That keeps other user accounts on this Mac away from your music.",
    ask: "Request access",
    wait: "Now confirm the macOS window. It must show the same number.",
    denied: "Not allowed. You can try again in a moment.",
    busy: "Not possible right now. Please try again in half a minute.",
  };
  document.documentElement.lang = de ? "de" : "en";
  if (de) document.title = "TrackTab (gesperrt)";
  const $ = id => document.getElementById(id);
  for (const id of ["title", "text", "ask"]) $(id).textContent = T[id];
  const done = msg => { $("state").textContent = msg; $("number").hidden = true; $("ask").disabled = false; };
  $("ask").onclick = async () => {
    $("ask").disabled = true;
    try {
      const res = await fetch("/api/access-request", {method: "POST", body: JSON.stringify({lang: de ? "de" : "en"})});
      if (!res.ok) return done(T.busy);
      const req = await res.json();
      $("number").textContent = req.number;
      $("number").hidden = false;
      $("state").textContent = T.wait;
      for (;;) {
        await new Promise(r => setTimeout(r, 700));
        const st = await (await fetch("/api/access-status?id=" + encodeURIComponent(req.id), {cache: "no-store"})).json();
        if (st.state === "granted") return location.replace("/tracktab.html");
        if (st.state !== "waiting") return done(T.denied);
      }
    } catch (e) { done(T.busy); }
  };
})();
</script>
</body></html>
"""
