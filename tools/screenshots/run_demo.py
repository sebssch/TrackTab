"""Startet die Demo-Instanz auf Port 8797.  .venv/bin/python tools/screenshots/run_demo.py

Schreibt die Adresse mit Einmal-Kennung (60 s gueltig) nach DEMO/url.txt und bei
jeder Anfrage von shoot.mjs neu (DEMO/url.request).
"""
import os
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import demo_env  # noqa: E402

if __name__ == "__main__":
    demo_env.activate()
    from app import access, cli, rekordbox

    rekordbox._resolve_master_db_path = lambda: demo_env.DEMO / "kein-rekordbox" / "master.db"

    import socket
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", demo_env.PORT)) == 0:
            raise SystemExit(f"Port {demo_env.PORT} ist belegt, Demo nicht gestartet.")

    def hand_out():
        wish, out = demo_env.DEMO / "url.request", demo_env.DEMO / "url.txt"
        while True:
            if wish.exists() or not out.exists():
                wish.unlink(missing_ok=True)
                fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                os.write(fd, access.with_key(f"http://127.0.0.1:{demo_env.PORT}/tracktab.html").encode())
                os.close(fd)
            time.sleep(0.2)

    (demo_env.DEMO / "url.txt").unlink(missing_ok=True)
    threading.Thread(target=hand_out, daemon=True).start()
    sys.argv = ["app", "serve", "--port", str(demo_env.PORT), "--no-open"]
    sys.exit(cli.main())
