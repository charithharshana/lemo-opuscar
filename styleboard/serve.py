# Local preview of the built site. Use this, not python3 -m http.server: films need byte ranges (http.server answers every request
# with the whole file, so a browser can't seek into a film it hasn't downloaded), any unknown address gets 404.html as on GitHub Pages,
# and the site's own path (/lemo-opuscar/…, from site_config.BASE_PATH) works too, which 404.html's <base> needs.
#   python3 styleboard/serve.py [port] [--dir _site] [--bind 127.0.0.1] [--open-browser]      (port 8000 by default)
import argparse, hmac, http.server, io, json, os, re, socket, sys, urllib.parse, webbrowser
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from site_config import BASE_PATH as PREFIX
import composer_api


def console_print(text):
    """Print to a console that may not encode the text (cp1252, an unusual path) without crashing."""
    try:
        print(text, flush=True)
    except UnicodeEncodeError:
        encoding = getattr(sys.stdout, 'encoding', None) or 'ascii'
        print(text.encode(encoding, 'backslashreplace').decode(encoding, 'replace'), flush=True)


class Handler(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path):                                         # the site's path on GitHub Pages works here too
        if path.startswith(PREFIX): path = path[len(PREFIX) - 1:]
        return super().translate_path(path)

    def send_head(self):
        rng = self.headers.get('Range')
        path = self.translate_path(self.path)
        nf = os.path.join(self.directory, '404.html')
        if not os.path.exists(path) and not os.path.exists(path.rstrip('/') + '/index.html') and os.path.exists(nf):
            with open(nf, 'rb') as handle:                                  # as GitHub Pages does: any unknown address gets 404.html
                body = handle.read()
            self.send_response(404); self.send_header('Content-Type', 'text/html; charset=utf-8'); self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            return io.BytesIO(body)
        if not rng or not os.path.isfile(path): return super().send_head()
        m = re.match(r'bytes=(\d*)-(\d*)$', rng.strip())
        size = os.path.getsize(path)
        if not m: return super().send_head()
        a, b = m.group(1), m.group(2)
        start, end = (int(a), int(b) if b else size - 1) if a else (max(0, size - int(b)), size - 1)
        if start >= size: self.send_error(416); return None
        end = min(end, size - 1)
        f = open(path, 'rb'); f.seek(start)
        self.send_response(206)
        self.send_header('Content-Type', self.guess_type(path))
        self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
        self.send_header('Content-Length', str(end - start + 1))
        self.send_header('Accept-Ranges', 'bytes')
        self.end_headers()
        self._left = end - start + 1
        return f

    def copyfile(self, src, dst):
        left = getattr(self, '_left', None)
        if left is None: return super().copyfile(src, dst)
        while left > 0:
            buf = src.read(min(1 << 16, left))
            if not buf: break
            try: dst.write(buf)
            except (BrokenPipeError, ConnectionResetError): break
            left -= len(buf)

    def end_headers(self):
        if not self.headers.get('Range'): self.send_header('Accept-Ranges', 'bytes')
        super().end_headers()

    def log_message(self, *a): pass


