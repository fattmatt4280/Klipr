"""Tests for the public legal pages (GET /terms, GET /privacy).

Stdlib unittest only, no DB, no network. The content tests read the
HTML straight from app/legal.py; the route tests drive the real
server handler with a bare instance (no socket) and a captured
_send_html, proving the routes are public — no token required.

Run: python3 -m unittest tests.test_legal -v
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import app.legal as legal
from app.server import H


class LegalContentTests(unittest.TestCase):
    def test_terms_names_the_service_and_operator(self):
        html = legal.terms_html()
        self.assertIn("Dajavue Terms of Service", html)
        self.assertIn("Dream Holdings LLC", html)
        self.assertIn("December 9, 2026", html)

    def test_terms_covers_the_real_rules(self):
        html = legal.terms_html()
        for phrase in (
            "private draft",
            "never publishes a video for you",
            "own, or have the rights to use",
            "labeled as AI-generated",
            "provided as it is",
        ):
            self.assertIn(phrase, html)

    def test_terms_has_no_billing_section(self):
        # Billing is off until Phase 7; the terms must not promise a
        # billing model that does not exist.
        html = legal.terms_html().lower()
        self.assertNotIn("billing", html)
        self.assertNotIn("subscription", html)
        self.assertNotIn("refund", html)

    def test_privacy_covers_what_is_collected_and_shared(self):
        html = legal.privacy_html()
        self.assertIn("Dajavue Privacy Policy", html)
        self.assertIn("Dream Holdings LLC", html)
        for phrase in (
            "access and refresh tokens",
            "only when you choose to send a draft",
            "do not sell your personal information",
            "archive (delete)",
            "not directed at children under 13",
            "do not set cookies",
        ):
            self.assertIn(phrase, html)

    def test_pages_link_to_each_other(self):
        self.assertIn('href="/privacy"', legal.terms_html())
        self.assertIn('href="/terms"', legal.privacy_html())

    def test_no_placeholders_or_lorem(self):
        for html in (legal.terms_html(), legal.privacy_html()):
            self.assertNotIn("lorem", html.lower())
            self.assertNotIn("[", html)
            self.assertNotIn("TODO", html)
            self.assertNotIn("example.com", html)


def _call_route(path):
    """Drive H.do_GET for one path with no socket and no auth header.

    Returns (code, html) captured from _send_html.
    """
    handler = H.__new__(H)
    handler.path = path
    handler.headers = {}
    captured = {}

    def _capture(code, html):
        captured["code"] = code
        captured["html"] = html

    handler._send_html = _capture
    handler.do_GET()
    return captured["code"], captured["html"]


class LegalRouteTests(unittest.TestCase):
    def test_terms_route_is_public_200(self):
        code, html = _call_route("/terms")
        self.assertEqual(code, 200)
        self.assertIn("Dajavue Terms of Service", html)

    def test_privacy_route_is_public_200(self):
        code, html = _call_route("/privacy")
        self.assertEqual(code, 200)
        self.assertIn("Dajavue Privacy Policy", html)

    def test_terms_and_privacy_are_distinct_pages(self):
        _, terms = _call_route("/terms")
        _, privacy = _call_route("/privacy")
        self.assertNotEqual(terms, privacy)
        self.assertIn("Terms of Service", terms)
        self.assertIn("Privacy Policy", privacy)
