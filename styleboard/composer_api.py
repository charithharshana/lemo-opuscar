from __future__ import annotations

import http.client
import importlib.util
import ipaddress
import json
import os
import re
import secrets
import stat
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable, BinaryIO

AI33_BASE_URL = "https://api.ai33.pro"
AI33_VOICES_PATH = "/v3/voices"
VOICE_PAGE_SIZE = 100
VOICE_PAGE_LIMIT = 100
VOICE_CACHE_SECONDS = 300.0
VOICE_REQUEST_TIMEOUT = 30.0
VOICE_RESPONSE_LIMIT = 8 * 1024 * 1024
UPLOAD_LIMIT = 100 * 1024 * 1024
UPLOAD_CHUNK = 64 * 1024
FILENAME_BYTES = 160
PROJECT_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
VOICE_ID_RE = re.compile(r"^clone_[A-Za-z0-9._-]{1,128}$")
_BIDI_CONTROLS = frozenset("\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069")
_UNSAFE_WINDOWS = re.compile(
    r'[\x00-\x1f\x7f<>:"/\\|?*\u200e\u200f\u202a-\u202e\u2066-\u2069]'
)
_WINDOWS_RESERVED = frozenset(
    {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        "COM1",
        "COM2",
        "COM3",
        "COM4",
        "COM5",
        "COM6",
        "COM7",
        "COM8",
        "COM9",
        "LPT1",
        "LPT2",
        "LPT3",
        "LPT4",
        "LPT5",
        "LPT6",
        "LPT7",
        "LPT8",
        "LPT9",
    }
)

IMAGE_MODELS = (
    ("gpt-image-2.5", "GPT Image 2.5"),
    ("gpt-image-2.5-flare", "GPT Image 2.5 Flare"),
    ("gpt-image-2.5-sunburst", "GPT Image 2.5 Sunburst"),
    ("gpt-image-2.6-flare", "GPT Image 2.6 Flare"),
    ("gpt-image-2.6-sunburst", "GPT Image 2.6 Sunburst"),
)

_ENV_LOCK = threading.Lock()
_ENV_LOADED = set()


class AttachmentError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


class VoiceCatalogError(Exception):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect())


_SKILL_MARKER = Path(".kilo") / "skills" / "video-production" / "scripts" / "env_loader.py"


def _start_folder(start: Path | str | None) -> Path:
    if start is None:
        return Path(__file__).resolve().parent
    candidate = Path(start).expanduser().resolve()
    return candidate if candidate.is_dir() else candidate.parent


def find_repo_root(start: Path | str | None = None) -> Path:
    here = _start_folder(start)
    folders = (here, *here.parents)
    for folder in folders:
        if (folder / _SKILL_MARKER).is_file():
            return folder

    git_root: Path | None = None
    for folder in folders:
        has_git = (folder / ".git").exists()
        has_modules = (folder / "modules").is_dir()
        has_kilo = (folder / ".kilo").is_dir()
        if has_git and git_root is None:
            git_root = folder
        if (has_git and has_modules) or (has_kilo and (has_git or has_modules)):
            return folder
    if git_root is not None:
        return git_root
    for folder in folders:
        if (folder / "modules").is_dir():
            return folder
    return here.parent if here.name.lower() == "styleboard" else here


def _load_root_env(root: Path) -> None:
    loader_path = root / ".kilo" / "skills" / "video-production" / "scripts" / "env_loader.py"
    env_path = root / ".env"
    key = os.path.normcase(str(root))
    if key in _ENV_LOADED or not loader_path.is_file() or not env_path.is_file():
        return
    with _ENV_LOCK:
        if key in _ENV_LOADED:
            return
        try:
            spec = importlib.util.spec_from_file_location("_lemo_composer_env_loader", loader_path)
            if spec is None or spec.loader is None:
                return
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            module.load_env(env_path)
        except Exception:
            return
        _ENV_LOADED.add(key)


def read_ai33_token(root: Path) -> str:
    token = (os.environ.get("AI33_API") or "").strip()
    if token:
        return token
    _load_root_env(root)
    return (os.environ.get("AI33_API") or "").strip()


def image_models() -> list[dict[str, str]]:
    return [{"id": model_id, "name": name} for model_id, name in IMAGE_MODELS]


