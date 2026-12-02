import contextlib
import hashlib
import http.client
import http.server
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import narration_source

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


class _FakeNarrationProcess:
    def __init__(self, lines=(), code=0, pid=4321, gate=None):
        self.pid = pid
        self._lines = list(lines)
        self._code = code
        self._gate = gate
        self.returncode = None
        self.stdout = self._stream()

    def _stream(self):
        for line in self._lines:
            yield line
        if self._gate is not None:
            self._gate.wait(5)

    def wait(self, timeout=None):
        self.returncode = self._code
        return self._code

    def poll(self):
        return self.returncode


class _FakeA6Response:
    def __init__(self, payload, status=200):
        self.body = json.dumps(payload).encode('utf-8')
        self.status = status
        self.closed = False

    def read(self, size=-1):
        if size is None or size < 0:
            return self.body
        return self.body[:size]

    def close(self):
        self.closed = True


class _FakeA6:
    def __init__(self, catalog=None, translation='සිංහල පරිවර්තනය', error=None):
        self.catalog = list(catalog or [])
        self.translation = translation
        self.error = error
        self.requests = []

    def __call__(self, request, timeout=None):
        self.requests.append((request, timeout))
        if self.error is not None:
            raise self.error
        if request.full_url.endswith('/models'):
            return _FakeA6Response({'data': self.catalog})
        if request.full_url.endswith('/chat/completions'):
            return _FakeA6Response({
                'choices': [{
                    'message': {'content': self.translation},
                    'finish_reason': 'stop',
                }]
            })
        raise AssertionError(f'unexpected A6 URL: {request.full_url}')


def _a6_model(model_id, endpoint_types=('openai',)):
    return {
        'id': model_id,
        'object': 'model',
        'owned_by': 'custom',
        'supported_endpoint_types': list(endpoint_types),
    }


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
    def setUp(self):
        isolated = mock.patch.dict(os.environ, {composer_api.WORKSPACE_ROOT_ENV: ''})
        isolated.start()
        self.addCleanup(isolated.stop)

    def api_from(self, fake_file):
        with mock.patch.object(composer_api, '__file__', str(fake_file)):
            return composer_api.ComposerAPI(token_provider=lambda: '')

    def workspace(self, temp):
        project = Path(temp) / 'yt_hub'
        module = project / 'modules' / 'lemo-opuscar'
        styleboard = module / 'styleboard'
        styleboard.mkdir(parents=True)
        marker = project / '.kilo' / 'skills' / 'video-production' / 'scripts' / 'env_loader.py'
        marker.parent.mkdir(parents=True)
        marker.write_text('', encoding='utf-8')
        (module / '.git').write_text('gitdir: ../../.git/modules/lemo-opuscar', encoding='utf-8')
        fake_file = styleboard / 'composer_api.py'
        fake_file.write_text('', encoding='utf-8')
        return project, module, styleboard, fake_file

    def test_module_cwd_and_submodule_root_resolve_the_workspace_root(self):
        with tempfile.TemporaryDirectory() as temp:
            project, module, styleboard, fake_file = self.workspace(temp)
            self.assertEqual(composer_api.find_repo_root(module), project.resolve())
            self.assertEqual(composer_api.find_repo_root(styleboard), project.resolve())
            previous = os.getcwd()
            try:
                os.chdir(module)
                with mock.patch.object(composer_api, '__file__', str(fake_file)):
                    api = composer_api.ComposerAPI(token_provider=lambda: '')
            finally:
                os.chdir(previous)
            self.assertEqual(api.repo_root, project.resolve())
            self.assertEqual(api.upload_root.resolve(), (project / 'videos').resolve())
            self.assertEqual(
                api.narration_script,
                project.resolve() / composer_api.NARRATION_SCRIPT,
            )

    def test_explicit_workspace_env_wins_over_parent_markers(self):
        with tempfile.TemporaryDirectory() as temp:
            _project, _module, _styleboard, fake_file = self.workspace(temp)
            chosen = Path(temp) / 'explicit-workspace'
            chosen.mkdir()
            with mock.patch.dict(
                os.environ,
                {composer_api.WORKSPACE_ROOT_ENV: str(chosen) + os.sep},
            ):
                with mock.patch.object(composer_api, '__file__', str(fake_file)):
                    api = composer_api.ComposerAPI(token_provider=lambda: '')
            self.assertEqual(api.repo_root, chosen.resolve())
            self.assertEqual(api.upload_root.resolve(), (chosen / 'videos').resolve())
            self.assertEqual(
                api.narration_script,
                chosen.resolve() / composer_api.NARRATION_SCRIPT,
            )

    def test_explicit_workspace_env_must_be_an_existing_folder(self):
        with tempfile.TemporaryDirectory() as temp:
            missing = Path(temp) / 'missing'
            with mock.patch.dict(
                os.environ, {composer_api.WORKSPACE_ROOT_ENV: str(missing)}
            ):
                with self.assertRaises(composer_api.WorkspaceRootError):
                    composer_api.find_repo_root()
            file = Path(temp) / 'not-a-folder.txt'
            file.write_text('x', encoding='utf-8')
            with mock.patch.dict(
                os.environ, {composer_api.WORKSPACE_ROOT_ENV: str(file)}
            ):
                with self.assertRaises(composer_api.WorkspaceRootError):
                    composer_api.find_repo_root()

    def test_explicit_constructor_root_wins_over_the_environment(self):
        with tempfile.TemporaryDirectory() as temp:
            chosen = Path(temp) / 'chosen'
            chosen.mkdir()
            other = Path(temp) / 'other'
            other.mkdir()
            with mock.patch.dict(
                os.environ, {composer_api.WORKSPACE_ROOT_ENV: str(other)}
            ):
                api = composer_api.ComposerAPI(
                    repo_root=chosen,
                    token_provider=lambda: '',
                )
            self.assertEqual(api.repo_root, chosen.resolve())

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


