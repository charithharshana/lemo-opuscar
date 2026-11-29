import contextlib
import http.client
import http.server
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import composer_api
import serve


class _VoiceMockHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urllib.parse.urlsplit(self.path)
        self.server.requests.append((self.path, self.headers.get('xi-api-key')))
        query = urllib.parse.parse_qs(parsed.query)
        try:
            page = int(query.get('page', ['1'])[0])
        except (TypeError, ValueError):
            page = -1
        spec = self.server.pages.get(page)
        if spec is None:
            status, body = 404, b'{"error":"missing"}'
        elif isinstance(spec, tuple):
            status, body = spec
            if isinstance(body, (dict, list)):
                body = json.dumps(body).encode('utf-8')
            elif isinstance(body, str):
                body = body.encode('utf-8')
        else:
            status, body = 200, json.dumps(spec).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class _VoiceMockServer(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self):
        super().__init__(('127.0.0.1', 0), _VoiceMockHandler)
        self.pages = {}
        self.requests = []


def _start_voice(pages):
    server = _VoiceMockServer()
    server.pages = dict(pages)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def _stop_voice(server, thread):
    server.shutdown()
    server.server_close()
    thread.join(5)


def _json_body(body):
    return json.loads(body.decode('utf-8'))


_DEFAULT_TOKEN = object()


