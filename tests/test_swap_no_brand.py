"""Tests for ditching the brand requirement from /swap and /clip (2026-11-28).

Matt asked to ditch everything brand/owner-related from the swap path after
the brand-upsert fix still 400'd (the published app never sent brand_name,
so the upsert never fired). The server alone now makes swaps work: brand_id
is fully optional in /swap and /clip, resolved by _resolve_swap_brand —
a sent id is used when it names a brand this user owns, anything else
falls back to a per-user "Default" brand row created once on first use.

Why a default row instead of NULL: jobs.brand_id is nullable, but the
worker raises on a missing payload brand_id (swap.py / clipcut.py), the
finished asset is inserted status='active' (CHECK requires brand_id NOT
NULL), and asset_usage / asset_relationships / project_assets all carry
brand_id NOT NULL — and create_project calls _check_brand, which needs
the row to exist. NULL would have meant touching the worker, the schema,
and create_project; the default row keeps the change to server.py's two
handlers, with zero worker/schema/migration changes.

Stdlib unittest only, no DB, no network, no spend. Same fake-cursor style
as test_brand_upsert.py: the fake models the brands table exactly as
db/schema.sql defines it (id uuid PRIMARY KEY, user_id + name NOT NULL,
RLS WITH CHECK user_id = app_user_id()). The tests prove the resolution
decisions at the helper level and, statically, that the /swap and /clip
handler blocks contain no brand 400 and no upsert call, while
/media/fetch and /effects/render are untouched.
Run: python3 -m unittest discover -s tests -v
"""
import re
import sys
import unittest
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import app.step6 as s6
from app.server import _resolve_swap_brand, DEFAULT_SWAP_BRAND_NAME

OWNERSHIP_SQL = "SELECT id FROM brands WHERE id=%s AND user_id=%s"
DEFAULT_SQL = ("SELECT id FROM brands WHERE user_id=%s AND name=%s "
               "ORDER BY created_at ASC LIMIT 1")
INSERT_SQL = "INSERT INTO brands (user_id, name) VALUES (%s, %s) RETURNING id"


class FakeCursor:
    """Ordered brands-table model: rows keep insertion order so the
    earliest 'Default' row wins, like ORDER BY created_at ASC LIMIT 1."""

    def __init__(self, db, log):
        self.db = db  # list of [bid, uid, name]
        self.log = log
        self._row = None

    def execute(self, sql, params=None):
        self.log.append((sql, params))
        s = " ".join(sql.split())
        if s.startswith("SELECT set_config"):
            self._row = None
            return
        if s.startswith(OWNERSHIP_SQL):
            bid, uid = params
            hit = [r for r in self.db if r[0] == bid and r[1] == uid]
            self._row = (hit[0][0],) if hit else None
            return
        if s.startswith(DEFAULT_SQL):
            uid, name = params
            hit = [r for r in self.db if r[1] == uid and r[2] == name]
            self._row = (hit[0][0],) if hit else None
            return
        if s.startswith(INSERT_SQL):
            uid, name = params
            bid = str(uuid.uuid4())
            self.db.append([bid, uid, name])
            self._row = (bid,)
            return
        raise AssertionError(f"unexpected SQL: {sql}")

    def fetchone(self):
        return self._row

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeConn:
    def __init__(self, db=None):
        self.db = db if db is not None else []
        self.log = []
        self.commits = 0
        self.rollbacks = 0

    def cursor(self):
        return FakeCursor(self.db, self.log)

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