class NarrationJobTest(unittest.TestCase):
    DEFAULT_SOURCE = (
        'First sentence with enough words to stand alone.\n\n'
        'Second sentence with enough words to stand alone.'
    )

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.uploads = self.root / 'videos'
        self.project = self.uploads / 'film'
        (self.project / 'assets').mkdir(parents=True)
        self.script = self.root / 'tts_lines.py'
        self.script.write_text('', encoding='utf-8')
        self.commands = []

    def make_api(self, process=None, **overrides):
        process = process or _FakeNarrationProcess()

        def factory(command, **kwargs):
            self.commands.append((command, kwargs))
            return process

        options = {
            'repo_root': self.root,
            'upload_root': self.uploads,
            'token_provider': lambda: 'fake-token',
            'voice_cache_ttl': 0,
            'narration_script': self.script,
            'process_factory': factory,
            'process_check': lambda pid: False,
        }
        options.update(overrides)
        return composer_api.ComposerAPI(**options)

    def save_source(self, api, text=None):
        return api.save_narration_source(
            {'project': 'film', 'text': self.DEFAULT_SOURCE if text is None else text}
        )['source']

    def payload(self, source=None, **overrides):
        voice = overrides.pop('voice', {'id': composer_api.DEFAULT_VOICE_ID, 'name': composer_api.DEFAULT_VOICE_NAME})
        data = {
            'project': 'film',
            'sourceRevision': (source or {}).get('revision', ''),
            'voice': voice,
            'noAsr': False,
        }
        data.update(overrides)
        if 'confirm' not in data:
            count = len((source or {}).get('lines') or [])
            data['confirm'] = {
                'sentences': count,
                'voiceId': voice.get('id') if isinstance(voice, dict) else '',
                'voiceName': voice.get('name') if isinstance(voice, dict) else '',
            }
        return data

    def wait_for(self, api, statuses=('completed', 'failed', 'stopped'), timeout=5.0):
        deadline = time.time() + timeout
        last = None
        while time.time() < deadline:
            last = api.narration_status('film')
            if last['status'] in statuses:
                return last
            time.sleep(0.01)
        self.fail(f'narration did not reach {statuses}: {last}')

    def test_lists_only_safe_projects_and_saved_line_counts(self):
        api = self.make_api()
        source = self.save_source(api)
        for name in ('other', '.hidden', 'Bad Name', 'CON'):
            (self.uploads / name).mkdir()
        payload = api.list_projects()
        self.assertEqual([item['slug'] for item in payload['projects']], ['film', 'other'])
        self.assertEqual(payload['projects'][0]['sentences'], len(source['lines']))
        self.assertTrue(payload['projects'][0]['sourceSaved'])
        self.assertIsNone(payload['projects'][1]['sentences'])
        self.assertFalse(payload['projects'][1]['sourceSaved'])
        self.assertEqual(payload['defaultVoice'], {'id': 'clone_2698781', 'name': 'Aaron Ralby'})

    def test_narration_payload_imports_legacy_lines_and_saves_source(self):
        (self.project / 'voice').mkdir()
        (self.project / 'voice' / 'lines.json').write_text(
            json.dumps([
                {'id': 'l001', 'text': 'One sentence with enough words to stand alone.'},
                {'id': 'l002', 'text': 'Two sentence with enough words to stand alone.', 'speed': 1.1},
            ]),
            encoding='utf-8',
        )
        api = self.make_api()
        payload = api.narration_payload('film')
        self.assertIsNotNone(payload['source'])
        self.assertFalse(payload['source']['saved'])
        self.assertEqual(payload['source']['language'], 'en')
        self.assertEqual(len(payload['lines']), len(payload['source']['lines']))
        self.assertFalse((self.project / 'voice' / 'composer-lines.json').exists())
        self.assertFalse((self.project / 'voice' / 'source.json').exists())

        source = self.save_source(api)
        payload = api.narration_payload('film')
        self.assertTrue(payload['source']['saved'])
        self.assertEqual(payload['source']['revision'], source['revision'])
        self.assertEqual(payload['source']['text'], source['text'])
        self.assertEqual([line['id'] for line in payload['lines']], [line['id'] for line in source['lines']])
        self.assertTrue((self.project / 'voice' / 'source.json').is_file())
        self.assertFalse((self.project / 'voice' / 'composer-lines.json').exists())

    def test_narration_payload_imports_thirty_six_legacy_lines(self):
        (self.project / 'voice').mkdir()
        legacy = [
            {
                'id': f'l{index:03d}',
                'text': f'Sentence {index} has enough words to stand alone in the imported preview.',
            }
            for index in range(1, 37)
        ]
        (self.project / 'voice' / 'lines.json').write_text(
            json.dumps(legacy), encoding='utf-8'
        )
        api = self.make_api()
        payload = api.narration_payload('film')
        self.assertIsNotNone(payload['source'])
        self.assertFalse(payload['source']['saved'])
        self.assertEqual(payload['source']['language'], 'en')
        self.assertTrue(payload['source']['text'].strip())
        self.assertGreater(len(payload['lines']), 0)
        self.assertEqual(len(payload['lines']), len(payload['source']['lines']))
        for line in legacy:
            self.assertIn(line['text'], payload['source']['text'])
        self.assertFalse((self.project / 'voice' / 'source.json').exists())
        self.assertFalse((self.project / 'voice' / 'composer-lines.json').exists())

    def test_translation_catalog_filters_requested_a6_models_and_hides_the_token(self):
        fake = _FakeA6(catalog=[
            _a6_model('gemini-3.9-flash'),
            _a6_model('gemini-3.8-flash'),
            _a6_model('gemini-3.7-flash'),
            _a6_model('gemini-3.6-flash'),
            _a6_model('gemini-4-hydrogen'),
            _a6_model('gemini-4-neon', endpoint_types=('gemini',)),
            _a6_model('gemini-4-carbon'),
            _a6_model('gemini-4-argon'),
            _a6_model('gemini-3.5-flash'),
            _a6_model('gpt-6.1-sol'),
        ])
        api = self.make_api(
            a6_token_provider=lambda: 'fake-a6-token',
            a6_opener=fake,
        )
        payload = api.translation_catalog()
        self.assertTrue(payload['available'])
        self.assertEqual(
            [model['id'] for model in payload['models']],
            [
                'gemini-3.9-flash',
                'gemini-3.8-flash',
                'gemini-3.7-flash',
                'gemini-3.6-flash',
                'gemini-4-hydrogen',
                'gemini-4-carbon',
                'gemini-4-argon',
            ],
        )
        self.assertEqual(payload['defaultModel'], 'gemini-3.9-flash')
        self.assertEqual(payload['languages'], [{'id': 'si', 'name': 'Sinhala'}])
        self.assertNotIn('fake-a6-token', json.dumps(payload))
        self.assertEqual(len(fake.requests), 1)
        request = fake.requests[0][0]
        self.assertEqual(request.get_method(), 'GET')
        self.assertEqual(request.full_url, 'https://api.a6api.com/v1/models')
        self.assertEqual(request.get_header('Authorization'), 'Bearer fake-a6-token')

    def test_translation_uses_the_openai_chat_contract_and_is_not_saved(self):
        fake = _FakeA6(
            catalog=[_a6_model('gemini-3.8-flash')],
            translation='මෙය සරල සිංහල පරිවර්තනයක්.',
        )
        api = self.make_api(
            a6_token_provider=lambda: 'fake-a6-token',
            a6_opener=fake,
        )
        result = api.translate_narration({
            'text': 'A short English voice-over with enough words to translate.',
            'model': 'gemini-3.8-flash',
            'language': 'si',
        })
        self.assertEqual(result['translation'], 'මෙය සරල සිංහල පරිවර්තනයක්.')
        self.assertEqual(result['model'], 'gemini-3.8-flash')
        self.assertEqual(result['modelName'], 'Gemini 3.8 Flash')
        self.assertEqual(result['language'], 'si')
        self.assertNotIn('fake-a6-token', json.dumps(result, ensure_ascii=False))
        self.assertEqual(len(fake.requests), 2)
        request = fake.requests[1][0]
        self.assertEqual(request.get_method(), 'POST')
        self.assertEqual(
            request.full_url, 'https://api.a6api.com/v1/chat/completions'
        )
        self.assertEqual(request.get_header('Authorization'), 'Bearer fake-a6-token')
        body = json.loads(request.data.decode('utf-8'))
        self.assertEqual(body['model'], 'gemini-3.8-flash')
        self.assertFalse(body['stream'])
        self.assertEqual(body['messages'][0]['role'], 'system')
        self.assertIn('Sinhala', body['messages'][0]['content'])
        self.assertEqual(body['messages'][1]['role'], 'user')
        self.assertIn('A short English voice-over', body['messages'][1]['content'])
        self.assertFalse((self.project / 'voice').exists())

    def test_translation_catalog_is_unavailable_without_a_key_or_verified_models(self):
        api = self.make_api(a6_token_provider=lambda: '', a6_opener=_FakeA6())
        payload = api.translation_catalog()
        self.assertFalse(payload['available'])
        self.assertEqual(payload['models'], [])
        self.assertIn('A6_API', payload['error'])
        with self.assertRaises(composer_api.NarrationError) as caught:
            api.translate_narration({'text': 'A short English voice-over.', 'language': 'si'})
        self.assertEqual(caught.exception.status, 503)

        fake = _FakeA6(catalog=[_a6_model('gpt-6.1-sol')])
        api = self.make_api(a6_token_provider=lambda: 'fake-a6-token', a6_opener=fake)
        payload = api.translation_catalog()
        self.assertFalse(payload['available'])
        self.assertIn('No verified A6 chat model', payload['error'])

    def test_translation_rejects_other_languages_models_and_empty_text(self):
        fake = _FakeA6(catalog=[_a6_model('gemini-3.8-flash')])
        api = self.make_api(a6_token_provider=lambda: 'fake-a6-token', a6_opener=fake)
        cases = [
            {'text': 'A short English voice-over.', 'language': 'ta'},
            {'text': 'A short English voice-over.', 'model': 'gpt-6.1-sol'},
            {'text': '   ', 'language': 'si'},
        ]
        for payload in cases:
            with self.subTest(payload=payload):
                with self.assertRaises(composer_api.NarrationError) as caught:
                    api.translate_narration(payload)
                self.assertEqual(caught.exception.status, 400)
        self.assertEqual(len(fake.requests), 1)

    def test_translation_upstream_errors_are_generic_and_keep_the_token_private(self):
        error = urllib.error.HTTPError(
            'https://api.a6api.com/v1/chat/completions',
            500,
            'upstream secret detail',
            {},
            None,
        )
        fake = _FakeA6(error=error)
        api = self.make_api(a6_token_provider=lambda: 'fake-a6-token', a6_opener=fake)
        with self.assertRaises(composer_api.NarrationError) as caught:
            api._a6_request('/chat/completions', token='fake-a6-token', body={})
        self.assertEqual(caught.exception.status, 502)
        self.assertNotIn('fake-a6-token', caught.exception.message)
        self.assertNotIn('upstream secret detail', caught.exception.message)

    def test_translation_maps_client_lines_by_id_in_one_request(self):
        lines = [
            {'id': 'l001', 'text': 'First sentence with enough words to stand alone.'},
            {'id': 'l002', 'text': 'Second sentence with enough words to stand alone.'},
        ]
        fake = _FakeA6(
            catalog=[_a6_model('gemini-3.8-flash')],
            translation=json.dumps(
                [
                    {'id': 'l002', 'text': 'දෙවන වාක්‍යය.'},
                    {'id': 'l001', 'text': 'පළමු වාක්‍යය.'},
                ],
                ensure_ascii=False,
            ),
        )
        api = self.make_api(a6_token_provider=lambda: 'fake-a6-token', a6_opener=fake)
        result = api.translate_narration({
            'text': self.DEFAULT_SOURCE,
            'lines': lines,
            'model': 'gemini-3.8-flash',
            'language': 'si',
        })
        self.assertEqual(
            result['segments'],
            [
                {'id': 'l001', 'text': 'පළමු වාක්‍යය.'},
                {'id': 'l002', 'text': 'දෙවන වාක්‍යය.'},
            ],
        )
        self.assertEqual(result['translation'], 'පළමු වාක්‍යය.\nදෙවන වාක්‍යය.')
        self.assertEqual(result['alignment'], 'line')
        self.assertEqual(result['lineCount'], 2)
        self.assertEqual(len(fake.requests), 2)
        body = json.loads(fake.requests[1][0].data.decode('utf-8'))
        self.assertIn('l001', body['messages'][1]['content'])
        self.assertIn('l002', body['messages'][1]['content'])
        self.assertIn('JSON', body['messages'][0]['content'])
        self.assertNotIn('fake-a6-token', json.dumps(result, ensure_ascii=False))

    def test_translation_positional_fallback_needs_a_matching_line_count(self):
        lines = [
            {'id': 'l001', 'text': 'First sentence with enough words to stand alone.'},
            {'id': 'l002', 'text': 'Second sentence with enough words to stand alone.'},
        ]
        fake = _FakeA6(
            catalog=[_a6_model('gemini-3.8-flash')],
            translation='පළමු වාක්‍යය.\nදෙවන වාක්‍යය.',
        )
        api = self.make_api(a6_token_provider=lambda: 'fake-a6-token', a6_opener=fake)
        result = api.translate_narration({'text': self.DEFAULT_SOURCE, 'lines': lines})
        self.assertEqual(
            result['segments'],
            [
                {'id': 'l001', 'text': 'පළමු වාක්‍යය.'},
                {'id': 'l002', 'text': 'දෙවන වාක්‍යය.'},
            ],
        )
        self.assertEqual(result['alignment'], 'positional')
        self.assertIn('position', result['alignmentWarning'].lower())

        fake = _FakeA6(
            catalog=[_a6_model('gemini-3.8-flash')],
            translation='තනි පරිවර්තනය.',
        )
        api = self.make_api(a6_token_provider=lambda: 'fake-a6-token', a6_opener=fake)
        result = api.translate_narration({'text': self.DEFAULT_SOURCE, 'lines': lines})
        self.assertEqual(result['segments'], [])
        self.assertEqual(result['alignment'], 'none')
        self.assertTrue(result['alignmentWarning'])

        fake = _FakeA6(
            catalog=[_a6_model('gemini-3.8-flash')],
            translation=json.dumps(
                [
                    {'id': 'wrong-1', 'text': 'පළමු වාක්‍යය.'},
                    {'id': 'wrong-2', 'text': 'දෙවන වාක්‍යය.'},
                ],
                ensure_ascii=False,
            ),
        )
        api = self.make_api(a6_token_provider=lambda: 'fake-a6-token', a6_opener=fake)
        result = api.translate_narration({'text': self.DEFAULT_SOURCE, 'lines': lines})
        self.assertEqual(result['segments'], [])
        self.assertEqual(result['alignment'], 'none')
        self.assertEqual(result['translation'], 'පළමු වාක්‍යය.\nදෙවන වාක්‍යය.')
        self.assertNotIn('wrong-1', json.dumps(result, ensure_ascii=False))

    def test_translation_derives_line_ids_when_client_lines_are_missing_or_unsafe(self):
        derived = composer_api.narration_source.build_narration_source(self.DEFAULT_SOURCE)['lines']
        fake = _FakeA6(
            catalog=[_a6_model('gemini-3.8-flash')],
            translation=json.dumps(
                [
                    {'id': line['id'], 'text': f'පරිවර්තනය {index + 1}.'}
                    for index, line in enumerate(derived)
                ],
                ensure_ascii=False,
            ),
        )
        api = self.make_api(a6_token_provider=lambda: 'fake-a6-token', a6_opener=fake)
        unsafe = [
            None,
            [{'id': '../evil', 'text': 'First sentence with enough words to stand alone.'}],
            [{'id': 'l001', 'text': 'This does not match the source text.'}],
        ]
        for client_lines in unsafe:
            with self.subTest(client_lines=client_lines):
                result = api.translate_narration({
                    'text': self.DEFAULT_SOURCE,
                    'lines': client_lines,
                })
                self.assertEqual(
                    [segment['id'] for segment in result['segments']],
                    [line['id'] for line in derived],
                )
                self.assertEqual(result['alignment'], 'line')
                self.assertNotIn('../evil', json.dumps(result, ensure_ascii=False))
                self.assertNotIn('fake-a6-token', json.dumps(result, ensure_ascii=False))

    def test_saving_over_a_corrupt_source_repairs_it(self):
        voice = self.project / 'voice'
        voice.mkdir(parents=True, exist_ok=True)
        (voice / 'source.json').write_text('{not json', encoding='utf-8')
        api = self.make_api()
        source = self.save_source(api)
        self.assertTrue(source['saved'])
        self.assertEqual(len(source['lines']), 2)
        self.assertTrue((voice / 'source.json').is_file())

    def test_start_requires_a_saved_source_and_an_exact_paid_confirmation(self):
        api = self.make_api()
        source = self.save_source(api)
        base = self.payload(source)
        cases = []
        missing = dict(base)
        missing.pop('confirm')
        cases.append(missing)
        cases.append(self.payload(source, confirm={'sentences': 3, 'voiceId': base['voice']['id'], 'voiceName': base['voice']['name']}))
        cases.append(self.payload(source, confirm={'sentences': 2, 'voiceId': 'clone_other', 'voiceName': base['voice']['name']}))
        cases.append(self.payload(source, confirm={'sentences': 2, 'voiceId': base['voice']['id'], 'voiceName': 'Other'}))
        for payload in cases:
            with self.subTest(payload=payload):
                with self.assertRaises(composer_api.NarrationError) as caught:
                    api.start_narration(payload)
                self.assertEqual(caught.exception.status, 400)
        with self.assertRaises(composer_api.NarrationError):
            api.start_narration(self.payload(source, noAsr='yes'))
        with self.assertRaises(composer_api.NarrationError) as caught:
            api.start_narration(self.payload())
        self.assertEqual(caught.exception.status, 409)
        stale = dict(source)
        stale['revision'] = 'stale'
        with self.assertRaises(composer_api.NarrationError) as caught:
            api.start_narration(self.payload(stale))
        self.assertEqual(caught.exception.status, 409)
        with self.assertRaises(composer_api.NarrationError) as caught:
            api.start_narration(self.payload(source, onlyIds=['missing']))
        self.assertEqual(caught.exception.status, 400)
        with self.assertRaises(composer_api.NarrationError) as caught:
            api.start_narration(self.payload(source, onlyIds=[source['lines'][0]['id']], retryIds=[source['lines'][1]['id']]))
        self.assertEqual(caught.exception.status, 400)
        self.assertEqual(self.commands, [])
        self.assertFalse((self.project / 'voice' / 'composer-lines.json').exists())

    def test_start_writes_production_lines_runs_the_cli_and_records_durable_status(self):
        process = _FakeNarrationProcess([
            'l001\t1.250s\tgenerated\tASR done\n',
            'l002\t0.900s\tcached\tASR cached\n',
        ])
        api = self.make_api(process)
        source = self.save_source(api)
        started = api.start_narration(self.payload(source))
        self.assertEqual(started['sentenceCount'], 2)
        self.assertEqual(started['totalLines'], 2)
        self.assertEqual(started['sourceRevision'], source['revision'])
        self.assertEqual(started['status'], 'running')
        state = self.wait_for(api)
        self.assertEqual(state['status'], 'completed')
        self.assertEqual(state['processed'], 2)
        self.assertTrue(state['complete'])
        self.assertEqual([item['id'] for item in state['results']], ['l001', 'l002'])
        self.assertFalse(state['cancellable'])

        command, popen = self.commands[0]
        self.assertEqual(command[1], str(self.script))
        self.assertIn('--lines', command)
        self.assertIn('--out-dir', command)
        self.assertEqual(command[command.index('--voice-name') + 1], 'Aaron Ralby')
        self.assertEqual(command[command.index('--voice-id') + 1], 'clone_2698781')
        self.assertEqual(command[command.index('--throttle') + 1], '1')
        self.assertEqual(command[command.index('--wrapper-attempts') + 1], '2')
        self.assertIn('--stop-file', command)
        self.assertNotIn('--no-asr', command)
        self.assertNotIn('--only-line', command)
        self.assertNotIn('--retry-line', command)
        self.assertEqual(Path(popen['cwd']).resolve(), self.root.resolve())
        self.assertEqual(popen['env']['PYTHONUNBUFFERED'], '1')
        self.assertEqual(popen['env']['PYTHONIOENCODING'], 'utf-8')

        lines_file = self.project / 'voice' / 'composer-lines.json'
        self.assertEqual(
            json.loads(lines_file.read_text(encoding='utf-8')),
            [{'id': line['id'], 'text': line['text']} for line in source['lines']],
        )
        source_file = self.project / 'voice' / 'source.json'
        self.assertEqual(json.loads(source_file.read_text(encoding='utf-8'))['text'], source['text'])
        status_file = self.project / 'voice' / 'out' / '.composer-job.json'
        text = status_file.read_text(encoding='utf-8')
        self.assertNotIn('fake-token', text)
        self.assertNotIn(str(self.root), text)
        self.assertEqual(json.loads(text)['status'], 'completed')

        resumed = self.make_api(process_check=lambda pid: False).narration_status('film')
        self.assertEqual(resumed['status'], 'completed')
        self.assertEqual(resumed['jobId'], state['jobId'])

    def test_approved_export_is_the_source_used_by_narration_start(self):
        process = _FakeNarrationProcess([
            'l001\t1.250s\tgenerated\tASR done\n',
            'l002\t0.900s\tgenerated\tASR done\n',
        ])
        api = self.make_api(process)
        exported = api.export_approved_script({
            'project': 'film',
            'approved': True,
            'sentences': [
                {'id': 'l001', 'text': 'First approved sentence.'},
                {'id': 'l002', 'text': 'Second approved sentence.'},
            ],
            'approval': {'sentenceCount': 2},
        })
        source = api.narration_payload('film')['source']
        self.assertTrue(source['saved'])
        self.assertEqual(source['revision'], exported['revision'])
        started = api.start_narration({
            'project': 'film',
            'sourceRevision': exported['revision'],
            'voice': {
                'id': composer_api.DEFAULT_VOICE_ID,
                'name': composer_api.DEFAULT_VOICE_NAME,
            },
            'noAsr': False,
            'confirm': {
                'sentences': 2,
                'voiceId': composer_api.DEFAULT_VOICE_ID,
                'voiceName': composer_api.DEFAULT_VOICE_NAME,
            },
        })
        self.assertEqual(started['sourceRevision'], exported['revision'])
        self.assertEqual(self.wait_for(api)['status'], 'completed')
        lines = json.loads(
            (self.project / 'voice' / 'composer-lines.json').read_text(encoding='utf-8')
        )
        self.assertEqual(lines, [
            {'id': 'l001', 'text': 'First approved sentence.'},
            {'id': 'l002', 'text': 'Second approved sentence.'},
        ])
        source_record = json.loads(
            (self.project / 'voice' / 'source.json').read_text(encoding='utf-8')
        )
        canonical = narration_source.canonical_source(source_record)
        self.assertEqual(canonical['lines'], lines)
        self.assertEqual(canonical['revision'], exported['revision'])

    def test_retry_only_lines_reach_the_helper_as_only_and_forced_retry(self):
        process = _FakeNarrationProcess(['l002\t1.000s\tgenerated\tASR done\n'])
        api = self.make_api(process)
        source = self.save_source(api)
        selected = [source['lines'][1]['id']]
        started = api.start_narration(self.payload(
            source,
            onlyIds=selected,
            retryIds=selected,
            confirm={'sentences': 1, 'voiceId': composer_api.DEFAULT_VOICE_ID, 'voiceName': composer_api.DEFAULT_VOICE_NAME},
        ))
        self.assertEqual(started['sentenceCount'], 1)
        self.assertEqual(started['mode'], 'retry')
        state = self.wait_for(api)
        self.assertEqual(state['status'], 'completed')
        command = self.commands[0][0]
        self.assertEqual(command[command.index('--only-line') + 1], selected[0])
        self.assertEqual(command[command.index('--retry-line') + 1], selected[0])

    def test_provider_token_is_scrubbed_from_logs_and_status(self):
        process = _FakeNarrationProcess([
            'provider token fake-token\n',
            'l001\t1.000s\tgenerated\n',
            'l002\t1.000s\tgenerated\n',
        ])
        api = self.make_api(process)
        source = self.save_source(api)
        api.start_narration(self.payload(source))
        state = self.wait_for(api)
        self.assertEqual(state['status'], 'completed')
        text = json.dumps(state)
        self.assertNotIn('fake-token', text)
        self.assertIn('provider token ***', text)
        status_file = self.project / 'voice' / 'out' / '.composer-job.json'
        self.assertNotIn('fake-token', status_file.read_text(encoding='utf-8'))

    def test_custom_voice_and_no_asr_reach_the_helper(self):
        process = _FakeNarrationProcess(['l001\t1.000s\tgenerated\n', 'l002\t1.000s\tgenerated\n'])
        api = self.make_api(process)
        source = self.save_source(api)
        started = api.start_narration(self.payload(
            source,
            voice={'id': 'clone_custom', 'name': 'Voice One'},
            noAsr=True,
        ))
        self.assertEqual(started['voice'], {'id': 'clone_custom', 'name': 'Voice One'})
        state = self.wait_for(api)
        self.assertEqual(state['status'], 'completed')
        command = self.commands[0][0]
        self.assertEqual(command[command.index('--voice-name') + 1], 'Voice One')
        self.assertNotIn('--voice-id', command)
        self.assertIn('--no-asr', command)

    def test_export_refuses_while_a_narration_job_is_running(self):
        gate = threading.Event()
        process = _FakeNarrationProcess(['l001\t1.000s\tgenerated\n'], gate=gate)
        api = self.make_api(process)
        source = self.save_source(api)
        api.start_narration(self.payload(source))
        deadline = time.time() + 5
        while time.time() < deadline:
            state = api.narration_status('film')
            if state['processed'] >= 1:
                break
            time.sleep(0.01)
        else:
            self.fail('narration job did not report progress')
        with self.assertRaises(composer_api.NarrationError) as caught:
            api.export_approved_script({
                'project': 'film',
                'approved': True,
                'sentences': [{'id': 'l001', 'text': 'One approved sentence.'}],
                'approval': {'sentenceCount': 1},
            })
        self.assertEqual(caught.exception.status, 409)
        gate.set()
        self.wait_for(api)

    def test_one_job_at_a_time_and_stop_finishes_the_current_line(self):
        gate = threading.Event()
        process = _FakeNarrationProcess(['l001\t1.000s\tgenerated\n'], gate=gate)
        api = self.make_api(process)
        source = self.save_source(api)
        api.start_narration(self.payload(source))
        deadline = time.time() + 5
        while time.time() < deadline:
            state = api.narration_status('film')
            if state['processed'] >= 1:
                break
            time.sleep(0.01)
        else:
            self.fail('first job did not report progress')
        self.assertTrue(state['cancellable'])
        with self.assertRaises(composer_api.NarrationError) as caught:
            api.start_narration(self.payload(source))
        self.assertEqual(caught.exception.status, 409)
        stopped = api.stop_narration('film')
        self.assertTrue(stopped['stopRequested'])
        marker = self.project / 'voice' / 'out' / '.narration-stop'
        self.assertTrue(marker.is_file())
        gate.set()
        state = self.wait_for(api)
        self.assertEqual(state['status'], 'stopped')
        self.assertFalse(state['complete'])
        self.assertEqual(state['processed'], 1)

    def test_stop_without_a_running_job_is_refused(self):
        api = self.make_api()
        self.save_source(api)
        with self.assertRaises(composer_api.NarrationError) as caught:
            api.stop_narration('film')
        self.assertEqual(caught.exception.status, 409)

    def test_persisted_running_status_is_interrupted_or_orphaned_after_restart(self):
        source = self.save_source(self.make_api())
        status_dir = self.project / 'voice' / 'out'
        status_dir.mkdir(parents=True, exist_ok=True)
        status_file = status_dir / '.composer-job.json'
        state = {
            'schema': 1,
            'jobId': 'job123',
            'project': 'film',
            'status': 'running',
            'voice': {'id': 'clone_2698781', 'name': 'Aaron Ralby'},
            'sentenceCount': 2,
            'processed': 1,
            'complete': False,
            'noAsr': False,
            'pid': 4242,
            'results': [],
            'logTail': [],
            'cancellable': True,
        }
        status_file.write_text(json.dumps(state), encoding='utf-8')
        interrupted = self.make_api(process_check=lambda pid: False).narration_status('film')
        self.assertEqual(interrupted['status'], 'interrupted')
        self.assertIn('restarted', interrupted['error'])
        self.assertEqual(json.loads(status_file.read_text(encoding='utf-8'))['status'], 'interrupted')

        status_file.write_text(json.dumps(state), encoding='utf-8')
        api = self.make_api(process_check=lambda pid: True)
        orphaned = api.narration_status('film')
        self.assertEqual(orphaned['status'], 'orphaned')
        with self.assertRaises(composer_api.NarrationError) as caught:
            api.start_narration(self.payload(source))
        self.assertEqual(caught.exception.status, 409)
        (self.uploads / 'other').mkdir()
        with self.assertRaises(composer_api.NarrationError) as caught:
            api.start_narration(self.payload(source, project='other'))
        self.assertEqual(caught.exception.status, 409)

    def test_unsafe_projects_sources_and_voices_are_rejected(self):
        api = self.make_api()
        source = self.save_source(api)
        with self.assertRaises(composer_api.NarrationError) as caught:
            api.start_narration(self.payload(source, project='../escape'))
        self.assertEqual(caught.exception.status, 400)
        with self.assertRaises(composer_api.NarrationError) as caught:
            api.start_narration(self.payload(source, project='missing'))
        self.assertEqual(caught.exception.status, 404)
        for text in ('', '   ', 'bad\x00text', 'x' * (composer_api.NARRATION_MAX_TOTAL_CHARS + 1)):
            with self.subTest(size=len(text)):
                with self.assertRaises(composer_api.NarrationError) as caught:
                    api.save_narration_source({'project': 'film', 'text': text})
                self.assertEqual(caught.exception.status, 400)
        with self.assertRaises(composer_api.NarrationError) as caught:
            api.start_narration(self.payload(source, voice={'id': 'evil', 'name': 'Voice'}))
        self.assertEqual(caught.exception.status, 400)
        self.assertEqual(self.commands, [])

    def test_missing_helper_is_unavailable_without_writing_source_or_lines(self):
        api = self.make_api(narration_script=self.root / 'missing.py')
        source = self.save_source(api)
        with self.assertRaises(composer_api.NarrationError) as caught:
            api.start_narration(self.payload(source))
        self.assertEqual(caught.exception.status, 503)
        self.assertFalse((self.project / 'voice' / 'composer-lines.json').exists())
        self.assertEqual(self.commands, [])

    def test_takes_include_audio_words_and_transcript(self):
        api = self.make_api()
        source = self.save_source(api)
        out = self.project / 'voice' / 'out'
        (out / '.narration-status').mkdir(parents=True)
        (out / 'dur.json').write_text(json.dumps({source['lines'][0]['id']: 1.5}), encoding='utf-8')
        (out / 'words.json').write_text(json.dumps({
            source['lines'][0]['id']: [['First', 0.0, 0.4], ['sentence', 0.4, 0.8]]
        }), encoding='utf-8')
        (out / f"{source['lines'][0]['id']}.wav").write_bytes(b'RIFF' + b'\x00' * 60)
        (out / '.narration-status' / f"{source['lines'][0]['id']}.json").write_text(json.dumps({
            'line_id': source['lines'][0]['id'],
            'status': 'complete',
            'wav': {'duration': 1.5},
            'asr': {
                'status': 'done',
                'transcript': 'First sentence.',
                'words': [['First', 0.0, 0.4], ['sentence', 0.4, 0.8]],
                'match': True,
                'language': 'en',
            },
        }), encoding='utf-8')
        (out / '.narration-status' / f"{source['lines'][1]['id']}.json").write_text(json.dumps({
            'line_id': source['lines'][1]['id'],
            'status': 'failed',
            'error': 'provider failed',
        }), encoding='utf-8')
        payload = api.narration_takes('film')
        self.assertTrue(payload['wordsAvailable'])
        take = payload['lines'][0]
        self.assertTrue(take['audio'])
        self.assertEqual(take['duration'], 1.5)
        self.assertTrue(take['asr']['match'])
        self.assertEqual(take['asr']['words'][0][0], 'First')
        failed = payload['lines'][1]
        self.assertEqual(failed['status'], 'failed')
        self.assertEqual(failed['error'], 'provider failed')
        self.assertFalse(failed['audio'])
        path, size = api.open_narration_audio('film', source['lines'][0]['id'])
        self.assertTrue(path.is_file())
        self.assertGreater(size, 0)
        with self.assertRaises(composer_api.NarrationError) as caught:
            api.open_narration_audio('film', 'missing-line')
        self.assertEqual(caught.exception.status, 404)


class NarrationHttpTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.site = self.root / 'site'
        self.site.mkdir()
        (self.site / 'index.html').write_text('index', encoding='utf-8')
        (self.site / '404.html').write_text('missing', encoding='utf-8')
        self.uploads = self.root / 'videos'
        self.project = self.uploads / 'film'
        (self.project / 'assets').mkdir(parents=True)
        self.script = self.root / 'tts_lines.py'
        self.script.write_text('', encoding='utf-8')
        self.commands = []

        def factory(command, **kwargs):
            self.commands.append((command, kwargs))
            return _FakeNarrationProcess([
                'l001\t1.000s\tgenerated\n',
                'l002\t1.000s\tgenerated\n',
            ])

        self.a6 = _FakeA6(
            catalog=[_a6_model('gemini-3.8-flash')],
            translation='මෙය සත්යාපනය කළ සිංහල පරිවර්තනයක්.',
        )
        self.api = composer_api.ComposerAPI(
            repo_root=self.root,
            upload_root=self.uploads,
            token_provider=lambda: 'fake-token',
            voice_cache_ttl=0,
            narration_script=self.script,
            process_factory=factory,
            process_check=lambda pid: False,
            a6_token_provider=lambda: 'fake-a6-token',
            a6_opener=self.a6,
        )
        self.source = self.api.save_narration_source({
            'project': 'film',
            'text': 'First sentence with enough words to stand alone.\n\n'
                    'Second sentence with enough words to stand alone.',
        })['source']
        self.server = serve.make_server(port=0, directory=self.site, bind='127.0.0.1', api=self.api)
        self.http_thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.http_thread.start()
        self.addCleanup(self.stop_http)
        self.port = self.server.server_address[1]
        self.origin = f'http://127.0.0.1:{self.port}'

    def stop_http(self):
        self.server.shutdown()
        self.server.server_close()
        self.http_thread.join(5)

    def request(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection('127.0.0.1', self.port, timeout=10)
        try:
            request_headers = {'Host': f'127.0.0.1:{self.port}'}
            request_headers.update(headers or {})
            connection.request(method, path, body=body, headers=request_headers)
            response = connection.getresponse()
            data = response.read()
            return response.status, {key.lower(): value for key, value in response.getheaders()}, data
        finally:
            connection.close()

    def narration_payload(self):
        return {
            'project': 'film',
            'sourceRevision': self.source['revision'],
            'voice': {'id': 'clone_2698781', 'name': 'Aaron Ralby'},
            'noAsr': True,
            'confirm': {
                'sentences': len(self.source['lines']),
                'voiceId': 'clone_2698781',
                'voiceName': 'Aaron Ralby',
            },
        }

    def post_headers(self, token=True, origin=True, content_type='application/json'):
        headers = {}
        if origin:
            headers['Origin'] = self.origin
        if token:
            headers['X-Composer-Token'] = self.api.session_token
        if content_type is not None:
            headers['Content-Type'] = content_type
        return headers

    def test_projects_and_narration_are_local_read_only_json(self):
        status, headers, body = self.request('GET', '/api/composer/projects')
        self.assertEqual(status, 200)
        self.assertEqual(
            _json_body(body)['projects'],
            [{'slug': 'film', 'sentences': len(self.source['lines']), 'sourceSaved': True}],
        )
        self.assertNotIn('access-control-allow-origin', headers)
        status, headers, body = self.request('GET', '/api/composer/narration?project=film')
        self.assertEqual(status, 200)
        payload = _json_body(body)
        self.assertEqual([line['id'] for line in payload['lines']], [line['id'] for line in self.source['lines']])
        self.assertTrue(payload['source']['saved'])
        self.assertEqual(payload['status']['status'], 'idle')
        status, headers, body = self.request('GET', '/api/composer/narration/status?project=film')
        self.assertEqual(status, 200)
        self.assertEqual(_json_body(body)['status'], 'idle')
        self.assertNotIn(b'fake-token', body)

    def test_narration_start_keeps_token_origin_and_content_type_checks(self):
        body = json.dumps(self.narration_payload()).encode('utf-8')
        status, headers, data = self.request(
            'POST',
            '/api/composer/narration',
            body=body,
            headers=self.post_headers(token=False),
        )
        self.assertEqual(status, 403)
        status, headers, data = self.request(
            'POST',
            '/api/composer/narration',
            body=body,
            headers=self.post_headers(origin=False),
        )
        self.assertEqual(status, 403)
        status, headers, data = self.request(
            'POST',
            '/api/composer/narration',
            body=body,
            headers=self.post_headers(content_type='text/plain'),
        )
        self.assertEqual(status, 415)
        status, headers, data = self.request(
            'POST',
            '/api/composer/narration',
            body=b'not json',
            headers=self.post_headers(),
        )
        self.assertEqual(status, 400)
        self.assertEqual(self.commands, [])

    def test_narration_start_returns_202_and_durable_status(self):
        status, headers, data = self.request(
            'POST',
            '/api/composer/narration',
            body=json.dumps(self.narration_payload()).encode('utf-8'),
            headers=self.post_headers(),
        )
        self.assertEqual(status, 202)
        started = _json_body(data)
        self.assertEqual(started['sentenceCount'], len(self.source['lines']))
        self.assertNotIn(b'fake-token', data)
        deadline = time.time() + 5
        final = None
        while time.time() < deadline:
            status, headers, data = self.request('GET', '/api/composer/narration/status?project=film')
            final = _json_body(data)
            if final['status'] in ('completed', 'failed'):
                break
            time.sleep(0.01)
        self.assertIsNotNone(final)
        self.assertEqual(final['status'], 'completed')
        self.assertFalse(final['cancellable'])
        self.assertEqual(final['processed'], len(self.source['lines']))

    def test_source_save_requires_token_and_writes_only_source(self):
        body = json.dumps({'project': 'film', 'text': 'A new saved source with enough words to stand alone.'}).encode('utf-8')
        status, headers, data = self.request(
            'POST', '/api/composer/narration/source', body=body, headers=self.post_headers(token=False)
        )
        self.assertEqual(status, 403)
        status, headers, data = self.request(
            'POST', '/api/composer/narration/source', body=body, headers=self.post_headers()
        )
        self.assertEqual(status, 200)
        payload = _json_body(data)
        self.assertTrue(payload['source']['saved'])
        self.assertTrue((self.project / 'voice' / 'source.json').is_file())
        self.assertFalse((self.project / 'voice' / 'composer-lines.json').exists())

    def test_translation_catalog_and_translate_stay_loopback_and_private(self):
        status, headers, body = self.request('GET', '/api/composer/narration/translation')
        self.assertEqual(status, 200)
        payload = _json_body(body)
        self.assertTrue(payload['available'])
        self.assertEqual(payload['defaultModel'], 'gemini-3.8-flash')
        self.assertEqual(payload['languages'], [{'id': 'si', 'name': 'Sinhala'}])
        self.assertNotIn(b'fake-a6-token', body)
        self.assertNotIn('access-control-allow-origin', headers)
        before = len(self.a6.requests)
        status, headers, body = self.request('GET', '/api/composer/narration/translation?refresh=1')
        self.assertEqual(status, 200)
        self.assertGreater(len(self.a6.requests), before)

        request_body = json.dumps({
            'text': 'A short English voice-over with enough words to translate.',
            'model': 'gemini-3.8-flash',
            'language': 'si',
        }).encode('utf-8')
        status, headers, data = self.request(
            'POST',
            '/api/composer/narration/translate',
            body=request_body,
            headers=self.post_headers(token=False),
        )
        self.assertEqual(status, 403)
        status, headers, data = self.request(
            'POST',
            '/api/composer/narration/translate',
            body=request_body,
            headers=self.post_headers(),
        )
        self.assertEqual(status, 200)
        result = _json_body(data)
        self.assertEqual(result['translation'], 'මෙය සත්යාපනය කළ සිංහල පරිවර්තනයක්.')
        self.assertEqual(result['model'], 'gemini-3.8-flash')
        self.assertNotIn(b'fake-a6-token', data)
        self.assertFalse((self.project / 'voice' / 'composer-lines.json').exists())
        saved = json.loads((self.project / 'voice' / 'source.json').read_text(encoding='utf-8'))
        self.assertEqual(saved['text'], self.source['text'])

    def test_translate_route_returns_line_mapped_segments_without_the_token(self):
        self.a6.translation = json.dumps(
            [
                {'id': self.source['lines'][0]['id'], 'text': 'පළමු වාක්‍යය.'},
                {'id': self.source['lines'][1]['id'], 'text': 'දෙවන වාක්‍යය.'},
            ],
            ensure_ascii=False,
        )
        request_body = json.dumps({
            'text': self.source['text'],
            'lines': self.source['lines'],
            'model': 'gemini-3.8-flash',
            'language': 'si',
        }).encode('utf-8')
        status, headers, data = self.request(
            'POST',
            '/api/composer/narration/translate',
            body=request_body,
            headers=self.post_headers(),
        )
        self.assertEqual(status, 200)
        result = _json_body(data)
        self.assertEqual(
            [segment['id'] for segment in result['segments']],
            [line['id'] for line in self.source['lines']],
        )
        self.assertEqual(result['alignment'], 'line')
        self.assertEqual(result['segments'][1]['text'], 'දෙවන වාක්‍යය.')
        self.assertNotIn(b'fake-a6-token', data)

    def test_stop_requires_token_and_a_running_job(self):
        status, headers, data = self.request('GET', '/api/composer/narration/stop?project=film')
        self.assertEqual(status, 404)
        status, headers, data = self.request(
            'POST', '/api/composer/narration/stop', body=json.dumps({'project': 'film'}).encode('utf-8'), headers=self.post_headers(token=False)
        )
        self.assertEqual(status, 403)
        status, headers, data = self.request(
            'POST', '/api/composer/narration/stop', body=json.dumps({'project': 'film'}).encode('utf-8'), headers=self.post_headers()
        )
        self.assertEqual(status, 409)

    def test_takes_and_audio_are_read_only_local_json(self):
        out = self.project / 'voice' / 'out'
        out.mkdir(parents=True, exist_ok=True)
        line_id = self.source['lines'][0]['id']
        (out / f'{line_id}.wav').write_bytes(b'RIFF' + b'\x00' * 60)
        (out / 'dur.json').write_text(json.dumps({line_id: 0.75}), encoding='utf-8')
        status, headers, data = self.request('GET', '/api/composer/narration/takes?project=film')
        self.assertEqual(status, 200)
        payload = _json_body(data)
        self.assertTrue(payload['lines'][0]['audio'])
        self.assertEqual(payload['lines'][0]['duration'], 0.75)
        self.assertNotIn(b'fake-token', data)
        status, headers, data = self.request(
            'GET', f'/api/composer/narration/audio?project=film&id={urllib.parse.quote(line_id)}'
        )
        self.assertEqual(status, 200)
        self.assertEqual(headers['content-type'], 'audio/wav')
        self.assertGreaterEqual(len(data), 64)
        status, headers, data = self.request(
            'GET',
            f'/api/composer/narration/audio?project=film&id={urllib.parse.quote(line_id)}',
            headers={'Range': 'bytes=0-9'},
        )
        self.assertEqual(status, 206)
        self.assertEqual(len(data), 10)
        status, headers, data = self.request('GET', '/api/composer/narration/audio?project=film&id=missing')
        self.assertEqual(status, 404)

    def test_studio_records_version_without_overwrite_and_refresh(self):
        body = json.dumps({
            'project': 'film',
            'kind': 'channel',
            'title': 'Channel research',
            'text': 'First saved channel research.',
            'inputs': {
                'channelProfile': 'Garden Lab',
                'videoBrief': 'Tomatoes in buckets.',
                'competitorUrls': ['https://www.youtube.com/@one'],
                'thumbnailRefs': ['D:\\refs\\one.jpg'],
                'thumbnailAuthorized': False,
            },
        }).encode('utf-8')
        status, headers, data = self.request(
            'POST', '/api/composer/studio/records', body=body, headers=self.post_headers(token=False)
        )
        self.assertEqual(status, 403)
        status, headers, data = self.request(
            'POST', '/api/composer/studio/records', body=body, headers=self.post_headers()
        )
        self.assertEqual(status, 200)
        first = _json_body(data)['record']
        self.assertEqual(first['version'], 1)
        second_payload = json.loads(body)
        second_payload['text'] = 'Second saved channel research.'
        status, headers, data = self.request(
            'POST',
            '/api/composer/studio/records',
            body=json.dumps(second_payload).encode('utf-8'),
            headers=self.post_headers(),
        )
        self.assertEqual(status, 200)
        second = _json_body(data)['record']
        self.assertEqual(second['version'], 2)
        status, headers, data = self.request('GET', '/api/composer/studio/records?project=film')
        self.assertEqual(status, 200)
        listing = _json_body(data)
        self.assertEqual([item['version'] for item in listing['records']], [2, 1])
        self.assertEqual(listing['latest']['channel']['text'], 'Second saved channel research.')
        self.assertEqual(listing['counts']['channel'], 2)
        self.assertNotIn(b'fake-token', data)
        files = sorted((self.project / 'studio' / 'channel').glob('*.json'))
        self.assertEqual(len(files), 2)

    def test_studio_export_requires_approval_and_writes_the_narration_source(self):
        source_path = self.project / 'voice' / 'source.json'
        body = json.dumps({
            'project': 'film',
            'approved': True,
            'sentences': [
                {'id': 'l001', 'text': 'First complete sentence.'},
                {'id': 'l002', 'text': 'Second complete sentence.'},
            ],
            'approval': {'sentenceCount': 2},
        }).encode('utf-8')
        status, headers, data = self.request(
            'POST', '/api/composer/studio/export', body=body, headers=self.post_headers(token=False)
        )
        self.assertEqual(status, 403)
        self.assertFalse((self.project / 'voice' / 'composer-lines.json').exists())
        status, headers, data = self.request(
            'POST', '/api/composer/studio/export', body=body, headers=self.post_headers()
        )
        self.assertEqual(status, 200)
        exported = _json_body(data)
        self.assertEqual(exported['count'], 2)
        self.assertEqual(exported['sourceFile'], 'voice/source.json')
        self.assertEqual(exported['linesFile'], 'voice/composer-lines.json')
        lines = json.loads((self.project / 'voice' / 'composer-lines.json').read_text(encoding='utf-8'))
        self.assertEqual(lines, [
            {'id': 'l001', 'text': 'First complete sentence.'},
            {'id': 'l002', 'text': 'Second complete sentence.'},
        ])
        source = narration_source.canonical_source(
            json.loads(source_path.read_text(encoding='utf-8'))
        )
        self.assertEqual(source['lines'], lines)
        self.assertEqual(source['revision'], exported['revision'])
        unapproved = json.loads(body)
        unapproved['approved'] = False
        status, headers, data = self.request(
            'POST',
            '/api/composer/studio/export',
            body=json.dumps(unapproved).encode('utf-8'),
            headers=self.post_headers(),
        )
        self.assertEqual(status, 400)
        self.assertEqual(
            json.loads((self.project / 'voice' / 'composer-lines.json').read_text(encoding='utf-8')),
            lines,
        )
        bad = json.loads(body)
        bad['sentences'][0]['source'] = 'https://example.com'
        status, headers, data = self.request(
            'POST',
            '/api/composer/studio/export',
            body=json.dumps(bad).encode('utf-8'),
            headers=self.post_headers(),
        )
        self.assertEqual(status, 400)

    def test_studio_profile_pin_is_versioned_and_requires_token(self):
        body = json.dumps({
            'channelProfile': 'Garden Lab, pinned profile.',
        }).encode('utf-8')
        status, headers, data = self.request(
            'POST', '/api/composer/studio/profile', body=body, headers=self.post_headers(token=False)
        )
        self.assertEqual(status, 403)
        status, headers, data = self.request(
            'POST', '/api/composer/studio/profile', body=body, headers=self.post_headers()
        )
        self.assertEqual(status, 200)
        record = _json_body(data)['profile']
        self.assertEqual(record['kind'], 'profile')
        self.assertEqual(record['version'], 1)
        status, headers, data = self.request('GET', '/api/composer/studio/profile')
        self.assertEqual(status, 200)
        pinned = _json_body(data)['profile']
        self.assertEqual(pinned['text'], 'Garden Lab, pinned profile.')
        self.assertEqual(pinned['version'], 1)
        self.assertNotIn(b'fake-token', data)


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
        (self.site / 'compose').mkdir()
        (self.site / 'compose' / 'index.html').write_text('current composer html', encoding='utf-8')
        (self.site / 'assets').mkdir()
        (self.site / 'assets' / 'compose.css').write_text('/* current compose css */', encoding='utf-8')
        (self.site / 'assets' / 'studio.css').write_text('/* current studio css */', encoding='utf-8')
        (self.site / 'assets' / 'compose.js').write_bytes(b'export const current = true;\n')
        (self.site / 'assets' / 'studio.js').write_bytes(b"import './compose.js';\n")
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

    def test_editor_static_files_bypass_conditional_cache(self):
        future = 'Wed, 21 Oct 2099 07:28:00 GMT'
        expected = {
            '/compose/': 'current composer html',
            '/compose': 'current composer html',
            '/compose/index.html': 'current composer html',
            serve.PREFIX + 'compose/': 'current composer html',
            serve.PREFIX + 'compose/index.html?reload=1': 'current composer html',
            '/assets/compose.css?v=old': '/* current compose css */',
            serve.PREFIX + 'assets/studio.css?v=old': '/* current studio css */',
            '/assets/compose.js': 'export const current = true;\n',
            serve.PREFIX + 'assets/studio.js?reload=1': "import './compose.js';\n",
        }
        for path, body in expected.items():
            with self.subTest(path=path):
                status, headers, data = self.request(
                    'GET', path, headers={'If-Modified-Since': future}
                )
                self.assertEqual(status, 200)
                self.assertEqual(data.decode('utf-8'), body)
                self.assertEqual(headers.get('cache-control'), 'no-store')
                self.assertEqual(headers.get('x-content-type-options'), 'nosniff')

    def test_editor_static_head_and_other_static_caching(self):
        future = 'Wed, 21 Oct 2099 07:28:00 GMT'
        status, headers, body = self.request(
            'HEAD',
            serve.PREFIX + 'assets/compose.css?v=old',
            headers={'If-Modified-Since': future},
        )
        self.assertEqual(status, 200)
        self.assertEqual(body, b'')
        self.assertEqual(headers.get('cache-control'), 'no-store')
        self.assertEqual(headers.get('content-length'), str(len('/* current compose css */'.encode('utf-8'))))
        status, headers, body = self.request(
            'GET', '/media.bin', headers={'If-Modified-Since': future}
        )
        self.assertEqual(status, 304)
        self.assertEqual(body, b'')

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


class StudioStoreTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.uploads = self.root / 'videos'
        self.project = self.uploads / 'film'
        (self.project / 'assets').mkdir(parents=True)
        self.commands = []
        self.api = self.make_api()

    def make_api(self):
        def factory(command, **kwargs):
            self.commands.append((command, kwargs))
            return _FakeNarrationProcess()

        return composer_api.ComposerAPI(
            repo_root=self.root,
            upload_root=self.uploads,
            token_provider=lambda: 'fake-token',
            voice_cache_ttl=0,
            process_factory=factory,
            process_check=lambda pid: False,
        )

    def record(self, **overrides):
        payload = {
            'project': 'film',
            'kind': 'channel',
            'title': 'Channel research',
            'text': 'A channel research brief with evidence.',
            'inputs': {
                'channelProfile': 'Garden Lab',
                'videoBrief': 'Tomatoes in buckets.',
                'competitorUrls': ['https://www.youtube.com/@one', 'https://www.youtube.com/@two'],
                'thumbnailRefs': ['D:\\refs\\one.jpg'],
                'thumbnailAuthorized': False,
            },
        }
        payload.update(overrides)
        return payload

    def export(self, **overrides):
        payload = {
            'project': 'film',
            'approved': True,
            'sentences': [
                {'id': 'l001', 'text': 'First complete sentence.'},
                {'id': 'l002', 'text': 'Second complete sentence.'},
            ],
            'approval': {'sentenceCount': 2},
        }
        payload.update(overrides)
        return payload

    def test_records_are_append_only_and_survive_a_refresh(self):
        first = self.api.save_studio_record(self.record(text='Version one channel research.'))['record']
        second = self.api.save_studio_record(self.record(text='Version two channel research.'))['record']
        self.assertEqual(first['version'], 1)
        self.assertEqual(second['version'], 2)
        files = sorted((self.project / 'studio' / 'channel').glob('*.json'))
        self.assertEqual(len(files), 2)
        first_file = next(path for path in files if path.name.endswith(f"{first['id']}.json"))
        self.assertEqual(json.loads(first_file.read_text(encoding='utf-8'))['text'], 'Version one channel research.')
        refreshed = self.make_api().list_studio_records('film')
        self.assertEqual([item['version'] for item in refreshed['records']], [2, 1])
        self.assertEqual(refreshed['latest']['channel']['text'], 'Version two channel research.')
        self.assertEqual(refreshed['counts'], {'channel': 2})
        self.assertNotIn('fake-token', json.dumps(refreshed))

    def test_returned_results_are_saved_separately_from_handoff_prompts(self):
        prompt = 'Channel research handoff prompt for the agent.'
        result = 'Returned channel research with sources and retrieval dates.'
        record = self.api.save_studio_record(
            self.record(prompt=prompt, text=result)
        )['record']
        self.assertEqual(record['text'], result)
        self.assertEqual(record['prompt'], prompt)
        self.assertEqual(
            record['revision'], hashlib.sha256(result.encode('utf-8')).hexdigest()
        )
        stored = json.loads(
            next((self.project / 'studio' / 'channel').glob('*.json')).read_text(
                encoding='utf-8'
            )
        )
        self.assertEqual(stored['text'], result)
        self.assertEqual(stored['prompt'], prompt)
        listing = self.api.list_studio_records('film')
        self.assertEqual(listing['latest']['channel']['text'], result)
        self.assertEqual(listing['latest']['channel']['prompt'], prompt)

    def test_channel_research_reference_is_checked_and_round_trips(self):
        text = 'Saved competitor research with a recent and popular video mix.'
        revision = hashlib.sha256(text.encode('utf-8')).hexdigest()
        inputs = {
            'channelProfile': 'Garden Lab',
            'channelResearchId': 'rec_research1',
            'channelResearchVersion': 3,
            'channelResearchRevision': revision,
            'channelResearchText': text,
        }
        record = self.api.save_studio_record(
            self.record(kind='script', text='Clean narration.', inputs=inputs)
        )['record']
        self.assertEqual(record['inputs']['channelResearchId'], 'rec_research1')
        self.assertEqual(record['inputs']['channelResearchVersion'], 3)
        self.assertEqual(record['inputs']['channelResearchRevision'], revision)
        self.assertEqual(record['inputs']['channelResearchText'], text)
        bad = dict(inputs, channelResearchRevision='0' * 64)
        with self.assertRaises(composer_api.NarrationError) as error:
            self.api.save_studio_record(
                self.record(kind='script', text='Clean narration.', inputs=bad)
            )
        self.assertEqual(error.exception.status, 400)
        incomplete = {key: value for key, value in inputs.items() if key != 'channelResearchText'}
        with self.assertRaises(composer_api.NarrationError) as error:
            self.api.save_studio_record(
                self.record(kind='script', text='Clean narration.', inputs=incomplete)
            )
        self.assertEqual(error.exception.status, 400)

    def test_script_and_evidence_records_are_independent(self):
        script = self.api.save_studio_record(
            self.record(kind='script', title='Script research', text='Clean narration.')
        )['record']
        evidence = self.api.save_studio_record(
            self.record(
                kind='evidence',
                title='Evidence appendix',
                text='Claim | Verified | Source | Retrieved',
            )
        )['record']
        self.assertEqual(script['version'], 1)
        self.assertEqual(evidence['version'], 1)
        listing = self.api.list_studio_records('film')
        self.assertEqual(listing['counts'], {'script': 1, 'evidence': 1})
        self.assertEqual(listing['latest']['script']['text'], 'Clean narration.')
        self.assertEqual(
            listing['latest']['evidence']['text'],
            'Claim | Verified | Source | Retrieved',
        )

    def test_profile_reference_must_match_the_saved_profile_text(self):
        profile = 'Garden Lab, pinned profile.'
        revision = hashlib.sha256(profile.encode('utf-8')).hexdigest()
        record = self.api.save_studio_record(
            self.record(
                inputs={
                    'channelProfile': profile,
                    'channelProfileId': 'rec_abc12345',
                    'channelProfileVersion': 2,
                    'channelProfileRevision': revision,
                }
            )
        )['record']
        self.assertEqual(record['inputs']['channelProfileRevision'], revision)
        bad = {
            'channelProfile': profile + ' Edited without pinning.',
            'channelProfileId': 'rec_abc12345',
            'channelProfileVersion': 2,
            'channelProfileRevision': revision,
        }
        with self.assertRaises(composer_api.NarrationError) as error:
            self.api.save_studio_record(self.record(inputs=bad))
        self.assertEqual(error.exception.status, 400)

    def test_record_inputs_preserve_and_bound_the_runtime_target(self):
        record = self.api.save_studio_record(
            self.record(
                inputs={'channelProfile': 'Garden Lab', 'runtimeTarget': '9 minutes'}
            )
        )['record']
        self.assertEqual(record['inputs']['runtimeTarget'], '9 minutes')
        with self.assertRaises(composer_api.NarrationError) as error:
            self.api.save_studio_record(
                self.record(
                    inputs={
                        'channelProfile': 'Garden Lab',
                        'runtimeTarget': 'x' * 201,
                    }
                )
            )
        self.assertEqual(error.exception.status, 400)

    def test_versions_are_independent_per_kind(self):
        self.api.save_studio_record(self.record())
        script = self.api.save_studio_record(self.record(kind='script', title='Script research', text='Narration plan.'))['record']
        metadata = self.api.save_studio_record(self.record(kind='metadata', title='Metadata research', text='Metadata plan.'))['record']
        self.assertEqual(script['version'], 1)
        self.assertEqual(metadata['version'], 1)
        listing = self.api.list_studio_records('film')
        self.assertEqual(listing['counts'], {'channel': 1, 'script': 1, 'metadata': 1})
        self.assertEqual(listing['latest']['script']['text'], 'Narration plan.')

    def test_unicode_record_is_listable_and_versioning_does_not_overwrite(self):
        text = 'සිංහල පරිවර්තනය ' * 12000
        self.assertLessEqual(len(text), composer_api.STUDIO_MAX_TEXT_CHARS)
        first = self.api.save_studio_record(self.record(text=text))['record']
        self.assertEqual(first['version'], 1)
        listing = self.api.list_studio_records('film')
        listed = next(item for item in listing['records'] if item['id'] == first['id'])
        self.assertEqual(listed['text'], text.strip())
        self.assertEqual(listing['latest']['channel']['id'], first['id'])
        second = self.api.save_studio_record(self.record(text='Second channel research.'))['record']
        self.assertEqual(second['version'], 2)
        files = sorted((self.project / 'studio' / 'channel').glob('*.json'))
        self.assertEqual(len(files), 2)
        first_file = next(path for path in files if path.name.endswith(f"{first['id']}.json"))
        self.assertEqual(json.loads(first_file.read_text(encoding='utf-8'))['text'], text.strip())

    def test_profile_is_pinned_independently_of_video_projects(self):
        first = self.api.save_studio_profile({
            'channelProfile': 'Garden Lab, first profile.',
        })['profile']
        second = self.api.save_studio_profile({
            'channelProfile': 'Garden Lab, refined profile.',
        })['profile']
        self.assertEqual(first['kind'], 'profile')
        self.assertEqual(first['version'], 1)
        self.assertEqual(second['version'], 2)
        pinned = self.api.get_studio_profile()
        self.assertEqual(pinned['profile']['text'], 'Garden Lab, refined profile.')
        self.assertEqual(pinned['profile']['version'], 2)
        files = sorted((self.uploads / '.studio' / 'channel').glob('*.json'))
        self.assertEqual(len(files), 2)
        first_file = next(path for path in files if path.name.endswith(f"{first['id']}.json"))
        self.assertEqual(
            json.loads(first_file.read_text(encoding='utf-8'))['text'],
            'Garden Lab, first profile.',
        )
        projects = self.api.list_projects()['projects']
        self.assertNotIn('studio', [project['slug'] for project in projects])
        with self.assertRaises(composer_api.NarrationError) as error:
            self.api.save_studio_profile({'channelProfile': '   '})
        self.assertEqual(error.exception.status, 400)
        with self.assertRaises(composer_api.NarrationError) as error:
            self.api.save_studio_profile({'channelProfile': 'ok', 'extra': True})
        self.assertEqual(error.exception.status, 400)

    def test_record_inputs_preserve_pinned_channel_profile_identity(self):
        revision = hashlib.sha256(b'Garden Lab').hexdigest()
        payload = self.record(inputs={
            'channelProfile': 'Garden Lab',
            'channelProfileId': 'rec_abc12345',
            'channelProfileVersion': 2,
            'channelProfileRevision': revision,
        })
        record = self.api.save_studio_record(payload)['record']
        self.assertEqual(record['inputs']['channelProfileId'], 'rec_abc12345')
        self.assertEqual(record['inputs']['channelProfileVersion'], 2)
        self.assertEqual(record['inputs']['channelProfileRevision'], revision)

    def test_records_reject_unsupported_structure_and_secrets(self):
        cases = [
            self.record(kind='video'),
            self.record(extra='unsupported'),
            self.record(inputs={'unknown': 'value'}),
            self.record(inputs={'channelProfile': 'ok', 'competitorUrls': 'not a list'}),
            self.record(inputs={'channelProfile': 'ok', 'imageReferenceAuthorized': 'yes'}),
            self.record(inputs={'channelProfile': 'ok', 'imageReference': 'x' * 2049}),
            self.record(text='AI33_API=super-secret-value'),
            self.record(text='A6_API=super-secret-value'),
            self.record(inputs={'channelProfile': 'A6_API=super-secret-value'}),
            self.record(inputs={'imageReference': 'A6_API=super-secret-value'}),
            self.record(inputs={'competitorUrls': ['A6_API=super-secret-value']}),
            self.record(text='Bearer abcdefghijklmnopqrstuvwxyz012345'),
            self.record(title='x' * 201),
            self.record(text=''),
        ]
        for payload in cases:
            with self.subTest(payload=payload):
                with self.assertRaises(composer_api.NarrationError) as error:
                    self.api.save_studio_record(payload)
                self.assertEqual(error.exception.status, 400)
        self.assertFalse((self.project / 'studio').exists())

    def test_records_require_an_existing_safe_project(self):
        with self.assertRaises(composer_api.NarrationError) as error:
            self.api.save_studio_record(self.record(project='../escape'))
        self.assertEqual(error.exception.status, 400)
        with self.assertRaises(composer_api.NarrationError) as error:
            self.api.save_studio_record(self.record(project='missing'))
        self.assertEqual(error.exception.status, 404)

    def test_video_project_named_studio_stays_reachable(self):
        (self.uploads / 'studio').mkdir(exist_ok=True)
        record = self.api.save_studio_record(
            self.record(project='studio', text='A video project named studio.')
        )['record']
        self.assertEqual(record['version'], 1)
        listing = self.api.list_studio_records('studio')
        self.assertEqual(listing['latest']['channel']['text'], 'A video project named studio.')
        projects = self.api.list_projects()['projects']
        self.assertIn('studio', [project['slug'] for project in projects])

    @unittest.skipUnless(hasattr(os, 'symlink'), 'symlinks unavailable')
    def test_studio_directory_symlink_is_rejected(self):
        outside = self.root / 'outside'
        outside.mkdir()
        try:
            os.symlink(outside, self.project / 'studio', target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest('symlink creation not permitted')
        with self.assertRaises(composer_api.NarrationError):
            self.api.save_studio_record(self.record())
        self.assertEqual(list(outside.iterdir()), [])

    def test_export_writes_the_approved_narration_source_and_derived_lines(self):
        result = self.api.export_approved_script(self.export())
        self.assertEqual(result['count'], 2)
        self.assertEqual(result['sourceFile'], 'voice/source.json')
        self.assertEqual(result['linesFile'], 'voice/composer-lines.json')
        path = self.project / 'voice' / 'composer-lines.json'
        lines = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual(lines, [
            {'id': 'l001', 'text': 'First complete sentence.'},
            {'id': 'l002', 'text': 'Second complete sentence.'},
        ])
        self.assertTrue(all(list(item) == ['id', 'text'] for item in lines))
        source_path = self.project / 'voice' / 'source.json'
        source_record = json.loads(source_path.read_text(encoding='utf-8'))
        source = narration_source.canonical_source(source_record)
        self.assertEqual(source['revision'], result['revision'])
        self.assertEqual(source['lines'], lines)
        self.assertEqual(source['text'], 'First complete sentence. Second complete sentence.')
        self.assertNotIn('source', source_record['lines'][0])
        self.assertNotIn('metadata', source_record['lines'][0])
        self.assertFalse((self.project / 'voice' / 'out').exists())
        self.assertEqual(self.commands, [])

    def test_export_collapses_whitespace_before_checking_the_line_limits(self):
        result = self.api.export_approved_script(
            self.export(
                sentences=[{'id': 'l001', 'text': '  One   sentence\nwith a break.  '}],
                approval={'sentenceCount': 1},
            )
        )
        self.assertEqual(result['count'], 1)
        source = json.loads(
            (self.project / 'voice' / 'source.json').read_text(encoding='utf-8')
        )
        self.assertEqual(source['lines'][0]['text'], 'One sentence with a break.')
        padded = self.api.export_approved_script(
            self.export(
                sentences=[{'id': 'l001', 'text': f"a{' ' * 5000}b."}],
                approval={'sentenceCount': 1},
            )
        )
        self.assertEqual(padded['count'], 1)

    def test_export_requires_explicit_approval_and_an_exact_count(self):
        voice_dir = self.project / 'voice'
        for payload in (
            self.export(approved=False),
            self.export(approved='yes'),
            {key: value for key, value in self.export().items() if key != 'approved'},
            {key: value for key, value in self.export().items() if key != 'approval'},
            self.export(approval={'sentenceCount': 1}),
            self.export(approval={'sentenceCount': 2, 'extra': True}),
        ):
            with self.subTest(payload=payload):
                with self.assertRaises(composer_api.NarrationError) as error:
                    self.api.export_approved_script(payload)
                self.assertEqual(error.exception.status, 400)
                self.assertFalse((voice_dir / 'composer-lines.json').exists())
                self.assertFalse((voice_dir / 'source.json').exists())

    def test_export_rejects_invalid_or_unsupported_sentences(self):
        cases = [
            self.export(sentences=[]),
            self.export(sentences='not a list'),
            self.export(sentences=[{'id': 'l001', 'text': 'One.', 'source': 'https://example.com'}]),
            self.export(sentences=[{'id': 'l001', 'text': 'One.', 'metadata': {'title': 'A'}}]),
            self.export(sentences=[{'id': 'l001', 'text': 'One.', 'speed': 1.1}]),
            self.export(sentences=[{'id': '../escape', 'text': 'One.'}]),
            self.export(sentences=[{'id': 'l001', 'text': '   '}]),
            self.export(sentences=[{'id': 'l001', 'text': 'One.'}, {'id': 'l001', 'text': 'Two.'}]),
            self.export(sentences=[{'id': 'l001'}]),
            self.export(extra='unsupported'),
        ]
        for payload in cases:
            with self.subTest(payload=payload):
                with self.assertRaises(composer_api.NarrationError) as error:
                    self.api.export_approved_script(payload)
                self.assertEqual(error.exception.status, 400)
        self.assertFalse((self.project / 'voice' / 'composer-lines.json').exists())
        self.assertFalse((self.project / 'voice' / 'source.json').exists())

    def test_export_is_bounded_by_line_and_total_limits(self):
        long_text = 'word ' * 801
        too_long = self.export(sentences=[{'id': 'l001', 'text': long_text}], approval={'sentenceCount': 1})
        with self.assertRaises(composer_api.NarrationError):
            self.api.export_approved_script(too_long)
        too_many = self.export(
            sentences=[{'id': f'l{index:03d}', 'text': 'One.'} for index in range(1, 502)],
            approval={'sentenceCount': 501},
        )
        with self.assertRaises(composer_api.NarrationError):
            self.api.export_approved_script(too_many)


if __name__ == '__main__':
    unittest.main()
