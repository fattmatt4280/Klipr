"""Tests for the ACQR server companion: POST /external_posts accepts
acqr_tag and files brandless swap_ugc posts under the Default brand
(2026-11-30).

The merged Lovable branch feature/acqr-posting-loop sends
{render_id, platform, platform_post_id, cta_keyword, acqr_tag,
source: "swap_ugc"} from the swap post card, but record_external_post
used to require a brand, an existing render for that user/brand, and
dropped acqr_tag entirely. Now: a swap_ugc post with no brand_id is
filed under the caller's per-user "Default" brand (created once if
missing, same as /swap via server._resolve_swap_brand), the render
check is user-only in that case, and acqr_tag is stored verbatim on
the row. Every other source is unchanged: brand still required, render
must belong to the caller, cta_keyword still non-empty and unique per
brand.

Stdlib unittest only, no DB, no network, no spend. Same fake-cursor
style as test_swap_no_brand.py: the fake models the brands, renders
and external_posts tables exactly as db/schema.sql defines them
(external_posts.acqr_tag text, added live via Supabase migration
20261128160107, is in db/schema.sql now).
Run: python3 -m unittest discover -s tests -v
"""
import sys
import unittest
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import app.step6 as s6

TAG = "acqr=ugc-double-stuffed-mock-fattmatt444"

BRAND_CHECK_SQL = "SELECT id FROM brands WHERE id=%s AND user_id=%s"
DEFAULT_SQL = ("SELECT id FROM brands WHERE user_id=%s AND name=%s "
               "ORDER BY created_at ASC LIMIT 1")
BRAND_INSERT_SQL = "INSERT INTO brands (user_id, name) VALUES (%s, %s) RETURNING id"
RENDER_USER_SQL = "SELECT id FROM renders WHERE id=%s AND user_id=%s"
RENDER_BRAND_SQL = "SELECT id FROM renders WHERE id=%s AND user_id=%s AND brand_id=%s"
POST_INSERT_SQL = ("INSERT INTO external_posts (user_id, brand_id, render_id, platform, "
                   "platform_post_id, cta_keyword, posted_by, acqr_tag, ads_only, flip) "
                   "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id")


class FakeCursor:
    """Models brands / renders / external_posts. Rows keep insertion
    order so the earliest 'Default' row wins, like ORDER BY created_at
    ASC LIMIT 1."""

    def __init__(self, conn):
        self.conn = conn
        self._row = None

    def execute(self, sql, params=None):
        s = " ".join(sql.split())
        if s.startswith("SELECT set_config"):
            self._row = None
            return
        if s == BRAND_CHECK_SQL:
            bid, uid = params
            hit = [r for r in self.conn.brands if r[0] == bid and r[1] == uid]
            self._row = (hit[0][0],) if hit else None
            return
        if s == DEFAULT_SQL:
            uid, name = params
            hit = [r for r in self.conn.brands if r[1] == uid and r[2] == name]
            self._row = (hit[0][0],) if hit else None
            return
        if s == BRAND_INSERT_SQL:
            uid, name = params
            bid = str(uuid.uuid4())
            self.conn.brands.append([bid, uid, name])
            self._row = (bid,)
            return
        if s == RENDER_USER_SQL:
            rid, uid = params
            hit = [r for r in self.conn.renders if r[0] == rid and r[1] == uid]
            self._row = (hit[0][0],) if hit else None
            return
        if s == RENDER_BRAND_SQL:
            rid, uid, bid = params
            hit = [r for r in self.conn.renders
                   if r[0] == rid and r[1] == uid and r[2] == bid]
            self._row = (hit[0][0],) if hit else None
            return
        if s == POST_INSERT_SQL:
            uid, bid, rid, platform, ppid, kw, by, tag, ads_only, flip = params
            if any(p[2] == bid and p[6] == kw for p in self.conn.posts):
                raise Exception('duplicate key value violates unique constraint '
                                '"external_posts_brand_id_cta_keyword_key"')
            pid = str(uuid.uuid4())
            self.conn.posts.append([pid, uid, bid, rid, platform, ppid, kw, by, tag, ads_only, flip])
            self._row = (pid,)
            return
        raise AssertionError(f"unexpected SQL: {sql}")

    def fetchone(self):
        return self._row

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeConn:
    def __init__(self, brands=None, renders=None):
        self.brands = brands if brands is not None else []
        self.renders = renders if renders is not None else []
        self.posts = []
        self.commits = 0
        self.rollbacks = 0

    def cursor(self):
        return FakeCursor(self)

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


