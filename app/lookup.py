"""
Online-Metadatenvorschlaege -- rein manuell angestossen (Button im
Bearbeiten-Dialog), nie automatisch, nie serverseitig zwischengespeichert.

Shazam selbst hat keine nutzbare Public API fuer Drittanbieter. Beatport
wurde geprueft und verworfen: die Suchseite sitzt hinter einem
Cloudflare-Bot-Check (HTTP 403, 'cf-mitigated: challenge'), die offizielle
API (api.beatport.com/v4) verlangt einen Account/Client-Key (HTTP 401) --
beides ohne Login nicht nutzbar. Stattdessen drei Quellen, alle ohne
API-Key/Login:
  1. iTunes Search API   -- Artist/Titel/Album/Genre/Cover.
  2. Deezer               -- Artist/Titel/Album/Cover, als einzige Quelle
                              teilweise auch BPM (Track-Detail-Endpunkt) und
                              das Label (Album-Endpunkt).
  3. MusicBrainz           -- nur als Rueckfallebene, wenn beide anderen
                              nichts finden (strengeres Rate-Limit).

Jeder Quellen-Aufruf ist einzeln try/except-gekapselt: ein Netzwerkfehler
oder eine geaenderte API dieser Quelle darf weder den Endpunkt zum Absturz
bringen noch die anderen Quellen verhindern -- im Zweifel liefert eine
Quelle einfach eine leere Liste.
"""
from __future__ import annotations

import functools
import http.client
import ipaddress
import json
import re
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from . import errlog

_TIMEOUT_S = 8
_USER_AGENT = "tracktab/1.0 (lokales Tool, kein Server-Client)"

# Obergrenze fuer ein geladenes Cover -- resp.read() ohne Argument wuerde
# lesen, was auch immer die Gegenseite schickt.
_MAX_COVER_BYTES = 10 * 1024 * 1024
# Was als Cover in die Datei geschrieben werden darf. Dieselbe Liste wie
# server._COVER_MIMES; hier noch einmal, weil lookup.py bewusst nichts aus
# dem Server importiert.
_COVER_MIMES = frozenset({"image/jpeg", "image/png", "image/gif", "image/webp",
                          "image/avif", "image/bmp"})


_COVER_HOPS = 3        # Umleitungen, denen fetch_cover() hoechstens folgt


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):    # Weiterleitungen pruefen wir selbst
        return None


def _public_addrs(host: str) -> list[str]:
    """
    Loest host auf und liefert die Adressen, mit denen verbunden werden darf --
    keine, sobald auch nur EINE davon nicht oeffentlich ist.

    Die Cover-URL kommt beim Ziehen eines Bildes aus dem Browser von einer
    beliebigen, nicht vertrauenswuerdigen Seite. Ohne diese Pruefung wuerde
    der Server als Bruecke ins lokale Netz dienen: Router-Oberflaechen,
    Dienste auf localhost, Adressen im eigenen Subnetz. Das Ergebnis liesse
    sich sogar zurueckholen -- es landet als Cover in der Datei und ist
    danach ueber /api/cover wieder lesbar.

    Die Verbindung MUSS danach mit genau diesen Adressen aufgebaut werden
    (_open_public()), nicht erneut ueber den Namen: ein Angreifer mit eigenem
    DNS (TTL 0) liefert sonst bei der Pruefung eine oeffentliche Adresse und
    beim Verbinden 127.0.0.1 (DNS-Rebinding).
    """
    if not host:
        return []
    try:
        infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        return []
    for info in infos:
        try:
            ip = ipaddress.ip_address(info[4][0])
        except ValueError:
            return []
        # is_global zusaetzlich: 100.64.0.0/10 (CGNAT, Tailscale) ist weder privat noch reserviert.
        if (not ip.is_global or ip.is_private or ip.is_loopback or ip.is_link_local
                or ip.is_reserved or ip.is_multicast or ip.is_unspecified):
            return []
    return list(dict.fromkeys(info[4][0] for info in infos))


def _is_public_host(host: str) -> bool:
    """Nur fuer Ja/Nein-Fragen. Wer danach verbindet, nimmt _open_public()."""
    return bool(_public_addrs(host))


