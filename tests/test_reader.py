"""Keep the published reader linked to the correct game and transcript passage."""
from collections import defaultdict
from html import escape
import json
import re
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import build_pages


class ReaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.site = Path(folder.name)
        build_pages.build(cls.site)
        cls.catalog = json.loads((cls.site / 'catalog.json').read_text())
        cls.passages = {p['key']: p for p in json.loads((cls.site / 'passages.json').read_text())}

    def test_second_game_in_the_linked_recording(self):
        video = next(v for v in self.catalog if v['id'] == '-QCM7ZLOu1Q')
        self.assertEqual([(e['name'], e['start']) for e in video['encounters']],
                         [('Jayce', 0), ('Darius', 1164)])
        reader = (self.site / 'transcripts' / (video['id'] + '.html')).read_text()
        self.assertIn('watch?v=-QCM7ZLOu1Q&amp;t=1164s', reader)
        self.assertIn('Game 2 · Darius · Top', reader)

    def test_each_catalog_game_opens_a_passage_inside_that_game(self):
        sources = {s['video_id']: s for s in build_pages.records('sources.jsonl')}
        self.assertCountEqual([v['id'] for v in self.catalog], list(sources))
        for video in self.catalog:
            with self.subTest(video=video['id']):
                source = sources[video['id']]
                reader = (self.site / 'transcripts' / (video['id'] + '.html')).read_text()
                games = video['encounters']
                self.assertEqual([(g['name'], g['start'], g['end']) for g in games],
                                 [(e['name'], e['start'], e['end']) for e in source['encounters']])
                if not games:
                    self.assertEqual(video['title'], source['title'])
                for game in games:
                    self.assertIn(game['name'], video['title'])
                    self.assertNotEqual(game['role'], 'Lane unspecified')
                    passage = self.passages[game['first']]
                    self.assertEqual(passage['id'], video['id'])
                    self.assertGreaterEqual(passage['start'], game['start'])
                    self.assertLessEqual(passage['end'], game['end'] + .001)
                    self.assertIn(f'id="p-{game["first"]}"', reader)

    def test_recordings_without_an_opponent_keep_their_title(self):
        source = {'title': 'Playing the opening wave', 'kind': 'unclassified', 'encounters': []}
        self.assertEqual(build_pages.recording_label(source), source['title'])

    def test_search_index_reaches_every_recording_and_correct_passage(self):
        indexed = defaultdict(set)
        for key, row in self.passages.items():
            indexed[row['id']].add('p-' + key)
        for video in self.catalog:
            with self.subTest(video=video['id']):
                reader = (self.site / 'transcripts' / (video['id'] + '.html')).read_text()
                self.assertTrue(indexed[video['id']])
                self.assertCountEqual(re.findall(r'class="passage" id="([^"]+)"', reader), indexed[video['id']])
                self.assertIn(escape(video['original']), reader)
                self.assertGreater(video['duration'], 0)
                if video['coarse']:
                    self.assertIn('several minutes', reader)
        for row in build_pages.records('visual-captions.jsonl'):
            passage = self.passages['ocr-' + row['frame_sha256']]
            self.assertEqual((passage['id'], passage['text']), (row['video_id'], row['text']))

    def test_glossary_keeps_published_entries_and_all_their_example_links(self):
        source = (build_pages.ROOT / 'GLOSSARY.md').read_text()
        glossary = (self.site / 'glossary.html').read_text()
        terms = re.findall(r'<a id="([\w-]+)"></a>\s+## ', source)
        self.assertCountEqual(re.findall(r'<article id="([^"]+)"', glossary), terms)
        for anchor in re.findall(r'href="#([^"]+)"', glossary):
            self.assertIn(f'id="{anchor}"', glossary)
        references = re.findall(r'\(transcripts/([\w-]+)\.md#p-([a-f0-9]+)\)', source)
        self.assertTrue(references)
        self.assertCountEqual(re.findall(r'href="\./transcripts/([\w-]+)\.html#p-([a-f0-9]+)"', glossary), references)
        for video, key in references:
            self.assertEqual(self.passages[key]['id'], video)
        self.assertIn('does not establish that the interaction works on the current patch', glossary)

    def test_fan_status_is_visible_on_every_entry_page(self):
        for page in [self.site / 'index.html', self.site / 'glossary.html', *self.site.glob('transcripts/*.html')]:
            with self.subTest(page=page.name):
                html = page.read_text()
                self.assertIn('Unofficial RamyAura Archive</title>', html)
                masthead = html.split('<header class="mast">', 1)[1].split('</header>', 1)[0]
                self.assertIn('Unofficial fan project', masthead)

    def test_page_controls_have_unique_ids_and_no_study_navigation(self):
        for filename in ('index.html', 'glossary.html', 'transcripts/-QCM7ZLOu1Q.html'):
            page = (self.site / filename).read_text()
            ids = re.findall(r'\bid="([^"]+)"', page)
            self.assertEqual(len(ids), len(set(ids)))
            self.assertNotIn('study.html', page)
            for local in re.findall(r'(?:src|href)="(\.{1,2}/[^?#"]+)', page):
                self.assertTrue((self.site / filename).parent.joinpath(local).is_file(), local)

    def test_offline_search_contains_the_same_data_without_executable_markup(self):
        self.assertNotIn('</script>', build_pages.compact_json({'title': '</script><script>'}))
        with tempfile.TemporaryDirectory() as directory:
            build_pages.build(Path(directory), offline=True)
            html = (Path(directory) / 'index.html').read_text()
            for name in ('catalog', 'passages'):
                pattern = f'<script type="application/json" id="{name}">(.*?)</script>'
                self.assertNotRegex((self.site / 'index.html').read_text(), pattern)
                self.assertEqual(re.search(pattern, html)[1], (self.site / (name + '.json')).read_text())
