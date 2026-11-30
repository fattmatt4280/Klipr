"""Tests for the `voice` field on POST /swap (UGC Swap voice picker).

The app's UGC Swap step lets the user pick a Voicebox voice. The swap
itself keeps the source audio (FLUX Video Edit preserves the audio
track; there is no voice-dub step yet), so the voice changes nothing
about the render — but the pick must be recorded on the job, never
silently dropped. validate_swap_request accepts it, keeps it in the
cleaned payload (which the route enqueues as the job payload), and
rejects garbage; omitting it leaves the payload exactly as before.

Stdlib unittest only, no DB, no network, no spend.
Run: python3 -m unittest discover -s tests -v
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.swap import validate_swap_request


def _base(**over):
    kw = dict(
        kind="character",
        lane="ugc",
        source_url="https://example.com/clip.mp4",
        character="{'name': 'Mila Bennett', 'description': 'heavily tattooed woman'}",
        edit_prompt="Replace the person, keep everything else.",
    )
    kw.update(over)
    return kw


class TestSwapVoice(unittest.TestCase):
    def test_voice_is_kept_in_cleaned_payload(self):
        cleaned = validate_swap_request(**_base(voice="fatt_matt"))
        self.assertEqual(cleaned["voice"], "fatt_matt")
        self.assertEqual(cleaned["kind"], "character")
        self.assertEqual(cleaned["lane"], "ugc")

    def test_voice_omitted_leaves_payload_unchanged(self):
        cleaned = validate_swap_request(**_base())
        self.assertNotIn("voice", cleaned)

    def test_empty_voice_is_rejected(self):
        with self.assertRaises(ValueError):
            validate_swap_request(**_base(voice="   "))

    def test_non_string_voice_is_rejected(self):
        with self.assertRaises(ValueError):
            validate_swap_request(**_base(voice=123))

    def test_overlong_voice_is_rejected(self):
        with self.assertRaises(ValueError):
            validate_swap_request(**_base(voice="x" * 201))

    def test_voice_is_stripped(self):
        cleaned = validate_swap_request(**_base(voice="  mila  "))
        self.assertEqual(cleaned["voice"], "mila")


if __name__ == "__main__":
    unittest.main()