def _windows_reserved(name: str) -> bool:
    base = name.split(".", 1)[0].rstrip(" .").upper()
    return base in _WINDOWS_RESERVED


def _truncate_bytes(text: str, limit: int) -> str:
    return text.encode("utf-8")[:limit].decode("utf-8", "ignore")


def _truncate_filename(name: str) -> str:
    if len(name.encode("utf-8")) <= FILENAME_BYTES:
        return name
    stem, extension = os.path.splitext(name)
    extension = _truncate_bytes(extension, 24)
    budget = FILENAME_BYTES - len(extension.encode("utf-8"))
    stem = _truncate_bytes(stem, max(1, budget)).rstrip(" .")
    if not stem:
        stem = "attachment"
    return stem + extension


def sanitize_filename(value: str) -> str:
    if not isinstance(value, str) or not value or len(value) > 4096:
        return ""
    name = re.split(r"[\\/]", value)[-1].strip()
    if not name:
        return ""
    name = unicodedata.normalize("NFC", name)
    name = _UNSAFE_WINDOWS.sub("_", name).rstrip(" .")
    if name in ("", ".", ".."):
        return ""
    if name.startswith(".") or _windows_reserved(name):
        name = "_" + name
    name = _truncate_filename(name).rstrip(" .")
    if not name:
        return ""
    if name.startswith(".") or _windows_reserved(name):
        name = "_" + name
    return name


def validate_project(value: str) -> str:
    if not isinstance(value, str) or value != value.strip():
        raise AttachmentError("project name is invalid")
    if not PROJECT_RE.fullmatch(value) or value.endswith(".") or _windows_reserved(value):
        raise AttachmentError("project name is invalid")
    return value


def parse_attachment_query(query: str) -> tuple[str, str]:
    try:
        values = urllib.parse.parse_qs(
            query,
            keep_blank_values=True,
            strict_parsing=False,
            encoding="utf-8",
            errors="strict",
            max_num_fields=8,
        )
    except (ValueError, UnicodeError):
        raise AttachmentError("request parameters are invalid") from None

    def one(name: str) -> str:
        found = values.get(name)
        if not found or len(found) != 1 or found[0] == "":
            raise AttachmentError("request parameters are invalid")
        return found[0]

    return one("project"), one("filename")


def _request_json(url: str, token: str, timeout: float) -> dict[str, Any]:
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": "lemo-opuscar-composer/1",
            "xi-api-key": token,
        },
        method="GET",
    )
    try:
        with _OPENER.open(request, timeout=timeout) as response:
            status = int(getattr(response, "status", 200) or 200)
            body = response.read(VOICE_RESPONSE_LIMIT + 1)
    except urllib.error.HTTPError as error:
        code = int(error.code or 0)
        try:
            error.close()
        except Exception:
            pass
        if code in (401, 403):
            raise VoiceCatalogError(
                f"AI33 voice catalog rejected the configured token (HTTP {code})."
            ) from None
        if 300 <= code < 400:
            raise VoiceCatalogError("AI33 voice catalog returned an unexpected redirect.") from None
        raise VoiceCatalogError(f"AI33 voice catalog request failed (HTTP {code}).") from None
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError, ValueError, http.client.HTTPException):
        raise VoiceCatalogError("AI33 voice catalog is unreachable.") from None
    if status != 200:
        raise VoiceCatalogError(f"AI33 voice catalog request failed (HTTP {status}).")
    if len(body) > VOICE_RESPONSE_LIMIT:
        raise VoiceCatalogError("AI33 voice catalog returned an oversized response.")
    try:
        payload = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise VoiceCatalogError("AI33 voice catalog returned invalid JSON.") from None
    if not isinstance(payload, dict):
        raise VoiceCatalogError("AI33 voice catalog returned an unrecognized response.")
    return payload


def _voice_items(payload: dict[str, Any]) -> list[Any]:
    items: Any = payload.get("data")
    if items is None:
        items = payload.get("voices")
    if items is None:
        items = payload.get("items")
    if isinstance(items, dict):
        for key in ("items", "data", "voices"):
            if isinstance(items.get(key), list):
                items = items[key]
                break
    if not isinstance(items, list):
        raise VoiceCatalogError("AI33 voice catalog returned an unrecognized response.")
    return items