class ComposerHandler(Handler):
    def _composer_route(self):
        path = urllib.parse.urlsplit(self.path).path
        if path.startswith(PREFIX): path = path[len(PREFIX) - 1:]
        if path == '/api/composer' or path.startswith('/api/composer/'):
            return path.rstrip('/')
        return None

    def _json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        if status >= 400 and self.command == 'POST': self.close_connection = True
        self.end_headers()
        try: self.wfile.write(body)
        except OSError: pass

    def do_GET(self):
        route = self._composer_route()
        if route is None: return super().do_GET()
        api = getattr(self.server, 'composer_api', None)
        if api is None: return self._json(404, {'error': 'composer API is unavailable'})
        if not composer_api.host_header_allowed(self.headers.get('Host'), self.server.server_port):
            return self._json(403, {'error': 'composer API is local-only'})
        origin = self.headers.get('Origin')
        if origin is not None and not composer_api.origin_allowed(
            origin, self.headers.get('Host'), self.server.server_port
        ):
            return self._json(403, {'error': 'request origin is not allowed'})
        fetch_site = (self.headers.get('Sec-Fetch-Site') or '').strip().lower()
        if fetch_site and fetch_site not in ('same-origin', 'none'):
            return self._json(403, {'error': 'request origin is not allowed'})
        if route == '/api/composer/catalog':
            try:
                payload = api.catalog_payload()
            except Exception:
                return self._json(500, {'error': 'voice catalog is unavailable'})
            return self._json(200, payload)
        if route == '/api/composer/session':
            return self._json(200, {'token': api.session_token})
        if route == '/api/composer/attachments':
            return self._json(405, {'error': 'method not allowed'})
        return self._json(404, {'error': 'not found'})

    def do_POST(self):
        route = self._composer_route()
        if route is None:
            self.send_error(501, "Unsupported method ('POST')")
            return
        api = getattr(self.server, 'composer_api', None)
        if api is None: return self._json(404, {'error': 'composer API is unavailable'})
        if route != '/api/composer/attachments':
            return self._json(405, {'error': 'method not allowed'})
        if not composer_api.host_header_allowed(self.headers.get('Host'), self.server.server_port):
            return self._json(403, {'error': 'composer API is local-only'})
        if not composer_api.origin_allowed(
            self.headers.get('Origin'), self.headers.get('Host'), self.server.server_port
        ):
            return self._json(403, {'error': 'request origin is not allowed'})
        token = self.headers.get('X-Composer-Token') or ''
        try:
            token_ok = hmac.compare_digest(token, api.session_token)
        except TypeError:
            token_ok = False
        if not token_ok: return self._json(403, {'error': 'composer token is invalid'})
        media_type = (self.headers.get('Content-Type') or '').split(';', 1)[0].strip().lower()
        if media_type != 'application/octet-stream':
            return self._json(415, {'error': 'content type must be application/octet-stream'})
        if self.headers.get('Transfer-Encoding') is not None:
            return self._json(411, {'error': 'content length is required'})
        lengths = self.headers.get_all('Content-Length') or []
        if not lengths:
            return self._json(411, {'error': 'content length is required'})
        if len(lengths) != 1:
            return self._json(400, {'error': 'content length is invalid'})
        try:
            length = int(lengths[0])
        except (TypeError, ValueError):
            return self._json(400, {'error': 'content length is invalid'})
        if length <= 0:
            return self._json(400, {'error': 'attachment is empty'})
        if length > api.max_upload_bytes:
            return self._json(413, {'error': 'attachment is too large'})
        try:
            project, filename = composer_api.parse_attachment_query(urllib.parse.urlsplit(self.path).query)
        except composer_api.AttachmentError as error:
            return self._json(error.status, {'error': error.message})
        try:
            result = api.save_attachment(project, filename, self.rfile, length)
        except composer_api.AttachmentError as error:
            return self._json(error.status, {'error': error.message})
        except Exception:
            return self._json(500, {'error': 'could not store attachment'})
        return self._json(200, result)

    def do_OPTIONS(self):
        if self._composer_route() is None:
            self.send_error(501, "Unsupported method ('OPTIONS')")
            return
        return self._json(405, {'error': 'method not allowed'})


class ComposerServer(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, handler, *, api=None):
        self.composer_api = api
        if ':' in address[0]:
            self.address_family = socket.AF_INET6
        super().__init__(address, handler)


def make_server(port=8000, directory='_site', bind='127.0.0.1', api=None, enable_composer=None):
    if enable_composer is None:
        enable_composer = composer_api.is_loopback_bind(bind)
    if not enable_composer:
        api = None
    elif api is None:
        api = composer_api.ComposerAPI()
    directory = os.path.abspath(directory)

    def handler(*args, **kwargs):
        return ComposerHandler(*args, directory=directory, **kwargs)

    return ComposerServer((bind, port), handler, api=api)


def browser_host(bind):
    host = (bind or '').strip()
    if host in ('', '0.0.0.0'):
        return '127.0.0.1'
    if host in ('::', '[::]'):
        return '[::1]'
    if ':' in host and not host.startswith('['):
        return f'[{host}]'
    return host


def browser_url(server, bind, path='/compose/'):
    if not path.startswith('/'):
        path = '/' + path
    return f'http://{browser_host(bind)}:{server.server_address[1]}{path}'


def open_preview(server, bind, path='/compose/'):
    url = browser_url(server, bind, path)
    try:
        webbrowser.open(url)
    except Exception:
        console_print(f'could not open the browser; open {url} yourself')
        return False
    return True


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('port', nargs='?', type=int, default=8000)
    ap.add_argument('--dir', default='_site', help='the built site (default: _site)')
    ap.add_argument('--bind', default='127.0.0.1')
    ap.add_argument('--open-browser', action='store_true',
                    help='open /compose/ once the server is listening')
    a = ap.parse_args(argv)
    d = os.path.abspath(a.dir)
    if not os.path.isfile(os.path.join(d, 'index.html')):
        console_print(f'serve.py: no index.html in {d} (python3 styleboard/build.py --site {a.dir} ...)')
        return 1
    server = make_server(port=a.port, directory=d, bind=a.bind)
    console_print(f'http://{a.bind}:{server.server_address[1]}/  (also {PREFIX})  -> {d}')
    if getattr(server, 'composer_api', None) is None:
        console_print('composer API disabled: --bind is not a loopback address')
    if a.open_browser:
        open_preview(server, a.bind)
    server.serve_forever()
    return 0


if __name__ == '__main__':
    sys.exit(main())