class TestResolveSwapBrand(unittest.TestCase):
    def setUp(self):
        self.u1 = str(uuid.uuid4())
        self.u2 = str(uuid.uuid4())
        self.b1 = str(uuid.uuid4())

    def _default_row(self, conn):
        rows = [r for r in conn.db if r[1] == self.u1 and r[2] == "Default"]
        return rows[0] if rows else None

    def test_no_brand_id_creates_default(self):
        conn = FakeConn()
        bid = _resolve_swap_brand(conn, self.u1, None)
        row = self._default_row(conn)
        self.assertIsNotNone(row)
        self.assertEqual(bid, row[0])
        self.assertEqual(conn.commits, 1)
        # No ownership SELECT ran at all — nothing was sent to check.
        self.assertFalse(any(s.startswith(OWNERSHIP_SQL) for s, _ in conn.log))

    def test_empty_brand_id_creates_default(self):
        conn = FakeConn()
        bid = _resolve_swap_brand(conn, self.u1, "")
        self.assertEqual(bid, self._default_row(conn)[0])

    def test_unknown_brand_id_falls_back_to_default(self):
        conn = FakeConn()
        bid = _resolve_swap_brand(conn, self.u1, self.b1)
        self.assertEqual(bid, self._default_row(conn)[0])
        # The unknown id was looked up, then the default was created.
        self.assertTrue(any(s.startswith(OWNERSHIP_SQL) for s, _ in conn.log))
        self.assertTrue(any(s.startswith(INSERT_SQL) for s, _ in conn.log))

    def test_foreign_brand_id_falls_back_to_default(self):
        conn = FakeConn([[self.b1, self.u2, "Other User Brand"]])
        bid = _resolve_swap_brand(conn, self.u1, self.b1)
        self.assertEqual(bid, self._default_row(conn)[0])
        # The other user's row is untouched.
        self.assertIn([self.b1, self.u2, "Other User Brand"], conn.db)

    def test_owned_brand_id_is_used(self):
        conn = FakeConn([[self.b1, self.u1, "Shyftd Ink"]])
        bid = _resolve_swap_brand(conn, self.u1, self.b1)
        self.assertEqual(bid, self.b1)
        # No default row created, no INSERT ran, nothing committed.
        self.assertFalse(any(s.startswith(INSERT_SQL) for s, _ in conn.log))
        self.assertEqual(len(conn.db), 1)
        self.assertEqual(conn.commits, 0)

    def test_default_row_is_reused(self):
        conn = FakeConn()
        first = _resolve_swap_brand(conn, self.u1, None)
        second = _resolve_swap_brand(conn, self.u1, "missing-id")
        self.assertEqual(first, second)
        self.assertEqual(len([r for r in conn.db if r[2] == "Default"]), 1)
        self.assertEqual(len([1 for s, _ in conn.log if s.startswith(INSERT_SQL)]), 1)

    def test_garbage_brand_id_falls_back_to_default(self):
        conn = FakeConn()
        bid = _resolve_swap_brand(conn, self.u1, "not-a-uuid")
        self.assertEqual(bid, self._default_row(conn)[0])

    def test_default_name_is_neutral(self):
        self.assertEqual(DEFAULT_SWAP_BRAND_NAME, "Default")


class TestSwapClipNoBrandWiring(unittest.TestCase):
    """Static check: the /swap and /clip handler blocks contain no brand
    400, no ownership check, and no upsert call — the brand requirement
    is gone from these two handlers — while /media/fetch and
    /effects/render still have theirs."""

    BRAND_400 = "brand not found or not owned by this user"
    REQUIRED_400 = "brand_id is required"
    UPSERT_CALL = "_upsert_brand_on_first_use(conn"
    RESOLVE_CALL = "_resolve_swap_brand(conn, user_id, body.get(\"brand_id\"))"

    def _blocks(self):
        src = (ROOT / "app" / "server.py").read_text()
        anchors = {}
        for path in ("/media/fetch", "/effects/render", "/swap", "/clip", "/assets"):
            anchors[path] = src.index(f'if path == "{path}":')
        ordered = sorted(anchors.items(), key=lambda kv: kv[1])
        blocks = {}
        for i, (path, start) in enumerate(ordered):
            end = ordered[i + 1][1] if i + 1 < len(ordered) else len(src)
            blocks[path] = src[start:end]
        return blocks

    def test_swap_and_clip_have_no_brand_wall(self):
        blocks = self._blocks()
        for path in ("/swap", "/clip"):
            block = blocks[path]
            self.assertNotIn(self.BRAND_400, block, f"{path} still 400s on brand")
            self.assertNotIn(self.REQUIRED_400, block, f"{path} still requires brand_id")
            self.assertNotIn(self.UPSERT_CALL, block, f"{path} still calls the upsert")
            self.assertNotIn(OWNERSHIP_SQL, block, f"{path} still runs the ownership SELECT")
            self.assertIn(self.RESOLVE_CALL, block, f"{path} does not resolve the brand")

    def test_media_fetch_and_effects_still_use_brands(self):
        blocks = self._blocks()
        for path in ("/media/fetch", "/effects/render"):
            block = blocks[path]
            self.assertIn(self.UPSERT_CALL, block, f"{path} lost its upsert call")
            self.assertIn(OWNERSHIP_SQL, block, f"{path} lost its ownership check")
            self.assertIn(self.BRAND_400, block, f"{path} lost its brand 400")


if __name__ == "__main__":
    unittest.main()