def _truthy(value: Any) -> bool:
    if value is True or value == 1:
        return True
    return isinstance(value, str) and value.strip().lower() == "true"


def _safe_voice_text(value: str) -> bool:
    return not any(unicodedata.category(char) in ("Cc", "Cs") or char in _BIDI_CONTROLS for char in value)


def fetch_clone_voices(
    token: str,
    base_url: str = AI33_BASE_URL,
    *,
    timeout: float = VOICE_REQUEST_TIMEOUT,
    page_limit: int = VOICE_PAGE_LIMIT,
) -> list[dict[str, str]]:
    base = (base_url or "").rstrip("/")
    parsed = urllib.parse.urlsplit(base)
    if (
        parsed.scheme not in ("http", "https")
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
    ):
        raise VoiceCatalogError("AI33 voice catalog is not configured.")

    voices: list[dict[str, str]] = []
    seen: set[str] = set()
    page = 1
    while True:
        if page > page_limit:
            raise VoiceCatalogError("AI33 voice catalog exceeded the page limit.")
        query = urllib.parse.urlencode(
            {"provider": "clone", "page": page, "page_size": VOICE_PAGE_SIZE}
        )
        payload = _request_json(f"{base}{AI33_VOICES_PATH}?{query}", token, timeout)
        items = _voice_items(payload)
        has_more = _truthy(payload.get("has_more"))
        total = payload.get("total")
        if isinstance(total, int) and not isinstance(total, bool) and total > page * VOICE_PAGE_SIZE:
            has_more = True
        if not items:
            if has_more:
                raise VoiceCatalogError("AI33 voice catalog pagination was incomplete.")
            break

        added = 0
        for item in items:
            if not isinstance(item, dict):
                continue
            voice_id = str(item.get("voice_id") or item.get("id") or "").strip()
            voice_name = str(item.get("name") or item.get("voice_name") or "").strip()
            if not voice_id or not voice_name:
                continue
            if not VOICE_ID_RE.fullmatch(voice_id) or not _safe_voice_text(voice_name):
                continue
            if len(voice_name) > 300:
                continue
            if voice_id in seen:
                continue
            seen.add(voice_id)
            voices.append({"id": voice_id, "name": voice_name})
            added += 1
        if added == 0:
            raise VoiceCatalogError("AI33 voice catalog returned an unrecognized response.")
        if not has_more and total is None and len(items) >= VOICE_PAGE_SIZE:
            has_more = True
        if not has_more:
            break
        page += 1
    return voices


def _norm(path: Path | str) -> str:
    return os.path.normcase(os.path.abspath(str(path)))


def _is_link(path: Path) -> bool:
    try:
        info = os.lstat(path)
    except OSError:
        return False
    if stat.S_ISLNK(info.st_mode):
        return True
    attributes = getattr(info, "st_file_attributes", 0)
    if attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400):
        return True
    try:
        checker = getattr(path, "is_junction", None)
        if checker is not None and checker():
            return True
    except OSError:
        pass
    return False


def _assert_inside(root: Path, target: Path) -> None:
    try:
        common = os.path.commonpath([_norm(root), _norm(target)])
    except ValueError:
        raise AttachmentError("upload directory is unavailable", 500) from None
    if common != _norm(root):
        raise AttachmentError("upload directory is unavailable", 500)


def _unlink(path: Path) -> None:
    try:
        path.unlink()
    except OSError:
        pass


def _normalize_host(host: str) -> str:
    try:
        return ipaddress.ip_address(host).compressed
    except ValueError:
        return host.lower()


def _is_loopback_host(host: str) -> bool:
    if not host:
        return False
    if host.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def is_loopback_bind(value: str) -> bool:
    if not isinstance(value, str):
        return False
    bind = value.strip()
    if bind.startswith("[") and bind.endswith("]"):
        bind = bind[1:-1]
    return _is_loopback_host(bind)


def _parse_host_header(value: str | None) -> tuple[str, int | None] | None:
    if not isinstance(value, str):
        return None
    if not value or value != value.strip() or any(char in value for char in "\r\n\t "):
        return None
    try:
        parsed = urllib.parse.urlsplit("//" + value)
        port = parsed.port
    except ValueError:
        return None
    if (
        parsed.scheme
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path
        or parsed.query
        or parsed.fragment
        or not parsed.hostname
    ):
        return None
    return parsed.hostname, port