def _connect_pinned(conn, ips: list[str]) -> socket.socket:
    """Der Reihe nach versuchen, wie es http.client mit einem Namen auch tut:
    ist IPv6 gestoert, kommt die Verbindung ueber IPv4 zustande."""
    error: OSError | None = None
    for ip in ips:
        try:
            return socket.create_connection((ip, conn.port), conn.timeout, conn.source_address)
        except OSError as exc:
            error = exc
    raise error or OSError("keine Adresse")


class _PinnedHTTPConnection(http.client.HTTPConnection):
    """Verbindet mit den vorab geprueften Adressen statt erneut aufzuloesen.
    Host-Kopfzeile bleibt der Name."""

    def __init__(self, *args, pinned_ips: list[str], **kwargs):
        super().__init__(*args, **kwargs)
        self._pinned_ips = pinned_ips

    def connect(self):
        self.sock = _connect_pinned(self, self._pinned_ips)


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    """Wie _PinnedHTTPConnection; Zertifikat und SNI gelten weiter dem Namen."""

    def __init__(self, *args, pinned_ips: list[str], **kwargs):
        super().__init__(*args, **kwargs)
        self._pinned_ips = pinned_ips

    def connect(self):
        sock = _connect_pinned(self, self._pinned_ips)
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


class _PinnedHTTPHandler(urllib.request.HTTPHandler):
    def __init__(self, ips: list[str]):
        super().__init__()
        self._ips = ips

    def http_open(self, req):
        return self.do_open(functools.partial(_PinnedHTTPConnection, pinned_ips=self._ips), req)


class _PinnedHTTPSHandler(urllib.request.HTTPSHandler):
    def __init__(self, ips: list[str]):
        super().__init__()
        self._ips = ips

    def https_open(self, req):
        return self.do_open(functools.partial(_PinnedHTTPSConnection, pinned_ips=self._ips),
                            req, context=self._context)


def _open_public(url: str, headers: dict, timeout: float):
    """
    Oeffnet url nur, wenn das Ziel oeffentlich ist -- und verbindet dann mit
    genau den geprueften Adressen (siehe _public_addrs()). Folgt keinen
    Umleitungen (HTTPError mit Location an den Aufrufer, der das Ziel selbst
    erneut hierueber oeffnet). None = Ziel nicht erlaubt.

    Ohne Proxy (ProxyHandler({})): ueber einen Proxy liefe die Verbindung zu
    dessen Adresse, die Festlegung waere wirkungslos.
    """
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https"):
        return None
    try:
        ips = _public_addrs(parts.hostname or "")
    except ValueError:
        return None
    if not ips:
        return None
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}), _NoRedirect,
        _PinnedHTTPHandler(ips), _PinnedHTTPSHandler(ips))
    return opener.open(urllib.request.Request(url, headers=headers), timeout=timeout)


def _year_from(raw: str) -> int | None:
    digits = "".join(c for c in str(raw or "")[:4] if c.isdigit())
    return int(digits) if len(digits) == 4 else None


_JSON_MAX = 2 * 1024 * 1024
_FETCH_MAX_S = 30.0


def read_capped(resp, limit: int, seconds: float = _FETCH_MAX_S) -> bytes | None:
    """Antwort lesen, None ab 'limit' Bytes oder 'seconds' Dauer. Das Zeitlimit der Verbindung
    gilt nur je Leseschritt: ein Server, der tropfenweise antwortet, hielte sonst ewig auf."""
    end, parts, size = time.monotonic() + seconds, [], 0
    while chunk := resp.read1(65536):
        size += len(chunk)
        if size > limit or time.monotonic() > end:
            return None
        parts.append(chunk)
    return b"".join(parts)


def _get_json(url: str, headers: dict | None = None) -> dict | list | None:
    req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT, **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=_TIMEOUT_S) as resp:
            data = read_capped(resp, _JSON_MAX)
            return json.loads(data.decode("utf-8", "replace")) if data else None
    except (urllib.error.URLError, TimeoutError, ValueError, OSError, RecursionError):
        return None


