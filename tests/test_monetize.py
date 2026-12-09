import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import monetize


class MonetizeSettingsAndLinks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_save_and_apply_monetization_with_utm(self):
        monetize.save(
            self.data,
            {
                'auto_append': True,
                'cta_line': 'Subscribe for more!',
                'sponsor_disclosure': 'Contains affiliate links.',
                'affiliate_links': [
                    {
                        'label': 'Mic',
                        'url': 'https://example.com/mic?ref=1',
                        'utm_source': 'youtube',
                        'utm_campaign': 'shorts',
                    }
                ],
            },
        )
        out = monetize.apply_monetization('Epic clutch!', self.data)
        self.assertIn('Epic clutch!', out)
        self.assertIn('Subscribe for more!', out)
        self.assertIn('Mic: https://example.com/mic?ref=1&utm_source=youtube&utm_campaign=shorts', out)
        self.assertIn('Contains affiliate links.', out)
        # Idempotent if applied again
        out2 = monetize.apply_monetization(out, self.data)
        self.assertEqual(out, out2)

    def test_rejects_invalid_affiliate_url(self):
        with self.assertRaises(ValueError):
            monetize.validate({'affiliate_links': [{'label': 'Bad', 'url': 'ftp://example.com/x'}]})


class AnalyticsSync(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name)
        db_path = self.data / 'jobs.sqlite3'
        with sqlite3.connect(db_path) as db:
            db.execute('CREATE TABLE posts (clip TEXT, platform TEXT, status TEXT, external TEXT)')
            db.execute("INSERT INTO posts VALUES ('clip1', 'youtube', 'published', 'yt123')")
        (self.data / 'clip1.json').write_text(
            json.dumps({'settings': {'features': {'loud': 0.8, 'shout': 0.7, 'words': 0.6}}}),
            encoding='utf-8',
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_sync_youtube_performance_records_once(self):
        import social
        with mock.patch.object(social, 'metrics', return_value={'views': 5000, 'likes': 250, 'comments': 25}):
            res1 = monetize.sync_youtube_performance(self.data)
            self.assertEqual(res1['synced'], 1)
            res2 = monetize.sync_youtube_performance(self.data)
            self.assertEqual(res2['synced'], 0)


class MediaKitProfilesAndAB(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_media_kit_and_html(self):
        kit = monetize.build_media_kit(self.data, channel_name='Toshit Gaming')
        self.assertEqual(kit['channel_name'], 'Toshit Gaming')
        self.assertGreaterEqual(kit['suggested_sponsor_rate_usd']['min'], 50)
        html = monetize.media_kit_html(kit)
        self.assertIn('Toshit Gaming', html)
        self.assertIn('Suggested Sponsor Integration Rate', html)

    def test_channel_profiles_crud(self):
        saved = monetize.save_profile(self.data, 'Tech Shorts', {'layout': 'blur', 'fps': 60})
        self.assertIn('Tech Shorts', saved['profiles'])
        self.assertEqual(monetize.list_profiles(self.data)['Tech Shorts']['fps'], 60)
        deleted = monetize.delete_profile(self.data, 'Tech Shorts')
        self.assertNotIn('Tech Shorts', deleted['profiles'])

    def test_ab_titles_returns_distinct_options(self):
        import cover
        titles = cover.ab_titles('Insane Clutch', 'Watch the final second')
        self.assertEqual(len(titles), 3)
        self.assertEqual(len({t.lower() for t in titles}), 3)

    def test_format_chapters_and_compilation_validation(self):
        ch = monetize.format_chapters([
            {'title': 'Opening Clutch', 'duration': 45.0},
            {'title': 'Final Boss', 'duration': 30.0},
        ])
        self.assertEqual(ch, '0:00 Opening Clutch\n0:45 Final Boss')
        with self.assertRaises(ValueError):
            monetize.build_compilation(self.data, ['onlyone'])


if __name__ == '__main__':
    unittest.main()
