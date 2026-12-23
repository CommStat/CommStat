"""Catalog checks use local/synthetic Help only, never station data or Qt."""
import json
from pathlib import Path
import socket
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from help_content import BUNDLE_PATH, HelpCatalog, HelpContentError, plain_text


def fixture():
    return {
        "schema_version": 1, "app_version": "6.2", "help_revision": "test",
        "attribution": "Fixture attribution",
        "topics": [
            {"id": "setup.first", "title": "First", "html": "<p>First step</p>",
             "keywords": [], "prerequisites": [], "related": []},
            {"id": "setup.second", "title": "Second", "html": "<p>Second step</p>",
             "keywords": [], "prerequisites": ["setup.first"], "related": []},
            {"id": "work", "title": "Work", "html": '<p>Use <a href="help:setup.first">First</a>.</p>',
             "keywords": ["task"], "prerequisites": ["setup.second", "setup.first"], "related": []},
        ],
    }


class HelpContentTests(unittest.TestCase):
    def test_real_bundle_required_pilot_topics_and_attribution(self):
        catalog = HelpCatalog.load(expected_app_version="6.2")
        self.assertTrue({"setup.js8-connectors", "setup.js8-connectors.rf-ack",
                         "transmit.status-report", "settings.themes"}.issubset(catalog.by_id))
        self.assertNotIn("David", catalog.attribution)
        self.assertIn("General Public License v3.0", catalog.attribution)
        self.assertNotIn("Claude", catalog.attribution)
        self.assertNotIn("Copyright", catalog.attribution)
        self.assertNotIn("co-authored", catalog.attribution)

    def test_related_links_already_in_body_are_not_repeated(self):
        data = fixture()
        data['topics'][2]['related'] = ['setup.first', 'setup.second']
        topic = HelpCatalog(data).by_id['work']
        self.assertEqual(topic.additional_related, ('setup.second',))
        self.assertEqual(topic.related, ('setup.first', 'setup.second'))

    def test_real_bundle_search_synonyms_reach_expected_topics(self):
        catalog = HelpCatalog.load()
        for query, target in [("StatRep", "transmit.status-report"),
                              ("status report", "transmit.status-report"),
                              ("rig", "setup.js8-connectors"),
                              ("RF Ack", "setup.js8-connectors.rf-ack"),
                              ("automatic reply", "setup.js8-connectors.rf-ack"),
                              ("OTA", "transmit.status-report"),
                              ("OTI", "transmit.status-report")]:
            with self.subTest(query=query):
                matches = catalog.search(query)
                self.assertIn(target, [match.topic.id for match in matches])
                self.assertTrue(all(match.excerpt.strip() for match in matches))

    def test_load_search_and_export_never_access_database_or_network(self):
        with patch.object(sqlite3, "connect", side_effect=AssertionError("station DB opened")), \
             patch.object(socket, "create_connection", side_effect=AssertionError("network opened")), \
             patch.object(socket.socket, "connect", side_effect=AssertionError("network opened")):
            catalog = HelpCatalog.load()
            self.assertTrue(catalog.search("RF Ack"))
            self.assertTrue(catalog.export_topics("transmit.status-report", include_prerequisites=True))

    def test_empty_search_is_contents_order_and_unknown_search_is_empty(self):
        catalog = HelpCatalog(fixture())
        self.assertEqual([m.topic.id for m in catalog.search("  ")], list(catalog.by_id))
        self.assertEqual(catalog.search("nonexistent-unique-phrase"), [])

    def test_search_is_case_insensitive_and_all_words_required(self):
        catalog = HelpCatalog(fixture())
        self.assertEqual([m.topic.id for m in catalog.search("FIRST STEP")], ["setup.first"])
        self.assertEqual(catalog.search("first nonexistent"), [])

    def test_current_topic_export_excludes_dependencies_unless_requested(self):
        catalog = HelpCatalog(fixture())
        self.assertEqual([t.id for t in catalog.export_topics("work")], ["work"])
        self.assertEqual([t.id for t in catalog.export_topics("work", include_prerequisites=True)],
                         ["setup.first", "setup.second", "work"])

    def test_all_topics_export_is_independent_of_search_and_selected_topic(self):
        catalog = HelpCatalog(fixture())
        self.assertEqual([m.topic.id for m in catalog.search("task")], ["work"])
        self.assertEqual([t.id for t in catalog.export_topics("work", all_topics=True)],
                         ["setup.first", "setup.second", "work"])
        self.assertEqual([t.id for t in catalog.export_topics(None, all_topics=True)],
                         ["setup.first", "setup.second", "work"])

    def test_prerequisite_cycles_are_bounded_and_deduplicated(self):
        data = fixture()
        data["topics"][0]["prerequisites"] = ["work"]
        catalog = HelpCatalog(data)
        self.assertEqual([t.id for t in catalog.export_topics("work", include_prerequisites=True)],
                         ["setup.first", "setup.second", "work"])

    def test_unknown_export_topic_is_a_friendly_content_error(self):
        with self.assertRaises(HelpContentError):
            HelpCatalog(fixture()).export_topics("missing")

    def test_missing_internal_links_and_metadata_are_rejected(self):
        for field in ("html", "prerequisites", "related"):
            data = fixture()
            data["topics"][2][field] = ('<a href="help:missing">Missing</a>'
                                         if field == "html" else ["missing"])
            with self.subTest(field=field), self.assertRaises(HelpContentError):
                HelpCatalog(data)

    def test_missing_same_topic_fragment_is_rejected(self):
        data = fixture()
        data["topics"][0]["html"] = '<p><a href="#missing">Missing subsection</a></p>'
        with self.assertRaises(HelpContentError):
            HelpCatalog(data)

    def test_duplicate_and_invalid_ids_are_rejected(self):
        for value in ("setup.first", "../file", "Uppercase", "", 123):
            data = fixture()
            data["topics"][1]["id"] = value
            with self.subTest(value=value), self.assertRaises(HelpContentError):
                HelpCatalog(data)

    def test_missing_corrupt_and_wrong_version_bundle_report_content_errors(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "topics.json"
            with self.assertRaises(HelpContentError):
                HelpCatalog.load(path)
            for content in ("{broken", "null", '[]', '{"schema_version": 99}', "\udcff"):
                path.write_bytes(content.encode("utf-8", errors="surrogatepass"))
                with self.subTest(content=repr(content)), self.assertRaises(HelpContentError):
                    HelpCatalog.load(path)
            path.write_text(json.dumps(fixture()))
            with self.assertRaises(HelpContentError):
                HelpCatalog.load(path, expected_app_version="99.0")

    def test_oversized_bundle_is_rejected_before_parsing(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "topics.json"
            path.write_bytes(b" " * 4_000_001)
            with self.assertRaises(HelpContentError):
                HelpCatalog.load(path)

    def test_active_html_and_resource_loading_are_rejected(self):
        bodies = [
            '<script>alert(1)</script>', '<iframe src="https://example.com"></iframe>',
            '<img src="file:///private/file">', '<img src="https://example.com/pixel">',
            '<link href="https://example.com/style.css">', '<style>body{}</style>',
            '<p onclick="run()">text</p>', '<p style="background:url(file:///secret)">text</p>',
            '<table background="https://example.com/pixel"><tr><td>x</td></tr></table>',
            '<a href="javascript:run()">link</a>', '<a href="file:///private/file">link</a>',
            '<a href="//example.com">link</a>', '<a href="data:text/html,hi">link</a>',
        ]
        for body in bodies:
            data = fixture()
            data["topics"][0]["html"] = body
            with self.subTest(body=body), self.assertRaises(HelpContentError):
                HelpCatalog(data)

    def test_passive_html_and_explicit_web_links_remain_available(self):
        data = fixture()
        data["topics"][0]["html"] = '<p>One &amp; two <b>steps</b>. <a href="https://commstat.app/help.php">Online</a></p>'
        catalog = HelpCatalog(data)
        self.assertEqual(catalog.by_id["setup.first"].text, "One & two steps . Online")
        self.assertEqual(plain_text("<p>One</p><p>Two</p>"), "One Two")

    def test_real_bundle_has_no_images_captions_or_active_resources(self):
        data = json.loads(BUNDLE_PATH.read_text(encoding='utf-8'))
        for topic in data["topics"]:
            with self.subTest(topic=topic["id"]):
                self.assertNotRegex(topic["html"].lower(), r"<(?:img|figure|figcaption|script|iframe|style|link)\b")
        self.assertTrue(HelpCatalog(data).topics)


if __name__ == "__main__":
    unittest.main()