def fetch_cover(url: str) -> tuple[bytes, str] | None:
    """Laedt ein Cover-Bild von einer Lookup-Quelle (iTunes/Deezer-Artwork-URL)
    oder einer per Drag&Drop aus dem Browser gezogenen Bild-URL.
    Fuer die "Nur Cover uebernehmen"-Aktion im Tags-Dialog -- wie _get_json
    darf ein Fehler hier nie den Endpunkt zum Absturz bringen.
    Nur http(s) zulassen: die URL kommt bei einem Browser-Drop von einer
    beliebigen, nicht vertrauenswuerdigen Webseite -- urlopen() wuerde sonst
    auch file:/ftp:/... oeffnen (lokale Dateien lesbar machen). Aus demselben
    Grund muss das Ziel oeffentlich erreichbar sein (_is_public_host), die
    Antwort ein Bild und ihre Groesse begrenzt."""
    # Umleitungen selbst verfolgen statt urlopen() folgen zu lassen: sonst
    # ist die Anfrage an das Umleitungsziel schon unterwegs, bevor es
    # geprueft werden kann -- eine oeffentliche Adresse koennte so einen
    # Abruf ins lokale Netz ausloesen (Router, Dienste auf localhost), auch
    # wenn dessen Antwort danach verworfen wird.
    for _ in range(_COVER_HOPS + 1):
        try:
            resp = _open_public(url, {"User-Agent": _USER_AGENT}, _TIMEOUT_S)
            if resp is None:
                return None
            with resp:
                mime = (resp.headers.get_content_type() or "").strip().lower()
                if mime not in _COVER_MIMES:
                    return None
                data = read_capped(resp, _MAX_COVER_BYTES)
                return (data, mime) if data is not None else None
        except urllib.error.HTTPError as exc:
            loc = exc.headers.get("Location") if exc.code in (301, 302, 303, 307, 308) else None
            if not loc:
                return None
            url = urllib.parse.urljoin(url, loc)
        except (urllib.error.URLError, TimeoutError, OSError, ValueError):
            return None
    return None


def search_itunes(artist: str, title: str, query: str = "") -> list[dict]:
    term = query.strip() if query else " ".join(p for p in (artist, title) if p).strip()
    if not term:
        return []
    url = "https://itunes.apple.com/search?" + urllib.parse.urlencode(
        {"term": term, "media": "music", "entity": "song", "limit": 5})
    data = _get_json(url)
    if not isinstance(data, dict):
        return []
    out = []
    for item in data.get("results", []) or []:
        cover = item.get("artworkUrl100") or ""
        if cover:
            cover = cover.replace("100x100bb", "600x600bb")
        out.append({
            "source": "iTunes",
            "artist": item.get("artistName") or "",
            "title": item.get("trackName") or "",
            "album": item.get("collectionName") or "",
            "genre": item.get("primaryGenreName") or "",
            "year": _year_from(item.get("releaseDate")),
            "bpm": None,
            "cover": cover,
        })
    return out


def search_deezer(artist: str, title: str, query: str = "") -> list[dict]:
    term = query.strip() if query else " ".join(p for p in (artist, title) if p).strip()
    if not term:
        return []
    url = "https://api.deezer.com/search?" + urllib.parse.urlencode({"q": term, "limit": 5})
    data = _get_json(url)
    if not isinstance(data, dict):
        return []
    items = (data.get("data") or [])[:5]
    # BPM und Label stehen nicht im Suchergebnis: je Track und je Album eine
    # weitere Abfrage, gleichzeitig, damit die Suche nicht laenger dauert.
    albums = list(dict.fromkeys(a for a in ((i.get("album") or {}).get("id") for i in items) if a))
    with ThreadPoolExecutor(max_workers=5) as pool:
        bpms = list(pool.map(lambda i: _deezer_bpm(i["id"]) if i.get("id") else None, items))
        labels = dict(zip(albums, pool.map(_deezer_label, albums)))
    out = []
    for item, bpm in zip(items, bpms):
        album = item.get("album") or {}
        out.append({
            "source": "Deezer",
            "artist": (item.get("artist") or {}).get("name") or "",
            "title": item.get("title") or "",
            "album": album.get("title") or "",
            "genre": "",
            "year": None,
            "bpm": bpm,
            "label": labels.get(album.get("id"), ""),
            "cover": album.get("cover_medium") or album.get("cover") or "",
        })
    return out


