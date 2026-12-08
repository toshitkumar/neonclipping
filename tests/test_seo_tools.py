import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

import seo_tools


class SeoToolsTests(unittest.TestCase):
    def test_catalog_contains_all_five_tools(self):
        names = [t["name"] for t in seo_tools.SEO_TOOLS]
        self.assertEqual(
            names,
            [
                "Google Trends",
                "Ahrefs Free Keyword Generator",
                "Google Keyword Planner",
                "Semrush",
                "AnswerThePublic",
            ],
        )
        urls = {t["id"]: t["url"] for t in seo_tools.SEO_TOOLS}
        self.assertEqual(urls["google_trends"], "https://trends.google.com/trends/")
        self.assertEqual(urls["ahrefs"], "https://ahrefs.com/keyword-generator")
        self.assertEqual(urls["keyword_planner"], "https://ads.google.com/home/tools/keyword-planner/")
        self.assertEqual(urls["semrush"], "https://www.semrush.com/")
        self.assertEqual(urls["answerthepublic"], "https://answerthepublic.com/")

    def test_research_keywords_and_titles_offline_fallback(self):
        res = seo_tools.research_keywords_and_titles(
            seed_text="This is why Cicada 3301 puzzles vanished on the internet",
            hook="Nobody solved the final clue",
            source_title="Cicada 3301 Deep Dive",
            geo="IN",
            use_network=False,
        )
        self.assertTrue(res["seed_keyword"])
        self.assertEqual(len(res["tools_checked"]), 5)
        self.assertGreaterEqual(len(res["titles"]), 3)
        # Titles should be sorted descending by score
        scores = [t["score"] for t in res["titles"]]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertEqual(res["best_title"], res["titles"][0]["title"])

    def test_research_with_mocked_live_sources(self):
        with (
            patch.object(seo_tools, "fetch_youtube_suggest", return_value=["cicada 3301 mystery", "cicada 3301 solved"]),
            patch.object(seo_tools, "fetch_google_suggest", return_value=["why cicada 3301 stopped"]),
            patch.object(seo_tools, "fetch_google_trends_rss", return_value=["Cicada 3301", "AI Agents"]),
        ):
            res = seo_tools.research_keywords_and_titles(
                seed_text="cicada 3301",
                geo="IN",
                use_network=True,
            )
            self.assertIn("cicada 3301 mystery", res["keywords"])
            self.assertIn("Cicada 3301", res["trending_matches"])
            self.assertEqual(len(res["tools_checked"]), 5)
            self.assertIn("geo=IN", res["tools_checked"][0]["check_url"])

    def test_enrich_clip_attaches_seo(self):
        clip = {"title": "Clip 1", "hook": "Wait till the end", "description": "Crazy AI trick"}
        words = [{"start": 0.0, "end": 0.5, "text": "AI"}, {"start": 0.6, "end": 1.0, "text": "automation"}]
        seo = seo_tools.enrich_clip(clip, words=words, source_title="AI Tools 2026", use_network=False)
        self.assertIn("seo", clip)
        self.assertEqual(clip["seo"], seo)
        self.assertTrue(seo["best_title"])

    def test_fastapi_seo_endpoints_and_apply_title(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            clip_id = "abc123def"
            rec_path = data_dir / f"{clip_id}.json"
            rec_path.write_text(json.dumps({"settings": {"title": "Old Title"}, "result": {"status": "done"}}), encoding="utf-8")

            app = FastAPI()
            seo_tools.attach(app, data_dir)

            with TestClient(app) as client:
                r_tools = client.get("/yt/seo-tools")
                self.assertEqual(r_tools.status_code, 200)
                self.assertEqual(len(r_tools.json()["tools"]), 5)

                r_res = client.post(
                    "/yt/seo-research",
                    json={"query": "ai video editing", "geo": "US", "file": clip_id, "use_network": False},
                )
                self.assertEqual(r_res.status_code, 200)
                payload = r_res.json()
                self.assertTrue(payload["titles"])

                best = payload["best_title"]
                r_apply = client.post("/yt/seo-apply-title", json={"file": clip_id, "title": best})
                self.assertEqual(r_apply.status_code, 200)
                self.assertEqual(r_apply.json()["title"], best)

                saved = json.loads(rec_path.read_text(encoding="utf-8"))
                self.assertEqual(saved["settings"]["title"], best)
                self.assertIn("seo", saved["settings"])


if __name__ == "__main__":
    unittest.main()
