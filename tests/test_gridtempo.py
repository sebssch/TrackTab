"""Tempo eines Beatgrids fuer die Pruefung "BPM gegen Beatgrid" (gridstore.fixed_tempos())."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from app import config, db, gridstore


def beats(*parts, start=0.0):
    """[(Tempo, Schlaege), ...] -> [[ms, Nummer], ...], auf ganze ms gerundet wie Rekordbox."""
    out, t = [], start
    for bpm, count in parts:
        for _ in range(count):
            out.append([round(t), len(out) % 4 + 1])
            t += 60000.0 / bpm
    return out


class FixedTempo(unittest.TestCase):
    def test_steady(self):
        for bpm in (70.0, 98.0, 127.5, 128.0, 174.0):
            self.assertAlmostEqual(gridstore.fixed_tempo(beats((bpm, 600))), bpm, delta=0.02)

    def test_one_odd_place_is_no_change(self):
        grid = beats((128, 300)) + beats((128, 300), start=300 * 468.75 + 230)
        self.assertAlmostEqual(gridstore.fixed_tempo(grid), 128, delta=0.05)

    def test_change_short_or_empty(self):
        for grid in (beats((100, 300), (128, 300)), beats((128, 500), (126, 100)), beats((128, 20)), [], None):
            self.assertIsNone(gridstore.fixed_tempo(grid))


class FixedTempos(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="tracktab-gridtempo-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.conn = db.connect({**config.load(), "db_path": str(self.dir / "t.db")})
        self.addCleanup(self.conn.close)
        gridstore._TEMPO_CACHE.clear()

    def put(self, table, col, path, value, ts=1.0):
        self.conn.execute(f"INSERT OR REPLACE INTO {table} (path, {col}, ts) VALUES (?, ?, ?)",
                          (path, db._pack_json(json.dumps(value)), ts))
        self.conn.commit()

    def got(self, source="fallback"):
        return {p: round(v) for p, v in gridstore.fixed_tempos(self.conn, source).items()}

    def test_order_follows_the_dj_view(self):
        self.put("phrases", "beats", "/a", beats((100, 200)))
        self.put("rb_snapshot", "grid", "/a", beats((120, 200)))
        self.put("phrases", "beats", "/b", beats((100, 200)))
        self.assertEqual(self.got(), {"/a": 120, "/b": 100})
        self.assertEqual(self.got("rekordbox"), {"/a": 120})
        self.assertEqual(self.got("tracktab"), {"/a": 100, "/b": 100})
        self.conn.execute("INSERT INTO dj_track (path, grid, ts) VALUES (?, ?, 1)",
                          ("/a", json.dumps({"beats": beats((90, 200)), "segments": []})))
        for source in ("fallback", "rekordbox", "tracktab"):
            self.assertEqual(self.got(source)["/a"], 90)

    def test_an_edit_with_tempo_change_hides_the_source_below(self):
        self.put("rb_snapshot", "grid", "/a", beats((120, 200)))
        self.conn.execute("INSERT INTO dj_track (path, grid, ts) VALUES (?, ?, 1)",
                          ("/a", json.dumps({"beats": beats((90, 200), (128, 200))})))
        self.assertEqual(self.got(), {})

    def test_known_tempo_change_and_new_state(self):
        self.put("phrases", "beats", "/a", beats((100, 200)))
        self.assertEqual(self.got(), {"/a": 100})
        self.put("phrases", "beats", "/a", beats((110, 200)), ts=2.0)
        self.assertEqual(self.got(), {"/a": 110})
        db.set_grid_tempo(self.conn, "/a", 100, 128, [100, 128], 128)
        self.assertEqual(self.got(), {})


if __name__ == "__main__":
    unittest.main()