def _deezer_bpm(track_id: int) -> float | None:
    data = _get_json("https://api.deezer.com/track/"
                     + urllib.parse.quote(str(track_id), safe=""))
    if not isinstance(data, dict):
        return None
    bpm = data.get("bpm") or 0
    return float(bpm) if bpm else None


def _deezer_label(album_id: int) -> str:
    data = _get_json("https://api.deezer.com/album/"
                     + urllib.parse.quote(str(album_id), safe=""))
    return str(data.get("label") or "").strip() if isinstance(data, dict) else ""


def search_musicbrainz(artist: str, title: str, query: str = "") -> list[dict]:
    if query:
        q = query.strip()
    else:
        parts = []
        if artist:
            parts.append(f'artist:"{artist}"')
        if title:
            parts.append(f'recording:"{title}"')
        if not parts:
            return []
        q = " AND ".join(parts)
    if not q:
        return []
    url = "https://musicbrainz.org/ws/2/recording?" + urllib.parse.urlencode(
        {"query": q, "fmt": "json", "limit": 5})
    data = _get_json(url)
    if not isinstance(data, dict):
        return []
    out = []
    for rec in data.get("recordings", []) or []:
        credits = rec.get("artist-credit") or []
        artist_name = credits[0].get("name") if credits else ""
        releases = rec.get("releases") or []
        first_release = releases[0] if releases else {}
        album = first_release.get("title") or ""
        out.append({
            "source": "MusicBrainz",
            "artist": artist_name or "",
            "title": rec.get("title") or "",
            "album": album,
            "genre": "",
            "year": _year_from(first_release.get("date")),
            "bpm": None,
            "cover": "",
        })
    return out


_UPDATE_REPO = "sebssch/TrackTab"
REPO_URL = f"https://github.com/{_UPDATE_REPO}"


def check_update(current_version: str) -> dict | None:
    """Vergleicht die laufende Version gegen den neuesten GitHub-Release.

    Angestossen ueber den Link im Einstellungen-Dialog und (Schalter
    update_check_on_start) beim App-Start -- der Start-Weg geht ueber
    check_update_cached(), damit nicht jedes Neuladen der Seite GitHub
    fragt. Liefert None bei jedem Fehler (Repo privat/nicht erreichbar,
    kein Release, unerwartete Antwort) -- derselbe stille Fallback wie bei
    den anderen Quellen in dieser Datei, der Aufrufer zeigt dafuer nur
    "nicht erreichbar" statt einer Fehlermeldung."""
    data = _get_json(f"https://api.github.com/repos/{_UPDATE_REPO}/releases/latest")
    if not isinstance(data, dict):
        return None
    tag = str(data.get("tag_name") or "").strip()
    latest = tag[1:] if tag.lower().startswith("v") else tag
    latest_parts = _version_tuple(latest)
    current_parts = _version_tuple(current_version)
    if latest_parts is None or current_parts is None:
        return None
    return {
        "current_version": current_version,
        "latest_version": latest,
        "update_available": latest_parts > current_parts,
        "release_url": data.get("html_url") or "",
    }


# Prozesslokaler Zwischenspeicher fuer den Start-Hinweis: app.js fragt bei
# jedem Laden der Seite, "beim Start" soll aber heissen: einmal je App-Start
# (danach hoechstens alle 24 h, falls die App tagelang laeuft). Ein
# Fehlschlag (offline) wird nur kurz gehalten. Die manuelle Pruefung fragt
# immer frisch und frischt den Speicher dabei mit auf.
UPDATE_CACHE_S = 24 * 3600
UPDATE_FAIL_CACHE_S = 15 * 60
_update_lock = threading.Lock()
_update_check: tuple[float, dict | None] | None = None
_update_changes: dict[tuple[str, str, str], list[dict]] = {}


