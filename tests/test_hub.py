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

    def test_fingerprint(self):
        text = '公开内容 ' * 100
        self.assertEqual(check_sources.fingerprint(text),
                         check_sources.fingerprint(f'<p>{text}</p><script>1</script><style>2</style>'))
        with self.assertRaises(ValueError):
            check_sources.fingerprint('内容过短')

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
