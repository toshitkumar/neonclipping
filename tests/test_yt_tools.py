import unittest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import yt_tools


class YtToolsTests(unittest.TestCase):
    def test_score_hook_returns_verdict_and_formula(self):
        r = yt_tools.score_hook("Stop wasting 5 hours a day on manual edits")
        self.assertIn(r["band"], ("STRONG", "WORKABLE", "WEAK"))
        self.assertGreater(r["verdict"], 0)
        self.assertTrue(r["formula"])
        self.assertIn("tip", r)

    def test_lint_title_flags_duplicate_thumb_words(self):
        r = yt_tools.lint_title("Why 90% of Shorts Fail", thumb="SHORTS FAIL")
        codes = [c for c, _ in r["issues"]]
        self.assertIn("duplicate", codes)

    def test_analyze_deadair_finds_gap_filler_and_repeat(self):
        words = [
            {"start": 0.0, "end": 0.4, "text": "Here"},
            {"start": 0.42, "end": 0.7, "text": "is"},
            {"start": 0.72, "end": 1.0, "text": "why."},
            {"start": 2.2, "end": 2.5, "text": "um."},
            {"start": 2.8, "end": 3.0, "text": "We"},
            {"start": 3.02, "end": 3.2, "text": "start"},
            {"start": 3.22, "end": 3.4, "text": "with"},
            {"start": 3.42, "end": 3.6, "text": "the"},
            {"start": 3.62, "end": 3.8, "text": "first."},
            {"start": 4.1, "end": 4.3, "text": "We"},
            {"start": 4.32, "end": 4.5, "text": "start"},
            {"start": 4.52, "end": 4.7, "text": "with"},
            {"start": 4.72, "end": 4.9, "text": "the"},
            {"start": 4.92, "end": 5.1, "text": "first"},
            {"start": 5.12, "end": 5.4, "text": "step."},
        ]
        res = yt_tools.analyze_deadair(words, floor=0.45)
        kinds = {c["kind"] for c in res["cuts"]}
        self.assertIn("DEAD", kinds)
        self.assertIn("FILLER", kinds)
        self.assertIn("REPEAT", kinds)
        self.assertGreater(res["removed"], 0)

    def test_fastapi_endpoints(self):
        app = FastAPI()
        yt_tools.attach(app)
        with TestClient(app) as client:
            r1 = client.post("/yt/hook-score", json={"text": "Nobody told you these 3 shortcuts exist"})
            self.assertEqual(r1.status_code, 200)
            self.assertIn("verdict", r1.json())

            r2 = client.post("/yt/title-lint", json={"title": "3 Shortcuts Nobody Uses", "thumb": "HIDDEN KEYS"})
            self.assertEqual(r2.status_code, 200)
            self.assertIn("score", r2.json())

            r3 = client.post("/yt/deadair", json={"words": [{"start": 0.0, "end": 0.5, "text": "Hi"}], "floor": 0.45})
            self.assertEqual(r3.status_code, 200)
            self.assertEqual(r3.json()["cuts"], [])


if __name__ == "__main__":
    unittest.main()
