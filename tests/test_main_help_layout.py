"""Exercise the actual main-window Help entry points with inert station services."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class MainWindowHelpLayoutTests(unittest.TestCase):
    def test_existing_custom_help_matches_production_geometry(self):
        with tempfile.TemporaryDirectory() as folder:
            result = subprocess.run([sys.executable, str(ROOT/'tests/production_help_layout_validation.py'),
                                     '--main-only', '--expected-platform', 'offscreen', '--output', folder],
                                    env=dict(os.environ, QT_QPA_PLATFORM='offscreen'),
                                    capture_output=True, text=True, timeout=70)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            report = json.loads((Path(folder)/'result.json').read_text())
            self.assertTrue(report['passed'])
            self.assertEqual(report['main']['differences'], [])

    def test_actual_main_window_dark_light_contexts_preserve_state(self):
        with tempfile.TemporaryDirectory() as folder:
            result = subprocess.run([sys.executable, str(ROOT/'tests/main_help_layout_validation.py'),
                                     '--expected-platform', 'offscreen', '--output', folder],
                                    env=dict(os.environ, QT_QPA_PLATFORM='offscreen'),
                                    capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            report = json.loads((Path(folder)/'result.json').read_text(encoding='utf-8'))
            self.assertTrue(report['passed'])
            self.assertEqual(report['platform'], 'offscreen')
            self.assertEqual({item['theme'] for item in report['layouts']}, {'light', 'dark'})
            for mode in ('light', 'dark'):
                topics = {item['topic'] for item in report['actions'] if item['theme'] == mode}
                self.assertTrue({'receive.status-report', 'receive.messages', 'contacts.qrz',
                                 'settings.news-keywords', 'modes.online-offgrid',
                                 'map.overlays', 'map.custom-filter', 'receive.views', 'tour.main',
                                 'map.filters', 'news.feed-alerts', 'settings.saving', None} <= topics)
                self.assertEqual(report['state_differences'][mode], {})
                self.assertTrue(any(item['method'] == 'Existing Help button' for item in report['actions'] if item['theme'] == mode))
            self.assertEqual(len(report['menu_captures']), 2)
            for item in report['layouts'] + report['menu_captures']:
                self.assertGreater((Path(folder)/item['screenshot']).stat().st_size, 100)


if __name__ == '__main__':
    unittest.main()
