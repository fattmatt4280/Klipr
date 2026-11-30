"""Tests for the brand upsert-on-first-use fix (2026-11-28).

Stdlib unittest only, no DB, no network, no spend. The VPS Postgres is NOT
reachable from here (direct DB connections off, outbound SSH blocked), so
the SQL path is proven against a fake cursor/connection that models the
brands table exactly as db/schema.sql defines it: id uuid PRIMARY KEY,
user_id + name NOT NULL, RLS WITH CHECK (user_id = app_user_id()). The
fake implements INSERT ... ON CONFLICT (id) DO NOTHING (insert only when
the id is absent) and the ownership SELECT the four handlers run. The
tests assert the exact execute order (upsert -> commit -> check), the exact
upsert params, and that a brand id owned by another user still fails the
check. A live-DB proof still needs a run against the VPS Postgres after
deploy — this file documents the mock, it does not pretend to be that.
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
from app.server import _upsert_brand_on_first_use

UPSERT_SQL = "INSERT INTO brands (id, user_id, name) VALUES (%s, %s, %s)"
CHECK_SQL = "SELECT id FROM brands WHERE id=%s AND user_id=%s"


class FakeCursor:
    """Minimal brands-table model: set_config is a no-op, the upsert inserts
    only on a missing id, the ownership SELECT returns a row only for the
    owning user."""

    def __init__(self, db, log):
        self.db = db
        self.log = log
        self._row = None

    def execute(self, sql, params=None):
        self.log.append((sql, params))
        s = " ".join(sql.split())
        if s.startswith("SELECT set_config"):
            self._row = None
            return
        if s.startswith(UPSERT_SQL):
            bid, uid, name = params
            if bid not in self.db:
                self.db[bid] = (uid, name)
            self._row = None
            return
        if s.startswith(CHECK_SQL):
            bid, uid = params
            self._row = (bid,) if self.db.get(bid, (None,))[0] == uid else None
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
        self.db = db if db is not None else {}
        self.log = []
        self.commits = 0
        self.rollbacks = 0

    def cursor(self):
        return FakeCursor(self.db, self.log)

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


def ownership_check(conn, brand_id, user_id):
    """The exact ownership check the four handlers run, verbatim SQL."""
    with conn.cursor() as cur:
        s6.set_user_context(cur, user_id, False)
        cur.execute(CHECK_SQL, (brand_id, user_id))
        return cur.fetchone() is not None


class TestBrandUpsert(unittest.TestCase):
    def setUp(self):
        self.u1 = str(uuid.uuid4())
        self.u2 = str(uuid.uuid4())
        self.b1 = str(uuid.uuid4())

    def test_unknown_brand_upserts_then_passes_check(self):
        conn = FakeConn()
        _upsert_brand_on_first_use(conn, self.b1, self.u1, "Shyftd Ink")
        # Upsert ran first, with the exact SQL + params, and committed
        # before anything else touched the connection.
        inserts = [(s, p) for s, p in conn.log if s.startswith(UPSERT_SQL)]
        self.assertEqual(len(inserts), 1)
        self.assertEqual(inserts[0][1], (self.b1, self.u1, "Shyftd Ink"))
        self.assertEqual(conn.commits, 1)
        # Then the handler's ownership check passes for the same user.
        self.assertTrue(ownership_check(conn, self.b1, self.u1))
        # And the upsert really happened before the check in execute order.
        kinds = ["upsert" if s.startswith(UPSERT_SQL) else
                 "check" if s.startswith(CHECK_SQL) else "ctx"
                 for s, _ in conn.log]
        self.assertLess(kinds.index("upsert"), kinds.index("check"))

    def test_upsert_is_idempotent(self):
        conn = FakeConn()
        _upsert_brand_on_first_use(conn, self.b1, self.u1, "Shyftd Ink")
        _upsert_brand_on_first_use(conn, self.b1, self.u1, "Shyftd Ink")
        self.assertEqual(len(conn.db), 1)
        self.assertEqual(conn.db[self.b1], (self.u1, "Shyftd Ink"))
        self.assertTrue(ownership_check(conn, self.b1, self.u1))

    def test_foreign_brand_still_fails_check(self):
        # Brand id already owned by user2 in the server's table.
        conn = FakeConn({self.b1: (self.u2, "Other User Brand")})
        _upsert_brand_on_first_use(conn, self.b1, self.u1, "Shyftd Ink")
        # ON CONFLICT DO NOTHING left user2's row untouched.
        self.assertEqual(conn.db[self.b1], (self.u2, "Other User Brand"))
        # So user1's ownership check still fails -> handler 400s.
        self.assertFalse(ownership_check(conn, self.b1, self.u1))
        # And user2 still passes, as before.
        self.assertTrue(ownership_check(conn, self.b1, self.u2))

    def test_no_name_means_no_upsert(self):
        for bad_name in (None, "", "   ", 123, ["x"]):
            with self.subTest(brand_name=bad_name):
                conn = FakeConn()
                _upsert_brand_on_first_use(conn, self.b1, self.u1, bad_name)
                self.assertEqual(conn.log, [])
                self.assertEqual(conn.commits, 0)
                self.assertEqual(conn.db, {})
                self.assertFalse(ownership_check(conn, self.b1, self.u1))

    def test_name_is_stripped(self):
        conn = FakeConn()
        _upsert_brand_on_first_use(conn, self.b1, self.u1, "  Shyftd Ink  ")
        self.assertEqual(conn.db[self.b1], (self.u1, "Shyftd Ink"))

    def test_upsert_sql_is_on_conflict_do_nothing(self):
        src = (ROOT / "app" / "server.py").read_text()
        self.assertIn(UPSERT_SQL, src)
        self.assertIn("ON CONFLICT (id) DO NOTHING", src)


class TestHandlerWiring(unittest.TestCase):
    """Static check: each of the two remaining brand-gated handlers
    (/media/fetch, /effects/render) calls the upsert before its ownership
    SELECT, so the fix actually sits in the request path. /swap and /clip
    no longer use the upsert or the check — they resolve via
    _resolve_swap_brand (see test_swap_no_brand.py). The third ownership
    SELECT in server.py is that helper's own lookup, which never 400s."""

    HANDLERS = ("/media/fetch", "/effects/render")

    def test_each_handler_upserts_before_check(self):
        src = (ROOT / "app" / "server.py").read_text()
        call = '_upsert_brand_on_first_use(conn, brand_id, user_id, body.get("brand_name"))'
        calls = [m.start() for m in re.finditer(re.escape(call), src)]
        checks = [m.start() for m in re.finditer(re.escape(CHECK_SQL), src)]
        self.assertEqual(len(calls), 2, "expected one upsert call per remaining handler")
        self.assertEqual(len(checks), 3, "expected two handler checks + one resolver lookup")
        for path in self.HANDLERS:
            anchor = src.index(f'if path == "{path}":')
            nxt = min([src.index(f'if path == "{p}":', anchor + 1)
                       for p in ("/media/fetch", "/effects/render", "/swap", "/clip", "/assets")
                       if p != path
                       and src.find(f'if path == "{p}":', anchor + 1) != -1] or [len(src)])
            block = src[anchor:nxt]
            self.assertIn(call, block, f"{path} handler is missing the upsert call")
            self.assertIn(CHECK_SQL, block, f"{path} handler is missing the check")


if __name__ == "__main__":
    unittest.main()