def _port_or_default(port: int | None) -> int:
    return 80 if port is None else port


def host_header_allowed(value: str | None, server_port: int) -> bool:
    parsed = _parse_host_header(value)
    if parsed is None:
        return False
    host, port = parsed
    return _port_or_default(port) == server_port and _is_loopback_host(host)


def origin_allowed(origin: str | None, host_header: str | None, server_port: int) -> bool:
    if not isinstance(origin, str) or not origin:
        return False
    try:
        parsed = urllib.parse.urlsplit(origin)
        port = parsed.port
    except ValueError:
        return False
    if (
        parsed.scheme != "http"
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path
        or parsed.query
        or parsed.fragment
        or not parsed.hostname
    ):
        return False
    if _port_or_default(port) != server_port or not _is_loopback_host(parsed.hostname):
        return False
    host = _parse_host_header(host_header)
    if host is None:
        return False
    host_name, host_port = host
    if _port_or_default(host_port) != server_port:
        return False
    return _normalize_host(parsed.hostname) == _normalize_host(host_name)


class ComposerAPI:
    def __init__(
        self,
        *,
        repo_root: Path | str | None = None,
        upload_root: Path | str | None = None,
        ai33_base_url: str = AI33_BASE_URL,
        token_provider: Callable[[], str] | None = None,
        voice_cache_ttl: float = VOICE_CACHE_SECONDS,
        clock: Callable[[], float] | None = None,
        max_upload_bytes: int = UPLOAD_LIMIT,
        voice_timeout: float = VOICE_REQUEST_TIMEOUT,
        voice_page_limit: int = VOICE_PAGE_LIMIT,
    ):
        self.repo_root = Path(repo_root).expanduser().resolve() if repo_root is not None else find_repo_root()
        root = upload_root if upload_root is not None else self.repo_root / "videos"
        self.upload_root = Path(os.path.abspath(os.path.expanduser(str(root))))
        self.ai33_base_url = ai33_base_url
        self.max_upload_bytes = int(max_upload_bytes)
        self.voice_cache_ttl = float(voice_cache_ttl)
        self.voice_timeout = float(voice_timeout)
        self.voice_page_limit = int(voice_page_limit)
        self._clock = clock or time.monotonic
        self._token_provider = token_provider or (lambda: read_ai33_token(self.repo_root))
        self._session_token = secrets.token_urlsafe(32)
        self._cache_lock = threading.Lock()
        self._cached_voices: list[dict[str, str]] | None = None
        self._cache_expires = 0.0

    @property
    def session_token(self) -> str:
        return self._session_token

    def _cached(self) -> list[dict[str, str]] | None:
        if self.voice_cache_ttl <= 0:
            return None
        with self._cache_lock:
            if self._cached_voices is None or self._clock() >= self._cache_expires:
                return None
            return [dict(voice) for voice in self._cached_voices]

    def _store(self, voices: list[dict[str, str]]) -> None:
        if self.voice_cache_ttl <= 0:
            return
        with self._cache_lock:
            self._cached_voices = [dict(voice) for voice in voices]
            self._cache_expires = self._clock() + self.voice_cache_ttl

    def catalog_payload(self) -> dict[str, Any]:
        models = image_models()
        cached = self._cached()
        if cached is not None:
            return {"voices": cached, "imageModels": models}
        try:
            token = (self._token_provider() or "").strip()
        except Exception:
            token = ""
        if not token:
            return {
                "voices": [],
                "imageModels": models,
                "errors": {"voices": "AI33_API is not set; the voice list is unavailable."},
            }
        try:
            voices = fetch_clone_voices(
                token,
                self.ai33_base_url,
                timeout=self.voice_timeout,
                page_limit=self.voice_page_limit,
            )
        except VoiceCatalogError as error:
            return {"voices": [], "imageModels": models, "errors": {"voices": str(error)}}
        except Exception:
            return {
                "voices": [],
                "imageModels": models,
                "errors": {"voices": "AI33 voice catalog is unavailable."},
            }
        self._store(voices)
        return {"voices": [dict(voice) for voice in voices], "imageModels": models}

    def _prepare_root(self) -> Path:
        root = self.upload_root
        try:
            if os.path.lexists(root):
                if _is_link(root) or not root.is_dir():
                    raise AttachmentError("upload directory is unavailable", 500)
            else:
                if _is_link(root.parent) or not root.parent.is_dir():
                    raise AttachmentError("upload directory is unavailable", 500)
                try:
                    root.mkdir(mode=0o700)
                except FileExistsError:
                    pass
            if _is_link(root) or not root.is_dir():
                raise AttachmentError("upload directory is unavailable", 500)
            parent = root.parent.resolve(strict=True)
            real = root.resolve(strict=True)
            expected = parent / root.name
            if _norm(real) != _norm(expected):
                raise AttachmentError("upload directory is unavailable", 500)
            return real
        except AttachmentError:
            raise
        except OSError:
            raise AttachmentError("upload directory is unavailable", 500) from None

    def _prepare_subdir(self, parent: Path, name: str) -> Path:
        path = parent / name
        try:
            if os.path.lexists(path):
                if _is_link(path) or not path.is_dir():
                    raise AttachmentError("upload directory is unavailable", 500)
            else:
                try:
                    path.mkdir(mode=0o700)
                except FileExistsError:
                    pass
            if _is_link(path) or not path.is_dir():
                raise AttachmentError("upload directory is unavailable", 500)
            real = path.resolve(strict=True)
            if _norm(real) != _norm(path):
                raise AttachmentError("upload directory is unavailable", 500)
            _assert_inside(parent, real)
            return real
        except AttachmentError:
            raise
        except OSError:
            raise AttachmentError("upload directory is unavailable", 500) from None

    def _open_unique(self, assets: Path, name: str) -> tuple[str, Path, int]:
        stem, extension = os.path.splitext(name)
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
        for index in range(0, 1000):
            candidate = name if index == 0 else f"{stem}-{index}{extension}"
            path = assets / candidate
            try:
                descriptor = os.open(path, flags, 0o600)
            except FileExistsError:
                continue
            except OSError:
                raise AttachmentError("could not store attachment", 500) from None
            return candidate, path, descriptor
        raise AttachmentError("could not choose a unique filename", 500)

    def _copy(self, stream: BinaryIO, descriptor: int, length: int) -> None:
        handle = os.fdopen(descriptor, "wb")
        try:
            remaining = length
            while remaining:
                try:
                    chunk = stream.read(min(UPLOAD_CHUNK, remaining))
                except OSError:
                    raise AttachmentError("upload was interrupted") from None
                if not chunk:
                    raise AttachmentError("upload ended early")
                if not isinstance(chunk, (bytes, bytearray)) or len(chunk) > remaining:
                    raise AttachmentError("upload was invalid")
                try:
                    handle.write(chunk)
                except OSError:
                    raise AttachmentError("could not store attachment", 500) from None
                remaining -= len(chunk)
            try:
                handle.flush()
                os.fsync(handle.fileno())
            except OSError:
                raise AttachmentError("could not store attachment", 500) from None
        finally:
            try:
                handle.close()
            except OSError:
                pass

    def save_attachment(
        self,
        project: str,
        filename: str,
        stream: BinaryIO,
        length: int,
    ) -> dict[str, Any]:
        if not isinstance(length, int) or isinstance(length, bool) or length <= 0:
            raise AttachmentError("attachment is empty")
        if length > self.max_upload_bytes:
            raise AttachmentError(
                f"attachment exceeds the {self.max_upload_bytes}-byte limit",
                413,
            )
        project = validate_project(project)
        name = sanitize_filename(filename)
        if not name:
            raise AttachmentError("filename is invalid")
        root = self._prepare_root()
        project_dir = self._prepare_subdir(root, project)
        assets = self._prepare_subdir(project_dir, "assets")
        _assert_inside(root, assets)
        if _is_link(project_dir) or _is_link(assets):
            raise AttachmentError("upload directory is unavailable", 500)
        candidate, path, descriptor = self._open_unique(assets, name)
        try:
            self._copy(stream, descriptor, length)
        except BaseException:
            _unlink(path)
            raise
        try:
            stored = path.resolve(strict=True)
        except OSError:
            _unlink(path)
            raise AttachmentError("could not store attachment", 500) from None
        try:
            _assert_inside(root, stored)
        except AttachmentError:
            _unlink(path)
            raise
        return {
            "name": candidate,
            "path": str(path),
            "size": length,
            "project": project,
        }