class FilenameProjectTest(unittest.TestCase):
    def test_upload_limit_is_one_hundred_mib(self):
        self.assertEqual(composer_api.UPLOAD_LIMIT, 100 * 1024 * 1024)

    def test_windows_names_are_sanitized(self):
        cases = {
            'CON.txt': '_CON.txt',
            '..\\..\\evil.txt': 'evil.txt',
            'a<b>c:d"e|f?g*h.txt': 'a_b_c_d_e_f_g_h.txt',
            'name. ': 'name',
            '..': '',
            '': '',
            '.hidden': '_.hidden',
            '\x00abc': '_abc',
            'report\x00\x1f.txt': 'report__.txt',
            'a\u202eb.txt': 'a_b.txt',
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(composer_api.sanitize_filename(raw), expected)

    def test_long_filename_fits_a_windows_component(self):
        name = composer_api.sanitize_filename('a' * 400 + '.txt')
        self.assertTrue(name.endswith('.txt'))
        self.assertLessEqual(len(name.encode('utf-8')), composer_api.FILENAME_BYTES)

    def test_plain_paths_become_basenames(self):
        self.assertEqual(composer_api.sanitize_filename('C:\\Windows\\win.ini'), 'win.ini')

    def test_project_names(self):
        for value in ('tides', 'brief-20261129-112900', 'my.film_1'):
            self.assertEqual(composer_api.validate_project(value), value)
        for value in ('../escape', '_site', 'Film', 'con', 'name.', 'x' * 65, ''):
            with self.subTest(value=value):
                with self.assertRaises(composer_api.AttachmentError):
                    composer_api.validate_project(value)

    def test_query_parser(self):
        self.assertEqual(
            composer_api.parse_attachment_query('project=film&filename=a%20b.txt'),
            ('film', 'a b.txt'),
        )
        for query in ('project=film', 'filename=a.txt', 'project=a&project=b&filename=x', 'project=%FF&filename=x'):
            with self.subTest(query=query):
                with self.assertRaises(composer_api.AttachmentError):
                    composer_api.parse_attachment_query(query)

    def test_loopback_binds(self):
        for value in ('127.0.0.1', 'localhost', '::1', '[::1]'):
            self.assertTrue(composer_api.is_loopback_bind(value))
        for value in ('0.0.0.0', '192.168.1.5', 'example.com', ''):
            self.assertFalse(composer_api.is_loopback_bind(value))

    def test_host_and_origin_rules(self):
        self.assertTrue(composer_api.host_header_allowed('127.0.0.1:8000', 8000))
        self.assertTrue(composer_api.host_header_allowed('localhost:8000', 8000))
        self.assertTrue(composer_api.host_header_allowed('[::1]:8000', 8000))
        self.assertTrue(composer_api.host_header_allowed('127.0.0.1', 80))
        self.assertFalse(composer_api.host_header_allowed('127.0.0.1', 8000))
        self.assertFalse(composer_api.host_header_allowed('evil.example:8000', 8000))
        self.assertTrue(
            composer_api.origin_allowed('http://127.0.0.1:8000', '127.0.0.1:8000', 8000)
        )
        self.assertTrue(
            composer_api.origin_allowed('http://localhost:8000', 'localhost:8000', 8000)
        )
        self.assertFalse(
            composer_api.origin_allowed('http://localhost:8000', '127.0.0.1:8000', 8000)
        )
        self.assertFalse(
            composer_api.origin_allowed('https://127.0.0.1:8000', '127.0.0.1:8000', 8000)
        )
        self.assertFalse(
            composer_api.origin_allowed('http://127.0.0.1:8000/', '127.0.0.1:8000', 8000)
        )
        self.assertFalse(
            composer_api.origin_allowed('http://evil.example:8000', '127.0.0.1:8000', 8000)
        )


class RepoRootTest(unittest.TestCase):
    def api_from(self, fake_file):
        with mock.patch.object(composer_api, '__file__', str(fake_file)):
            return composer_api.ComposerAPI(token_provider=lambda: '')

    def test_standalone_styleboard_uses_the_clone_root(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp) / 'film-project'
            styleboard = project / 'styleboard'
            styleboard.mkdir(parents=True)
            (project / '.git').mkdir()
            fake_file = styleboard / 'composer_api.py'
            fake_file.write_text('', encoding='utf-8')
            api = self.api_from(fake_file)
            self.assertEqual(api.repo_root, project.resolve())
            self.assertEqual(api.upload_root.resolve(), (project / 'videos').resolve())

    def test_workspace_skill_marker_wins_over_a_submodule_git_file(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp) / 'yt_hub'
            module = project / 'modules' / 'lemo-opuscar'
            styleboard = module / 'styleboard'
            styleboard.mkdir(parents=True)
            marker = project / '.kilo' / 'skills' / 'video-production' / 'scripts' / 'env_loader.py'
            marker.parent.mkdir(parents=True)
            marker.write_text('', encoding='utf-8')
            (module / '.git').write_text('gitdir: elsewhere', encoding='utf-8')
            fake_file = styleboard / 'composer_api.py'
            fake_file.write_text('', encoding='utf-8')
            api = self.api_from(fake_file)
            self.assertEqual(api.repo_root, project.resolve())
            self.assertEqual(api.upload_root.resolve(), (project / 'videos').resolve())

    def test_workspace_git_and_modules_markers_find_the_workspace_root(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp) / 'yt_hub'
            module = project / 'modules' / 'lemo-opuscar'
            styleboard = module / 'styleboard'
            styleboard.mkdir(parents=True)
            (project / '.git').mkdir()
            (module / '.git').write_text('gitdir: elsewhere', encoding='utf-8')
            fake_file = styleboard / 'composer_api.py'
            fake_file.write_text('', encoding='utf-8')
            api = self.api_from(fake_file)
            self.assertEqual(api.repo_root, project.resolve())

    def test_without_a_marker_the_styleboard_parent_is_the_root(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp) / 'standalone'
            styleboard = project / 'styleboard'
            styleboard.mkdir(parents=True)
            fake_file = styleboard / 'composer_api.py'
            fake_file.write_text('', encoding='utf-8')
            api = self.api_from(fake_file)
            self.assertEqual(api.repo_root, project.resolve())
            self.assertEqual(api.upload_root.resolve(), (project / 'videos').resolve())


class ServeLauncherTest(unittest.TestCase):
    def test_console_print_survives_a_cp1252_console(self):
        raw = io.BytesIO()
        stream = io.TextIOWrapper(raw, encoding='cp1252', errors='strict')
        try:
            with contextlib.redirect_stdout(stream):
                serve.console_print('route \u2190')
                serve.console_print('route ->')
                stream.flush()
            output = raw.getvalue().decode('cp1252')
        finally:
            stream.close()
        self.assertIn('\\u2190', output)
        self.assertIn('route ->', output)

    def test_open_browser_runs_after_the_server_is_bound(self):
        events = []

        class FakeServer:
            server_address = ('127.0.0.1', 8123)
            composer_api = object()

            def serve_forever(self):
                events.append('serve_forever')

        server = FakeServer()

        def bind(**kwargs):
            events.append('bind')
            return server

        with tempfile.TemporaryDirectory() as temp:
            site = Path(temp)
            (site / 'index.html').write_text('index', encoding='utf-8')
            with mock.patch.object(serve, 'make_server', side_effect=bind), \
                    mock.patch.object(serve.webbrowser, 'open', side_effect=lambda url: events.append(('open', url))), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(
                    serve.main(['8000', '--dir', str(site), '--bind', '127.0.0.1', '--open-browser']),
                    0,
                )
        self.assertEqual(
            events,
            ['bind', ('open', 'http://127.0.0.1:8123/compose/'), 'serve_forever'],
        )

    def test_browser_url_uses_the_port_the_server_bound(self):
        with tempfile.TemporaryDirectory() as temp:
            site = Path(temp)
            (site / 'index.html').write_text('index', encoding='utf-8')
            server = serve.make_server(port=0, directory=site, bind='127.0.0.1', enable_composer=False)
            try:
                with mock.patch.object(serve.webbrowser, 'open') as opened:
                    self.assertTrue(serve.open_preview(server, '127.0.0.1'))
                opened.assert_called_once_with(
                    f'http://127.0.0.1:{server.server_address[1]}/compose/'
                )
            finally:
                server.server_close()


class CatalogTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.voice, self.voice_thread = _start_voice({})
        self.addCleanup(_stop_voice, self.voice, self.voice_thread)
        self.base = f"http://127.0.0.1:{self.voice.server_address[1]}"
        self.root = Path(self.temp.name)

    def api(self, **kwargs):
        options = {
            'repo_root': self.root,
            'token_provider': lambda: 'fake-token',
            'ai33_base_url': self.base,
            'voice_cache_ttl': 0,
        }
        options.update(kwargs)
        return composer_api.ComposerAPI(**options)

    def test_image_models_are_the_five_documented_allowlist(self):
        payload = composer_api.ComposerAPI(
            repo_root=self.root,
            token_provider=lambda: '',
            voice_cache_ttl=0,
        ).catalog_payload()
        self.assertEqual(
            [model['id'] for model in payload['imageModels']],
            [
                'gpt-image-2.5',
                'gpt-image-2.5-flare',
                'gpt-image-2.5-sunburst',
                'gpt-image-2.6-flare',
                'gpt-image-2.6-sunburst',
            ],
        )
        self.assertEqual(payload['voices'], [])
        self.assertIn('AI33_API', payload['errors']['voices'])

    def test_all_pages_are_combined_and_deduplicated(self):
        self.voice.pages.update(
            {
                1: {
                    'data': [
                        {'voice_id': 'clone_1', 'name': 'Alpha'},
                        {'id': 'clone_2', 'name': 'Beta'},
                    ],
                    'total': 4,
                    'has_more': True,
                },
                2: {
                    'voices': [
                        {'voice_id': 'clone_2', 'name': 'Beta'},
                        {'voice_id': 'clone_3', 'name': 'Gamma'},
                    ],
                    'total': 4,
                    'has_more': True,
                },
                3: {
                    'items': [{'voice_id': 'clone_4', 'name': 'Delta'}],
                    'total': 4,
                    'has_more': False,
                },
            }
        )
        payload = self.api().catalog_payload()
        self.assertEqual([voice['id'] for voice in payload['voices']], ['clone_1', 'clone_2', 'clone_3', 'clone_4'])
        self.assertEqual(len(payload['imageModels']), 5)
        self.assertNotIn('errors', payload)
        self.assertEqual(len(self.voice.requests), 3)
        for path, token in self.voice.requests:
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(path).query)
            self.assertEqual(query['provider'], ['clone'])
            self.assertEqual(query['page_size'], ['100'])
            self.assertEqual(token, 'fake-token')
        self.assertNotIn('fake-token', json.dumps(payload))

    def test_total_continues_when_has_more_is_absent(self):
        self.voice.pages.update(
            {
                1: {
                    'data': [{'voice_id': f'clone_{index}', 'name': f'Voice {index}'} for index in range(100)],
                    'total': 101,
                },
                2: {'data': [{'voice_id': 'clone_100', 'name': 'Voice 100'}], 'total': 101},
            }
        )
        payload = self.api().catalog_payload()
        self.assertEqual(len(payload['voices']), 101)
        self.assertEqual(len(self.voice.requests), 2)

    def test_cache_is_used_and_expires(self):
        self.voice.pages[1] = {
            'data': [{'voice_id': 'clone_1', 'name': 'Alpha'}],
            'has_more': False,
        }
        now = [100.0]
        api = self.api(voice_cache_ttl=10, clock=lambda: now[0])
        first = api.catalog_payload()
        second = api.catalog_payload()
        self.assertEqual(first, second)
        self.assertEqual(len(self.voice.requests), 1)
        now[0] = 111.0
        api.catalog_payload()
        self.assertEqual(len(self.voice.requests), 2)

    def test_auth_error_is_safe(self):
        self.voice.pages[1] = (401, b'{"error":"rejected fake-token"}')
        payload = self.api().catalog_payload()
        self.assertEqual(payload['voices'], [])
        self.assertIn('rejected', payload['errors']['voices'])
        self.assertNotIn('fake-token', json.dumps(payload))
        self.assertNotIn('error', payload['errors']['voices'])

    def test_malformed_json_is_safe(self):
        self.voice.pages[1] = (200, b'{"data": [')
        payload = self.api().catalog_payload()
        self.assertEqual(payload['voices'], [])
        self.assertIn('invalid JSON', payload['errors']['voices'])

    def test_unrecognized_shape_is_reported(self):
        self.voice.pages[1] = {'data': {}}
        payload = self.api().catalog_payload()
        self.assertEqual(payload['voices'], [])
        self.assertIn('unrecognized', payload['errors']['voices'])

    def test_voice_ids_and_names_are_validated(self):
        self.voice.pages[1] = {
            'data': [
                {'voice_id': 'clone_good', 'name': 'Good Voice'},
                {'voice_id': 'evil_1', 'name': 'Wrong Provider'},
                {'voice_id': 'clone_bidi', 'name': 'Bad \u202eName'},
                {'voice_id': 'clone_control', 'name': 'Bad\x00Name'},
            ],
            'has_more': False,
        }
        payload = self.api().catalog_payload()
        self.assertEqual(payload['voices'], [{'id': 'clone_good', 'name': 'Good Voice'}])

    def test_empty_page_with_more_is_incomplete(self):
        self.voice.pages[1] = {'data': [], 'has_more': True}
        payload = self.api().catalog_payload()
        self.assertEqual(payload['voices'], [])
        self.assertIn('incomplete', payload['errors']['voices'])

    def test_page_limit_stops_instead_of_looping(self):
        self.voice.pages.update(
            {
                1: {'data': [{'voice_id': 'clone_1', 'name': 'A'}], 'has_more': True},
                2: {'data': [{'voice_id': 'clone_2', 'name': 'B'}], 'has_more': True},
                3: {'data': [{'voice_id': 'clone_3', 'name': 'C'}], 'has_more': True},
            }
        )
        payload = self.api(voice_page_limit=2).catalog_payload()
        self.assertEqual(payload['voices'], [])
        self.assertIn('page limit', payload['errors']['voices'])
        self.assertEqual(len(self.voice.requests), 2)


class AttachmentStorageTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.uploads = self.root / 'videos'
        self.api = composer_api.ComposerAPI(
            repo_root=self.root,
            upload_root=self.uploads,
            token_provider=lambda: 'fake-token',
        )

    def save(self, project='film', filename='clip.txt', body=b'hello', length=None):
        return self.api.save_attachment(
            project,
            filename,
            io.BytesIO(body),
            len(body) if length is None else length,
        )

    def test_writes_inside_assets_and_returns_absolute_path(self):
        result = self.save(body=b'hello')
        path = Path(result['path'])
        self.assertTrue(path.is_absolute())
        self.assertEqual(path.parent, (self.uploads / 'film' / 'assets').resolve())
        self.assertEqual(path.read_bytes(), b'hello')
        self.assertEqual(result['name'], 'clip.txt')
        self.assertEqual(result['size'], 5)
        self.assertEqual(result['project'], 'film')

    def test_duplicate_names_do_not_overwrite(self):
        first = self.save(body=b'one')
        second = self.save(body=b'two')
        self.assertEqual(first['name'], 'clip.txt')
        self.assertEqual(second['name'], 'clip-1.txt')
        self.assertEqual(Path(first['path']).read_bytes(), b'one')
        self.assertEqual(Path(second['path']).read_bytes(), b'two')

    def test_filename_is_sanitized_before_storage(self):
        result = self.save(filename='..\\..\\CON.txt')
        self.assertEqual(result['name'], '_CON.txt')
        self.assertEqual(Path(result['path']).parent, (self.uploads / 'film' / 'assets').resolve())

    def test_pasted_paths_are_not_read_or_dereferenced(self):
        result = self.save(filename='C:\\Windows\\win.ini', body=b'new bytes')
        path = Path(result['path'])
        self.assertEqual(result['name'], 'win.ini')
        self.assertEqual(path.read_bytes(), b'new bytes')
        self.assertNotEqual(path, Path('C:\\Windows\\win.ini'))

    def test_project_traversal_is_rejected(self):
        for project in ('../escape', '..\\escape', '_site', 'con'):
            with self.subTest(project=project):
                with self.assertRaises(composer_api.AttachmentError):
                    self.save(project=project)
        self.assertFalse((self.root / 'escape').exists())

    def test_empty_and_oversized_attachments_are_rejected(self):
        small = composer_api.ComposerAPI(
            repo_root=self.root,
            upload_root=self.uploads,
            token_provider=lambda: 'fake-token',
            max_upload_bytes=4,
        )
        with self.assertRaises(composer_api.AttachmentError) as empty:
            small.save_attachment('film', 'a.txt', io.BytesIO(b''), 0)
        self.assertEqual(empty.exception.status, 400)
        with self.assertRaises(composer_api.AttachmentError) as large:
            small.save_attachment('film', 'a.txt', io.BytesIO(b'abcde'), 5)
        self.assertEqual(large.exception.status, 413)
        self.assertFalse(self.uploads.exists())

    def test_short_stream_cleans_partial_file(self):
        with self.assertRaises(composer_api.AttachmentError):
            self.save(body=b'abc', length=5)
        assets = self.uploads / 'film' / 'assets'
        self.assertEqual(list(assets.iterdir()), [])

    def test_broken_stream_cleans_partial_file(self):
        class Broken:
            def read(self, size):
                raise OSError('boom')

        with self.assertRaises(composer_api.AttachmentError):
            self.api.save_attachment('film', 'clip.txt', Broken(), 5)
        assets = self.uploads / 'film' / 'assets'
        self.assertEqual(list(assets.iterdir()), [])

    @unittest.skipUnless(hasattr(os, 'symlink'), 'symlinks unavailable')
    def test_symlinked_project_is_rejected(self):
        outside = self.root / 'outside'
        outside.mkdir()
        self.uploads.mkdir()
        link = self.uploads / 'film'
        try:
            os.symlink(outside, link, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest('symlink creation not permitted')
        with self.assertRaises(composer_api.AttachmentError):
            self.save()
        self.assertEqual(list(outside.iterdir()), [])

    @unittest.skipUnless(hasattr(os, 'symlink'), 'symlinks unavailable')
    def test_symlinked_assets_is_rejected(self):
        outside = self.root / 'outside'
        outside.mkdir()
        project = self.uploads / 'film'
        project.mkdir(parents=True)
        try:
            os.symlink(outside, project / 'assets', target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest('symlink creation not permitted')
        with self.assertRaises(composer_api.AttachmentError):
            self.save()
        self.assertEqual(list(outside.iterdir()), [])

    @unittest.skipUnless(hasattr(os, 'symlink'), 'symlinks unavailable')
    def test_symlinked_upload_root_is_rejected(self):
        outside = self.root / 'outside'
        outside.mkdir()
        link = self.root / 'linked-videos'
        try:
            os.symlink(outside, link, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest('symlink creation not permitted')
        api = composer_api.ComposerAPI(
            repo_root=self.root,
            upload_root=link,
            token_provider=lambda: 'fake-token',
        )
        with self.assertRaises(composer_api.AttachmentError):
            api.save_attachment('film', 'clip.txt', io.BytesIO(b'hello'), 5)
        self.assertEqual(list(outside.iterdir()), [])

    @unittest.skipUnless(os.name == 'nt', 'Windows junction test')
    def test_junction_project_is_rejected(self):
        outside = self.root / 'outside'
        outside.mkdir()
        self.uploads.mkdir()
        link = self.uploads / 'film'
        result = subprocess.run(
            ['cmd', '/c', 'mklink', '/J', str(link), str(outside)],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            self.skipTest('junction creation not permitted')
        try:
            with self.assertRaises(composer_api.AttachmentError):
                self.save()
            self.assertEqual(list(outside.iterdir()), [])
        finally:
            try:
                os.rmdir(link)
            except OSError:
                pass


class HttpServerTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.site = self.root / 'site'
        self.site.mkdir()
        (self.site / 'index.html').write_text('index', encoding='utf-8')
        (self.site / '404.html').write_text('missing', encoding='utf-8')
        (self.site / 'media.bin').write_bytes(b'abcdef')
        self.uploads = self.root / 'videos'
        self.voice, self.voice_thread = _start_voice(
            {1: {'data': [{'voice_id': 'clone_1', 'name': 'Alpha'}], 'has_more': False}}
        )
        self.addCleanup(_stop_voice, self.voice, self.voice_thread)
        self.base = f"http://127.0.0.1:{self.voice.server_address[1]}"
        self.api = composer_api.ComposerAPI(
            repo_root=self.root,
            upload_root=self.uploads,
            ai33_base_url=self.base,
            token_provider=lambda: 'fake-token',
            voice_cache_ttl=0,
            max_upload_bytes=1024,
        )
        self.server = serve.make_server(port=0, directory=self.site, bind='127.0.0.1', api=self.api)
        self.http_thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.http_thread.start()
        self.addCleanup(self.stop_http)
        self.port = self.server.server_address[1]
        self.origin = f"http://127.0.0.1:{self.port}"

    def stop_http(self):
        self.server.shutdown()
        self.server.server_close()
        self.http_thread.join(5)

    def request(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection('127.0.0.1', self.port, timeout=10)
        try:
            connection.request(method, path, body=body, headers=headers or {})
            response = connection.getresponse()
            data = response.read()
            return response.status, {key.lower(): value for key, value in response.getheaders()}, data
        finally:
            connection.close()

    def upload_headers(self, token=_DEFAULT_TOKEN, origin=None, content_type='application/octet-stream', host=None):
        headers = {'Host': host or f'127.0.0.1:{self.port}'}
        if token is not None:
            headers['X-Composer-Token'] = self.api.session_token if token is _DEFAULT_TOKEN else token
        if origin is not None:
            headers['Origin'] = origin
        if content_type is not None:
            headers['Content-Type'] = content_type
        return headers

    def upload(
        self,
        project='film',
        filename='clip.txt',
        body=b'hello',
        *,
        token=_DEFAULT_TOKEN,
        origin=None,
        content_type='application/octet-stream',
        host=None,
    ):
        headers = self.upload_headers(
            token=token,
            origin=origin,
            content_type=content_type,
            host=host,
        )
        query = urllib.parse.urlencode({'project': project, 'filename': filename})
        return self.request('POST', '/api/composer/attachments?' + query, body=body, headers=headers)

    def test_session_returns_an_ephemeral_token(self):
        status, headers, body = self.request('GET', '/api/composer/session')
        self.assertEqual(status, 200)
        self.assertEqual(_json_body(body), {'token': self.api.session_token})
        self.assertEqual(headers.get('cache-control'), 'no-store')
        self.assertNotIn('access-control-allow-origin', headers)
        self.assertNotEqual(self.api.session_token, composer_api.ComposerAPI(repo_root=self.root).session_token)

    def test_catalog_lists_voices_and_image_models(self):
        status, headers, body = self.request('GET', '/api/composer/catalog')
        self.assertEqual(status, 200)
        payload = _json_body(body)
        self.assertEqual(payload['voices'], [{'id': 'clone_1', 'name': 'Alpha'}])
        self.assertEqual(len(payload['imageModels']), 5)
        self.assertNotIn('fake-token', body.decode('utf-8'))
        self.assertNotIn('access-control-allow-origin', headers)

    def test_upload_writes_and_is_not_statically_served(self):
        status, headers, body = self.upload(origin=self.origin)
        self.assertEqual(status, 200)
        result = _json_body(body)
        path = Path(result['path'])
        self.assertTrue(path.is_absolute())
        self.assertEqual(path.read_bytes(), b'hello')
        self.assertFalse(str(path).startswith(str(self.site)))
        status, headers, body = self.request('GET', f"/videos/film/assets/{result['name']}")
        self.assertEqual(status, 404)
        self.assertNotIn(b'hello', body)
        self.assertNotIn('access-control-allow-origin', headers)

    def test_upload_requires_token(self):
        status, headers, body = self.upload(origin=self.origin, token=None)
        self.assertEqual(status, 403)
        self.assertIn('token', _json_body(body)['error'])
        self.assertEqual(list(self.uploads.rglob('*')), [])

    def test_upload_requires_same_origin(self):
        for origin in (None, 'http://evil.example:1234', f'http://127.0.0.1:{self.port + 1}'):
            with self.subTest(origin=origin):
                status, headers, body = self.upload(origin=origin)
                self.assertEqual(status, 403)
                self.assertIn('origin', _json_body(body)['error'])
        status, headers, body = self.upload(origin=f'http://localhost:{self.port}')
        self.assertEqual(status, 403)

    def test_upload_rejects_wrong_content_type(self):
        status, headers, body = self.upload(origin=self.origin, content_type='text/plain')
        self.assertEqual(status, 415)

    def test_upload_rejects_transfer_encoding(self):
        query = urllib.parse.urlencode({'project': 'film', 'filename': 'clip.txt'})
        headers = self.upload_headers(origin=self.origin)
        headers['Transfer-Encoding'] = 'chunked'
        status, headers, body = self.request(
            'POST',
            '/api/composer/attachments?' + query,
            body=b'hello',
            headers=headers,
        )
        self.assertEqual(status, 411)

    def test_get_rejects_cross_site_metadata(self):
        status, headers, body = self.request(
            'GET',
            '/api/composer/session',
            headers={'Host': f'127.0.0.1:{self.port}', 'Origin': 'http://evil.example:1234'},
        )
        self.assertEqual(status, 403)
        status, headers, body = self.request(
            'GET',
            '/api/composer/session',
            headers={'Host': f'127.0.0.1:{self.port}', 'Sec-Fetch-Site': 'cross-site'},
        )
        self.assertEqual(status, 403)
        status, headers, body = self.request(
            'GET',
            '/api/composer/session',
            headers={'Host': f'127.0.0.1:{self.port}', 'Origin': self.origin},
        )
        self.assertEqual(status, 200)

    def test_host_must_be_loopback_with_the_server_port(self):
        for host in (f'evil.example:{self.port}', '127.0.0.1', f'127.0.0.1:{self.port + 1}'):
            with self.subTest(host=host):
                status, headers, body = self.request(
                    'GET', '/api/composer/session', headers={'Host': host}
                )
                self.assertEqual(status, 403)
        status, headers, body = self.request(
            'GET', '/api/composer/session', headers={'Host': f'localhost:{self.port}'}
        )
        self.assertEqual(status, 200)
        status, headers, body = self.upload(
            origin=f'http://localhost:{self.port}',
            host=f'localhost:{self.port}',
        )
        self.assertEqual(status, 200)

    def test_prefixed_site_path_works(self):
        status, headers, body = self.request('GET', serve.PREFIX + 'api/composer/session')
        self.assertEqual(status, 200)

    def test_upload_query_errors_are_json(self):
        status, headers, body = self.upload(project='../escape', origin=self.origin)
        self.assertEqual(status, 400)
        self.assertEqual(headers.get('content-type'), 'application/json; charset=utf-8')
        self.assertIn('error', _json_body(body))
        status, headers, body = self.upload(filename='', origin=self.origin)
        self.assertEqual(status, 400)
        headers = self.upload_headers()
        headers['Origin'] = self.origin
        status, headers, body = self.request(
            'POST',
            '/api/composer/attachments?project=film&project=other&filename=a.txt',
            body=b'x',
            headers=headers,
        )
        self.assertEqual(status, 400)

    def test_upload_size_limit_is_enforced(self):
        status, headers, body = self.upload(body=b'x' * 1025, origin=self.origin)
        self.assertEqual(status, 413)
        self.assertEqual(list(self.uploads.rglob('*')), [])

    def test_methods_are_limited(self):
        status, headers, body = self.request('GET', '/api/composer/attachments')
        self.assertEqual(status, 405)
        status, headers, body = self.upload(origin=self.origin)
        self.assertEqual(status, 200)
        status, headers, body = self.request(
            'POST',
            '/api/composer/catalog',
            body=b'',
            headers=self.upload_headers(origin=self.origin),
        )
        self.assertEqual(status, 405)
        status, headers, body = self.request(
            'OPTIONS',
            '/api/composer/attachments',
            headers={'Host': f'127.0.0.1:{self.port}', 'Origin': 'http://evil.example:1234'},
        )
        self.assertEqual(status, 405)
        self.assertNotIn('access-control-allow-origin', headers)

    def test_static_range_behavior_is_unchanged(self):
        status, headers, body = self.request(
            'GET',
            '/media.bin',
            headers={'Host': f'127.0.0.1:{self.port}', 'Range': 'bytes=1-2'},
        )
        self.assertEqual(status, 206)
        self.assertEqual(body, b'bc')
        self.assertEqual(headers.get('content-range'), 'bytes 1-2/6')
        self.assertEqual(headers.get('accept-ranges'), 'bytes')

    def test_static_404_closes_the_file_it_reads(self):
        class ReadOnly:
            def __init__(self):
                self.closed = False

            def read(self):
                return b'missing'

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                self.closed = True

        opened = ReadOnly()
        with mock.patch('builtins.open', return_value=opened):
            status, headers, body = self.request('GET', '/missing-page')
        self.assertEqual(status, 404)
        self.assertEqual(body, b'missing')
        self.assertTrue(opened.closed)

    def test_api_can_be_disabled(self):
        server = serve.make_server(port=0, directory=self.site, bind='127.0.0.1', enable_composer=False)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            status, headers, body = self.request_for(
                server.server_address[1], 'GET', '/api/composer/session'
            )
            self.assertEqual(status, 404)
            self.assertEqual(_json_body(body), {'error': 'composer API is unavailable'})
        finally:
            server.shutdown()
            server.server_close()
            thread.join(5)

    def request_for(self, port, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
        try:
            request_headers = {'Host': f'127.0.0.1:{port}'}
            request_headers.update(headers or {})
            connection.request(method, path, body=body, headers=request_headers)
            response = connection.getresponse()
            data = response.read()
            return response.status, {key.lower(): value for key, value in response.getheaders()}, data
        finally:
            connection.close()


if __name__ == '__main__':
    unittest.main()
