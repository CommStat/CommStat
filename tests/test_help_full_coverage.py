"""Full-guide routing and extraction regressions, without importing the app.

Real dialog/input behaviour is covered by the settings/transmit integration
fixtures and native harness. These checks cover the source-to-bundle contract.
"""
import ast
from html.parser import HTMLParser
import importlib.util
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]


class Markup(HTMLParser):
    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.links, self.headings, self.blocks, self.images = [], [], [], []
        self.active = []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'a':
            self.links.append(attrs.get('href', ''))
        if tag == 'img':
            self.images.append(attrs.get('src'))
        if tag in {'h1', 'h2', 'h3', 'h4', 'p', 'li'}:
            self.active.append([tag, attrs, []])

    def handle_data(self, data):
        for item in self.active:
            item[2].append(data)

    def handle_endtag(self, tag):
        for index in range(len(self.active) - 1, -1, -1):
            current, attrs, parts = self.active[index]
            if current == tag:
                del self.active[index]
                text = ' '.join(''.join(parts).split())
                if tag.startswith('h'):
                    self.headings.append((tag, attrs.get('id'), text))
                else:
                    self.blocks.append(text)
                break


class FullHelpCoverageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = json.loads((ROOT / 'docs/help/topic_manifest.json').read_text(encoding='utf-8'))
        cls.bundle = json.loads((ROOT / 'docs/help/topics.json').read_text(encoding='utf-8'))
        cls.entries = {item['id']: item for item in cls.manifest['topics']}
        cls.topics = {item['id']: item for item in cls.bundle['topics']}
        cls.source_text = (ROOT / 'docs/user-manual/manual.html').read_text(encoding='utf-8')
        cls.source = Markup(cls.source_text)

    def test_every_numbered_source_chapter_has_a_resolvable_help_destination(self):
        anchors = {anchor for tag, anchor, text in self.source.headings
                   if tag == 'h1' and anchor and re.match(r'\d+\.', text)}
        self.assertEqual(len(anchors), 15, 'Account explicitly for every guide chapter')
        targets = {entry['source_anchor']: entry['id'] for entry in self.entries.values()}
        for anchor in anchors:
            with self.subTest(chapter=anchor):
                self.assertIn(anchor, targets)
                self.assertIn(targets[anchor], self.topics)
        self.assertFalse([href for topic in self.topics.values()
                          for href in Markup(topic['html']).links if href.startswith('#')])

    def test_all_bundled_cross_references_and_precise_tool_links_resolve(self):
        for topic in self.topics.values():
            for href in Markup(topic['html']).links:
                if href.startswith('help:'):
                    with self.subTest(topic=topic['id'], href=href):
                        self.assertIn(href[5:], self.topics)
            self.assertNotIn('(full manual)', topic['html'], topic['id'])
        expected = {'setup.user': 'tools.grid-finder',
                    'transmit.video': 'tools.video-manager',
                    'receive.messages': 'rfi.watcher-reports'}
        for owner, target in expected.items():
            self.assertIn('help:' + target, Markup(self.topics[owner]['html']).links)

    def test_chapter_overviews_link_children_without_repeating_their_instructions(self):
        overviews = [item for item in self.entries.values() if item.get('source_intro_only')]
        self.assertGreaterEqual(len(overviews), 5)
        for entry in overviews:
            overview = Markup(self.topics[entry['id']]['html'])
            self.assertFalse(overview.headings, entry['id'])
            for target in entry['related']:
                with self.subTest(overview=entry['id'], child=target):
                    self.assertIn('help:' + target, overview.links)
                    instructions = {text for text in Markup(self.topics[target]['html']).blocks
                                    if len(text) >= 60}
                    self.assertFalse(instructions.intersection(overview.blocks))

    def test_source_callout_labels_are_semantic_headings_with_their_text(self):
        qrz = self.topics['settings.qrz']['html']
        alert = self.topics['news.feed-alerts']['html']
        self.assertIn('<h4>Note</h4>', qrz)
        self.assertIn('The QRZ password is shown in plain text', qrz)
        self.assertIn('<h4>Feature availability</h4>', alert)
        self.assertIn('Some copies of version 6.2 do not have News Feed Key Words', alert)
        for body in (qrz, alert):
            self.assertNotRegex(body, r'<b>(?:Note|Feature availability)</b><br>')

    def test_first_install_guidance_and_setup_confirmation_are_bundled(self):
        introduction = Markup(self.topics['introduction']['html'])
        for source_block in self.source.blocks:
            if source_block.startswith(('How to read this manual.', 'Menu paths are written like')):
                self.assertIn(source_block, introduction.blocks)
        self.assertIn('help:requirements', introduction.links)
        connectors = self.topics['setup.js8-connectors']['html']
        self.assertIn('Ready to go', connectors)
        self.assertIn('Once User Settings, Groups and at least one JS8 Connector are set', connectors)
        self.assertIn('incoming JS8Call traffic starts appearing', connectors)
        self.assertNotIn('The QRZ password', connectors)
        self.assertNotIn('Ready to go', self.topics['setup.js8-connectors.rf-ack']['html'])

    def test_manual_credit_and_license_link_supplement_existing_software_credits(self):
        support = self.topics['support.about']['html']
        self.assertIn('Copyright © 2026 David Kane (W6MZT).', support)
        self.assertIn('https://www.gnu.org/licenses/', Markup(support).links)
        self.assertIn('Manuel G. Ochoa (N0DDK)', support)
        self.assertIn('N0DDK &amp; N1MAG', support)

    def test_internet_capable_tools_do_not_require_radio_setup(self):
        for key in ('transmit.status-report', 'transmit.group-message',
                    'transmit.alert', 'transmit.incident'):
            with self.subTest(topic=key):
                self.assertNotIn('setup.js8-connectors', self.topics[key]['prerequisites'])
                self.assertIn('setup.js8-connectors', self.topics[key]['related'])
        self.assertIn('for radio', self.topics['setup.js8-connectors']['title'])
        for key in ('transmit.js8-direct', 'transmit.js8-email', 'transmit.js8-sms'):
            with self.subTest(topic=key):
                self.assertIn('setup.js8-connectors', self.topics[key]['prerequisites'])

    def test_news_keyword_and_alert_instructions_have_distinct_boundaries(self):
        keywords = self.topics['settings.news-keywords']['html']
        alerts = self.topics['news.feed-alerts']['html']
        self.assertIn('Only whole words match', keywords)
        self.assertNotIn('When a matching headline arrives', keywords)
        self.assertIn('When a matching headline arrives', alerts)
        self.assertIn('A matching story is shown only once', alerts)
        self.assertNotIn('Pick words or phrases', alerts)
        for body in (keywords, alerts):
            self.assertNotIn('5.7 Manage Watchlists', body)

    def test_one_click_and_video_topics_do_not_leak_neighboring_sections(self):
        presets = self.topics['watchlists.one-click']['html']
        self.assertIn('ready-made lists', presets)
        self.assertIn('internet needed', presets)
        self.assertNotIn('Bulk Add', presets)
        self.assertNotIn('Showing a watchlist', presets)
        share = self.topics['transmit.video']['html']
        manager = self.topics['tools.video-manager']['html']
        self.assertIn('over the internet only', share)
        self.assertNotIn('point-to-point', share)
        self.assertIn('Lists every shared video', manager)
        self.assertNotIn('RFI911', manager)

    def test_print_screenshots_stay_in_source_and_out_of_every_runtime_topic(self):
        self.assertGreater(len(self.source.images), 20)
        for topic in self.topics.values():
            with self.subTest(topic=topic['id']):
                self.assertNotRegex(topic['html'], r'(?i)<(?:img|figure|figcaption)\b')
                self.assertNotRegex(topic['html'], r'(?i)see the screenshot|images/')

    def test_explicit_application_adapter_targets_exist_in_generated_bundle(self):
        found = set()
        positions = {'with_context_help': 2, 'show_context_help': 1,
                     'bind_context_help': 1, 'make_context_help_button': 1}
        for path in ROOT.glob('*.py'):
            if path.name == 'help_center.py':
                continue
            for call in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
                if not isinstance(call, ast.Call):
                    continue
                name = call.func.id if isinstance(call.func, ast.Name) else None
                if name in positions and len(call.args) > positions[name]:
                    # Conditional QRZ/direct-message adapters have two literal destinations.
                    expression = call.args[positions[name]]
                    destinations = ([expression.body, expression.orelse]
                                    if isinstance(expression, ast.IfExp) else [expression])
                    for node in destinations:
                        if isinstance(node, ast.Constant) and isinstance(node.value, str):
                            with self.subTest(module=path.name, target=node.value):
                                self.assertIn(node.value, self.topics)
                            found.add(path.stem)
                if isinstance(call.func, ast.Attribute) and call.func.attr == 'setProperty' \
                        and len(call.args) == 2 and isinstance(call.args[0], ast.Constant) \
                        and call.args[0].value == 'helpTopic' and isinstance(call.args[1], ast.Constant) \
                        and isinstance(call.args[1].value, str):
                    self.assertIn(call.args[1].value, self.topics, path.name)
        self.assertTrue({'alert', 'group_message', 'rfi', 'js8mail', 'js8sms', 'video',
                         'qrz_lookup', 'video_manager', 'news_alerts', 'watchlists',
                         'statrep', 'themes', 'little_gucci'}.issubset(found))

    def test_detailed_transmit_help_remains_available_beside_contextual_help(self):
        for module in ('alert', 'group_message', 'group_incident', 'rfi',
                       'js8_direct_message', 'qrz_lookup'):
            tree = ast.parse((ROOT / (module + '.py')).read_text(encoding='utf-8'))
            calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)]
            with self.subTest(module=module):
                self.assertTrue(any(isinstance(node.func, ast.Name)
                                    and node.func.id == 'show_help_dialog' for node in calls))
                help_assignments = [node.value for node in ast.walk(tree)
                                    if isinstance(node, ast.Assign)
                                    and any(isinstance(target, ast.Name)
                                            and target.id.endswith('HELP_HTML')
                                            for target in node.targets)]
                self.assertTrue(help_assignments)
                # Detailed split-message/QRZ instructions still exist as real
                # prose, rather than a button pointing to an empty replacement.
                self.assertTrue(all(sum(len(part.value) for part in ast.walk(value)
                                        if isinstance(part, ast.Constant)
                                        and isinstance(part.value, str)) > 100
                                    for value in help_assignments))

    @unittest.skipUnless(importlib.util.find_spec('lxml'), 'Builder requires development lxml')
    def test_current_bundle_is_exactly_reproducible_from_manual_and_manifest(self):
        spec = importlib.util.spec_from_file_location('full_coverage_builder', ROOT / 'tools/build_help_topics.py')
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        self.assertEqual(builder.build(), (ROOT / 'docs/help/topics.json').read_text(encoding='utf-8'))

    @unittest.skipUnless(importlib.util.find_spec('lxml'), 'Builder requires development lxml')
    def test_missing_extraction_boundary_fails_instead_of_silently_merging_sections(self):
        spec = importlib.util.spec_from_file_location('boundary_builder', ROOT / 'tools/build_help_topics.py')
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        data = json.loads(json.dumps(self.manifest))
        entry = next(item for item in data['topics'] if item['id'] == 'settings.news-keywords')
        entry['source_end_text'] = 'Missing deliberately synthetic extraction boundary'
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'manifest.json'
            path.write_text(json.dumps(data), encoding='utf-8')
            with patch.object(builder, 'MANIFEST', path):
                with self.assertRaisesRegex(ValueError, 'Missing source end text: settings.news-keywords'):
                    builder.build()


if __name__ == '__main__':
    unittest.main()