def check_update_cached(current_version: str, fresh: bool = False) -> dict | None:
    """check_update() mit Zwischenspeicher (siehe UPDATE_CACHE_S)."""
    global _update_check
    now = time.monotonic()
    with _update_lock:
        hit = _update_check
    if hit is not None and not fresh:
        ts, result = hit
        if now - ts < (UPDATE_CACHE_S if result is not None else UPDATE_FAIL_CACHE_S):
            return result
    result = check_update(current_version)
    with _update_lock:
        _update_check = (time.monotonic(), result)
    return result


def fetch_changes_cached(current_version: str, latest_version: str,
                         lang: str = "en") -> list[dict]:
    """fetch_changes() mit Zwischenspeicher je (laufende, neueste, Sprache).
    Leere Ergebnisse (Abruf gescheitert) werden nicht gemerkt."""
    key = (current_version, latest_version, lang)
    with _update_lock:
        hit = _update_changes.get(key)
    if hit is not None:
        return hit
    changes = fetch_changes(current_version, latest_version, lang)
    if changes:
        with _update_lock:
            _update_changes[key] = changes
    return changes


_RAW_BASE = f"https://raw.githubusercontent.com/{_UPDATE_REPO}"
_CHANGELOG_MAX_BYTES = 400_000
_CHANGELOG_HEAD = re.compile(r"^## \[(\d+\.\d+\.\d+)\](?:\s*-\s*(\S+))?\s*$")


def fetch_changes(current_version: str, latest_version: str,
                  lang: str = "en") -> list[dict]:
    """Aenderungen aller Versionen ueber current_version bis latest_version aus
    changelog.md des Repositories (neueste zuerst):
    [{"version", "date", "groups": [{"title", "items": [str]}]}].

    Bevorzugt die Datei am Release-Tag (v<latest>), sonst vom Hauptzweig.
    lang "de": zuerst changelog.de.md, sonst (z. B. aeltere Tags ohne diese
    Datei) changelog.md. Alle anderen Sprachen lesen changelog.md (Englisch).
    Leere Liste bei jedem Fehler -- der Hinweis zeigt dann nur den Link."""
    cur = _version_tuple(current_version)
    lat = _version_tuple(latest_version)
    if cur is None or lat is None:
        return []
    text = ""
    names = ("changelog.de.md", "changelog.md") if lang == "de" else ("changelog.md",)
    for ref in (f"v{latest_version}", "main"):
        for name in names:
            req = urllib.request.Request(f"{_RAW_BASE}/{ref}/{name}",
                                         headers={"User-Agent": _USER_AGENT})
            try:
                with urllib.request.urlopen(req, timeout=_TIMEOUT_S) as resp:
                    text = resp.read(_CHANGELOG_MAX_BYTES).decode("utf-8", "replace")
                break
            except (urllib.error.URLError, TimeoutError, OSError):
                continue
        if text:
            break
    out: list[dict] = []
    entry = group = None
    for line in text.splitlines():
        head = _CHANGELOG_HEAD.match(line)
        if head:
            ver = _version_tuple(head.group(1))
            entry = group = None
            if ver is not None and cur < ver <= lat:
                entry = {"version": head.group(1), "date": head.group(2) or "",
                         "groups": []}
                out.append(entry)
            continue
        if entry is None:
            continue
        if line.startswith("## "):
            entry = group = None
        elif line.startswith("### "):
            group = {"title": line[4:].strip(), "items": []}
            entry["groups"].append(group)
        elif line.startswith("- ") and group is not None:
            group["items"].append(line[2:].strip())
        elif line.startswith("  ") and group is not None and group["items"] and line.strip():
            group["items"][-1] += " " + line.strip()
    return out


def _version_tuple(version: str) -> tuple[int, ...] | None:
    parts = str(version or "").strip().split(".")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        return None
    return tuple(int(p) for p in parts)