class TestExternalPostAcqr(unittest.TestCase):
    def setUp(self):
        self.u1 = str(uuid.uuid4())
        self.u2 = str(uuid.uuid4())
        self.b1 = str(uuid.uuid4())  # u1's owned brand
        self.r1 = str(uuid.uuid4())  # u1's render, filed under b1
        self.r2 = str(uuid.uuid4())  # u2's render
        self.conn = FakeConn(
            brands=[[self.b1, self.u1, "Shyftd Ink"]],
            renders=[[self.r1, self.u1, self.b1],
                     [self.r2, self.u2, str(uuid.uuid4())]])

    def _default_row(self, uid=None):
        rows = [r for r in self.conn.brands
                if r[1] == (uid or self.u1) and r[2] == "Default"]
        return rows[0] if rows else None

    def test_swap_ugc_no_brand_stores_tag_under_default(self):
        out = s6.record_external_post(
            self.conn, self.u1, None, self.r1, "tiktok", "post-1",
            "ACQR-TEST-1", acqr_tag=TAG, source="swap_ugc")
        self.assertEqual(len(self.conn.posts), 1)
        post = self.conn.posts[0]
        self.assertEqual(post[8], TAG)  # acqr_tag round-trips verbatim
        default = self._default_row()
        self.assertIsNotNone(default, "Default brand row was not created")
        self.assertEqual(post[2], default[0])  # filed under Default, not b1
        self.assertNotEqual(post[2], self.b1)
        self.assertEqual(out["brand_id"], default[0])
        self.assertEqual(out["acqr_tag"], TAG)
        # Default row created once, exactly one commit.
        self.assertEqual(len([r for r in self.conn.brands if r[2] == "Default"]), 1)
        self.assertEqual(self.conn.commits, 1)

    def test_swap_ugc_second_post_reuses_default(self):
        s6.record_external_post(self.conn, self.u1, None, self.r1, "tiktok",
                                "post-1", "ACQR-TEST-1", acqr_tag=TAG,
                                source="swap_ugc")
        s6.record_external_post(self.conn, self.u1, None, self.r1, "tiktok",
                                "post-2", "ACQR-TEST-2", acqr_tag=TAG,
                                source="swap_ugc")
        self.assertEqual(len([r for r in self.conn.brands if r[2] == "Default"]), 1)
        self.assertEqual(len(self.conn.posts), 2)
        self.assertEqual(self.conn.posts[0][2], self.conn.posts[1][2])

    def test_swap_ugc_foreign_render_fails(self):
        with self.assertRaisesRegex(ValueError, "render not found"):
            s6.record_external_post(self.conn, self.u1, None, self.r2, "tiktok",
                                    "post-1", "ACQR-TEST-1", acqr_tag=TAG,
                                    source="swap_ugc")
        self.assertEqual(self.conn.posts, [])

    def test_non_swap_source_without_brand_still_fails(self):
        for source in (None, "manual", "auto"):
            with self.assertRaisesRegex(ValueError, "brand not found"):
                s6.record_external_post(self.conn, self.u1, None, self.r1,
                                        "tiktok", "post-1", "ACQR-TEST-1",
                                        acqr_tag=TAG, source=source)
        self.assertEqual(self.conn.posts, [])

    def test_non_swap_source_with_owned_brand_still_works(self):
        out = s6.record_external_post(self.conn, self.u1, self.b1, self.r1,
                                      "tiktok", "post-1", "ACQR-TEST-1",
                                      acqr_tag=TAG)
        self.assertEqual(self.conn.posts[0][2], self.b1)
        self.assertEqual(self.conn.posts[0][8], TAG)
        self.assertIsNone(self._default_row(), "no Default row should be created")
        self.assertEqual(out["brand_id"], self.b1)

    def test_swap_ugc_with_owned_brand_uses_it(self):
        s6.record_external_post(self.conn, self.u1, self.b1, self.r1, "tiktok",
                                "post-1", "ACQR-TEST-1", acqr_tag=TAG,
                                source="swap_ugc")
        self.assertEqual(self.conn.posts[0][2], self.b1)
        self.assertIsNone(self._default_row())

    def test_no_tag_stores_null(self):
        out = s6.record_external_post(self.conn, self.u1, None, self.r1,
                                      "tiktok", "post-1", "ACQR-TEST-1",
                                      source="swap_ugc")
        self.assertIsNone(self.conn.posts[0][8])
        self.assertIsNone(out["acqr_tag"])

    def test_tag_too_long_fails(self):
        with self.assertRaisesRegex(ValueError, "acqr_tag must be <="):
            s6.record_external_post(self.conn, self.u1, None, self.r1, "tiktok",
                                    "post-1", "ACQR-TEST-1",
                                    acqr_tag="x" * 201, source="swap_ugc")
        self.assertEqual(self.conn.posts, [])

    def test_tag_non_string_fails(self):
        with self.assertRaisesRegex(ValueError, "acqr_tag must be a string"):
            s6.record_external_post(self.conn, self.u1, None, self.r1, "tiktok",
                                    "post-1", "ACQR-TEST-1",
                                    acqr_tag=123, source="swap_ugc")

    def test_duplicate_cta_keyword_same_brand_still_fails(self):
        s6.record_external_post(self.conn, self.u1, None, self.r1, "tiktok",
                                "post-1", "SAME-KEY", acqr_tag=TAG,
                                source="swap_ugc")
        with self.assertRaisesRegex(ValueError, "external_post failed"):
            s6.record_external_post(self.conn, self.u1, None, self.r1, "tiktok",
                                    "post-2", "SAME-KEY", acqr_tag=TAG,
                                    source="swap_ugc")
        self.assertEqual(len(self.conn.posts), 1)


class TestExternalPostRouteWiring(unittest.TestCase):
    """Static check: the POST /external_posts handler passes the new
    fields through (no brand KeyError on a missing brand_id) and the
    GET list selects acqr_tag."""

    def _src(self):
        return (ROOT / "app" / "server.py").read_text()

    def test_post_handler_passes_acqr_tag_and_source(self):
        src = self._src()
        block = src[src.index("record_external_post(conn"):]
        block = block[:block.index("return self._send(201, out)")]
        self.assertIn('acqr_tag=body.get("acqr_tag")', block)
        self.assertIn('source=body.get("source")', block)
        self.assertIn('body.get("brand_id")', block)
        self.assertNotIn('body["brand_id"]', block)

    def test_get_list_selects_acqr_tag(self):
        src = self._src()
        self.assertIn("posted_by, acqr_tag FROM external_posts", src)
        self.assertIn('"acqr_tag": r[8]', src)


if __name__ == "__main__":
    unittest.main()
