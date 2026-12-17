import gzip
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from scripts import build, check_sources


class HubTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((build.root / 'data/knowledge.json').read_text())
        self.monitor = {'checked': None, 'sources': {}, 'events': []}

    def test_project_data(self):
        build.validate(self.data, json.loads((build.root / 'data/monitor.json').read_text()))

    def test_tutorials(self):
        for track in self.data['tracks']:
            guide = track['tutorial']
            self.assertEqual(len(guide['plans']), 4)
            self.assertEqual(len({plan['prompt'] for plan in guide['plans'].values()}), 4)
            self.assertGreaterEqual(len(guide['shots']), 3)
        for method in self.data['methods']:
            self.assertIn(method['ref'], self.data['tutorialRefs'])

    def test_invalid_tutorial(self):
        guide = self.data['tracks'][0]['tutorial']
        for changes in [{'slug': 'tech'}, {'slug': self.data['tracks'][1]['tutorial']['slug']},
                        {'refs': ['missing']}, {'plans': {}}, {'shots': []}]:
            with self.subTest(changes=changes), patch.dict(guide, changes), self.assertRaises(ValueError):
                build.validate_tutorials(self.data)
        for changes in [{'clips': -1}, {'takes': True}, {'prompt': ''}, {'steps': []}]:
            with self.subTest(changes=changes), patch.dict(guide['plans']['start'], changes), self.assertRaises(ValueError):
                build.validate_tutorials(self.data)

    def test_track_covers(self):
        for track in self.data['tracks']:
            if 'cover' not in track:
                continue
            with self.subTest(track=track['name']):
                self.assertRegex(track['cover'], r'^[a-z0-9-]+$')
                self.assertTrue(track['coverAlt'].strip())
                image = build.root / 'docs/assets/tracks' / (track['cover'] + '.webp')
                self.assertEqual(image.read_bytes()[8:12], b'WEBP')

    def test_invalid_quote(self):
        model = dict(name='测试', price=1, currency='USD', status='已核价',
                     checked='2026-12-17', provider='测试', res='720p', source='https://example.org/')
        for changes in ({'price': n} for n in (-1, True, float('inf'), None)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.data['models'] = [dict(model, **changes)]
                build.validate(self.data, self.monitor)
        for changes in ({'checked': ''}, {'source': ''}, {'status': '待补充'}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.data['models'] = [dict(model, **changes)]
                build.validate(self.data, self.monitor)

    def test_duplicate_source(self):
        source = {'id': 'test', 'url': 'https://example.org/'}
        self.data['sources'] = [source, source]
        with self.assertRaises(ValueError):
            build.validate(self.data, self.monitor)
        self.data['sources'] = [source, dict(source, id='other', url='https://example.org/page',
                                             monitorUrl=source['url'])]
        with self.assertRaises(ValueError):
            build.validate(self.data, self.monitor)
        self.data['sources'][1]['monitorUrl'] = 'http://example.org/'
        with self.assertRaises(ValueError):
            build.validate(self.data, self.monitor)

    def test_fingerprint(self):
        text = '公开内容 ' * 100
        self.assertEqual(check_sources.fingerprint(text),
                         check_sources.fingerprint(f'<p>{text}</p><script>1</script><style>2</style><template>3</template>'))
        with self.assertRaises(ValueError):
            check_sources.fingerprint('内容过短')
        with self.assertRaises(ValueError):
            check_sources.fingerprint('404错误页 ' + text)

    def test_monitor_url_and_gzip(self):
        src = {'url': 'https://example.org/', 'monitorUrl': 'https://example.org/doc.md'}
        text = '模型文档 ' * 100
        for body in (gzip.compress(text.encode()), b'not gzip'):
            response = io.BytesIO(body)
            response.headers = {'Content-Encoding': 'gzip'}
            with patch('urllib.request.urlopen', return_value=response) as request:
                _, result, error = check_sources.fetch(src)
                self.assertEqual(request.call_args.args[0].full_url, src['monitorUrl'])
            if body == b'not gzip':
                self.assertIsNone(result)
                self.assertTrue(error)
            else:
                self.assertIsNone(error)
                self.assertEqual(result, check_sources.fingerprint(text))

    def test_review_only_current_version(self):
        src = {'id': 'video', 'name': '视频'}
        self.data['sources'] = [src]
        with tempfile.TemporaryDirectory() as tmp, patch.object(check_sources, 'ROOT', Path(tmp)):
            folder = Path(tmp) / 'data'
            folder.mkdir()
            (folder / 'knowledge.json').write_text(json.dumps(self.data))
            state = folder / 'monitor.json'
            self.monitor['sources']['video'] = {'hash': 'v2', 'pending': True, 'status': 'error'}
            self.monitor['events'] = [{'id': 'video'}, {'id': 'other'}]
            state.write_text(json.dumps(self.monitor))
            with self.assertRaises(ValueError):
                check_sources.mark_reviewed('video', 'v2')
            with patch.object(check_sources, 'fetch', return_value=(src, 'v2', None)):
                check_sources.main()
            before = state.read_bytes()
            with self.assertRaises(ValueError):
                check_sources.mark_reviewed('video', 'v1')
            self.assertEqual(state.read_bytes(), before)
            check_sources.mark_reviewed('video', 'v2')
            reviewed = json.loads(state.read_text())
            self.assertFalse(reviewed['sources']['video']['pending'])
            self.assertIn('reviewed', reviewed['events'][0])
            self.assertNotIn('reviewed', reviewed['events'][1])
            with patch.object(check_sources, 'fetch', return_value=(src, 'v3', None)):
                check_sources.main()
            changed = json.loads(state.read_text())
            self.assertTrue(changed['sources']['video']['pending'])
            self.assertNotIn('reviewed', changed['events'][0])
            self.assertIn('reviewed', changed['events'][1])

    def test_monitor_and_build(self):
        src = {'id': 'test', 'name': '测试</script>', 'url': 'https://example.org/'}
        self.data['sources'] = [src]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'data').mkdir()
            (root / 'src').mkdir()
            (root / 'src/template.html').write_text('__PAYLOAD__')
            knowledge = root / 'data/knowledge.json'
            knowledge.write_text(json.dumps(self.data))
            before = knowledge.read_bytes()
            state = root / 'data/monitor.json'
            state.write_text(json.dumps(self.monitor))
            with patch.object(check_sources, 'ROOT', root), patch.object(build, 'root', root):
                for value, status, pending, count in [
                    (None, 'error', False, 0), ('a', 'baseline', False, 0),
                    ('a', 'unchanged', False, 0), ('b', 'changed', True, 1),
                    (None, 'error', True, 1), ('b', 'unchanged', True, 1)
                ]:
                    result = (src, value, None if value else 'timeout')
                    output = io.StringIO()
                    with patch.object(check_sources, 'fetch', return_value=result), redirect_stdout(output):
                        check_sources.main()
                    self.assertEqual('检查失败' in output.getvalue(), status == 'error')
                    monitor = json.loads(state.read_text())
                    row = monitor['sources']['test']
                    self.assertEqual((row['status'], row['pending']), (status, pending))
                    self.assertEqual(len(monitor['events']), count)
                    if pending:
                        self.assertEqual(row['hash'], 'b')
                build.main()
                payload = (root / 'docs/index.html').read_text()
                self.assertNotIn('</script>', payload)
                self.assertEqual(json.loads(payload), {'data': self.data, 'monitor': monitor})
                self.assertEqual(knowledge.read_bytes(), before)