def search(artist: str, title: str, query: str = "") -> list[dict]:
    """Fragt iTunes und Deezer immer ab (nur Deezer liefert BPM), MusicBrainz
    nur als Rueckfallebene wenn beide leer bleiben.

    'query' ist der manuelle Suchbegriff aus dem Fallback-Feld im Tags-Dialog
    (erscheint, wenn Interpret/Titel nichts finden) -- ersetzt dann in allen
    drei Quellen den sonst aus Interpret+Titel zusammengesetzten Suchbegriff."""
    results: list[dict] = []
    try:
        results += search_itunes(artist, title, query)
    except Exception as exc:                                  # noqa: BLE001
        errlog.quiet("lookup.search", exc)
        pass
    try:
        results += search_deezer(artist, title, query)
    except Exception as exc:                                  # noqa: BLE001
        errlog.quiet("lookup.search", exc)
        pass
    if not results:
        try:
            results += search_musicbrainz(artist, title, query)
        except Exception as exc:                              # noqa: BLE001
            errlog.quiet("lookup.search", exc)
            pass
    return results


# ── Favicons der Shops ───────────────────────────────────────────────────────

_FAVICON_MAX = 200 * 1024
_favicon_failed: dict[str, float] = {}      # Host -> Zeitpunkt des Fehlschlags
_FAVICON_RETRY_S = 6 * 3600


def _favicon_mime(data: bytes) -> str:
    """Bildtyp aus den Kopfbytes ("" = nicht erlaubt, SVG bewusst nie)."""
    if data[:4] == b"\x00\x00\x01\x00":
        return "image/x-icon"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return ""


def _fetch_public(url: str, hops: int = 3) -> bytes | None:
    """Holt url, folgt Weiterleitungen nur auf oeffentliche Hosts (max. hops)."""
    for _ in range(hops + 1):
        try:
            resp = _open_public(url, {"User-Agent": "Mozilla/5.0 TrackTab"}, 6)
            if resp is None:
                return None
            with resp:
                end, data = time.monotonic() + _FETCH_MAX_S, b""
                # Von einer Startseite reicht der Anfang: hier wird gekuerzt statt abgelehnt.
                while len(data) < _FAVICON_MAX and time.monotonic() < end and (chunk := resp.read1(65536)):
                    data += chunk
                return data[:_FAVICON_MAX]
        except urllib.error.HTTPError as exc:
            loc = exc.headers.get("Location") if exc.code in (301, 302, 303, 307, 308) else None
            if not loc:
                return None
            url = urllib.parse.urljoin(url, loc)
        except (OSError, ValueError):
            return None
    return None


def _icon_from_html(host: str) -> str | None:
    """<link rel=icon> der Startseite, falls /favicon.ico fehlt."""
    page = _fetch_public(f"https://{host}/")
    if not page:
        return None
    html = page.decode("utf-8", "replace")
    for m in re.finditer(r"<link\b[^<>]{0,2000}>", html, re.I):
        tag = m.group(0)
        if re.search(r'rel=["\'][^"\']*icon', tag, re.I):
            h = re.search(r'href=["\']([^"\']+)', tag, re.I)
            if h:
                return urllib.parse.urljoin(f"https://{host}/", h.group(1))
    return None


def fetch_favicon(host: str, cache_dir) -> tuple[bytes, str] | None:
    """Favicon zu einem Host: Zwischenspeicher, sonst /favicon.ico, sonst <link rel=icon>."""
    import time
    from pathlib import Path
    host = (host or "").lower()
    if not re.fullmatch(r"[a-z0-9.-]+", host):
        return None
    cache = Path(cache_dir)
    f = cache / f"{host}.ico"
    if f.exists():
        data = f.read_bytes()
        mime = _favicon_mime(data)
        if mime:
            return data, mime
    if time.time() - _favicon_failed.get(host, 0) < _FAVICON_RETRY_S:
        return None
    candidates = [f"https://{host}/favicon.ico"]
    for url in candidates + [None]:
        if url is None:
            url = _icon_from_html(host)
            if not url:
                break
        data = _fetch_public(url)
        if data and _favicon_mime(data):
            try:
                cache.mkdir(parents=True, exist_ok=True)
                f.write_bytes(data)
            except OSError:
                pass
            return data, _favicon_mime(data)
    _favicon_failed[host] = time.time()
    return None
