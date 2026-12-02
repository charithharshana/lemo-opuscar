from __future__ import annotations

import datetime
import hashlib
import http.client
import importlib.util
import ipaddress
import json
import os
import re
import secrets
import socket
import stat
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable, BinaryIO

import narration_source

AI33_BASE_URL = "https://api.ai33.pro"
AI33_VOICES_PATH = "/v3/voices"
VOICE_PAGE_SIZE = 100
VOICE_PAGE_LIMIT = 100
VOICE_CACHE_SECONDS = 300.0
VOICE_REQUEST_TIMEOUT = 30.0
VOICE_RESPONSE_LIMIT = 8 * 1024 * 1024

A6_BASE_URL = "https://api.a6api.com/v1"
A6_MODELS_PATH = "/models"
A6_CHAT_PATH = "/chat/completions"
A6_REQUEST_TIMEOUT = 90.0
A6_RESPONSE_LIMIT = 4 * 1024 * 1024
A6_MODEL_CACHE_SECONDS = 600.0
A6_TRANSLATION_LANGUAGE = "si"
A6_TRANSLATION_LANGUAGE_NAME = "Sinhala"
A6_TRANSLATION_MAX_TOKENS = 65536
A6_TRANSLATION_MODELS = (
    ("gemini-3.9-flash", "Gemini 3.9 Flash"),
    ("gemini-3.8-flash", "Gemini 3.8 Flash"),
    ("gemini-3.7-flash", "Gemini 3.7 Flash"),
    ("gemini-3.6-flash", "Gemini 3.6 Flash"),
    ("gemini-4-hydrogen", "Gemini 4 Hydrogen"),
    ("gemini-4-neon", "Gemini 4 Neon"),
    ("gemini-4-carbon", "Gemini 4 Carbon"),
    ("gemini-4-argon", "Gemini 4 Argon"),
)
A6_OPENAI_ENDPOINT_TYPES = frozenset({"openai", "chat", "chat.completions"})
A6_TRANSLATION_SYSTEM_PROMPT = (
    "You translate English voice-over scripts into clear, simple, natural Sinhala. "
    "Keep the exact meaning, order, names, numbers, and paragraph breaks. "
    "Do not add or remove information, and do not add headings, notes, explanations, "
    "or quotation marks. Return only the Sinhala translation."
)
A6_TRANSLATION_LINE_SYSTEM_PROMPT = (
    "You translate English voice-over scripts into clear, simple, natural Sinhala, "
    "one line at a time. Keep the exact meaning, order, names, and numbers. Do not "
    "add or remove information, and do not add headings, notes, or explanations. "
    "You receive a JSON array of lines with stable ids. Return only a JSON array of "
    "objects in the same order with the same ids, each object shaped like "
    "{\"id\": \"...\", \"text\": \"Sinhala translation of exactly that line\"}. "
    "Never merge, split, reorder, or omit a line."
)
A6_TRANSLATION_LINE_USER_PROMPT = (
    "Translate each English line below into Sinhala. Return JSON only, as the array "
    "described in the system message."
)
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

DEFAULT_VOICE_NAME = "Aaron Ralby"
DEFAULT_VOICE_ID = "clone_2698781"
NARRATION_SCRIPT = (
    Path(".kilo") / "skills" / "video-production" / "scripts" / "tts_lines.py"
)
NARRATION_VOICE_DIR = "voice"
NARRATION_OUT_DIR = "out"
NARRATION_SOURCE_NAME = "source.json"
NARRATION_LINES_NAME = "composer-lines.json"
NARRATION_SEED_NAME = "lines.json"
NARRATION_STATUS_NAME = ".composer-job.json"
NARRATION_STOP_NAME = ".narration-stop"
NARRATION_MAX_LINES = 500
NARRATION_MAX_TEXT_CHARS = 4000
NARRATION_MAX_TOTAL_CHARS = 200000
NARRATION_BODY_LIMIT = 2 * 1024 * 1024
NARRATION_AUDIO_LIMIT = 64 * 1024 * 1024
NARRATION_LOG_LINES = 30
NARRATION_THROTTLE_SECONDS = 1.0
NARRATION_WRAPPER_ATTEMPTS = 2
NARRATION_RETRY_DELAY = 2.0
NARRATION_LINE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
NARRATION_PROGRESS_RE = re.compile(
    r"^([A-Za-z0-9][A-Za-z0-9._-]*)\t([0-9]+(?:\.[0-9]+)?)s\t"
    r"(generated|cached|reused|failed)(?:\tASR\s+(\S+))?.*$"
)
NARRATION_LINE_ERROR_RE = re.compile(
    r"^\s+([A-Za-z0-9][A-Za-z0-9._-]*)\s+\|\s+(.*)$"
)
NARRATION_STOPPED_RE = re.compile(r"^stopped\t([0-9]+)\t([0-9]+)$")
NARRATION_STATUSES = frozenset(
    {
        "idle",
        "queued",
        "running",
        "completed",
        "failed",
        "stopped",
        "interrupted",
        "orphaned",
        "unknown",
    }
)

STUDIO_DIR = "studio"
STUDIO_HANDOFF_KINDS = ("channel", "script", "metadata")
STUDIO_PROFILE_KIND = "profile"
STUDIO_KINDS = ("channel", "script", "evidence", "metadata")
STUDIO_PROFILE_OWNER = "__channel__"
STUDIO_PROFILE_ROOT = ".studio"
STUDIO_PROFILE_STORE = "channel"
STUDIO_KIND_TITLES = {
    "channel": "Channel research",
    "script": "Script research",
    "evidence": "Evidence appendix",
    "metadata": "Metadata research",
    "profile": "Channel profile",
}
STUDIO_MAX_RECORDS = 500
STUDIO_MAX_TITLE_CHARS = 200
STUDIO_MAX_TEXT_CHARS = 200000
STUDIO_MAX_PROMPT_CHARS = 200000
STUDIO_MAX_RUNTIME_CHARS = 200
STUDIO_MAX_RECORD_BYTES = 2000000
STUDIO_MAX_COMPETITORS = 12
STUDIO_MAX_THUMBNAILS = 20
STUDIO_MAX_URL_CHARS = 2048
STUDIO_MAX_PROFILE_CHARS = 8000
STUDIO_MAX_BRIEF_CHARS = 8000
STUDIO_MAX_IMAGE_REFERENCE_CHARS = 2048
STUDIO_SECRET_RE = re.compile(
    r"(?:AI33_API|A6_API(?:_KEY|_TOKEN)?|OPENAI_API_KEY|ANTHROPIC_API_KEY|GOOGLE_API_KEY|API_KEY|API-KEY|PASSWORD|SECRET|TOKEN)"
    r"\s*[=:]\s*\S+"
    r"|Bearer\s+[A-Za-z0-9._~+/-]{16,}"
    r"|sk-[A-Za-z0-9]{16,}",
    re.IGNORECASE,
)

_ENV_LOCK = threading.Lock()
_ENV_LOADED = set()


class AttachmentError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


class NarrationError(Exception):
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
WORKSPACE_ROOT_ENV = "LEMO_WORKSPACE_ROOT"


class WorkspaceRootError(RuntimeError):
    pass


def _workspace_root_from_env() -> Path | None:
    value = (os.environ.get(WORKSPACE_ROOT_ENV) or "").strip()
    if not value:
        return None
    message = f"{WORKSPACE_ROOT_ENV} must point to an existing workspace folder"
    try:
        candidate = Path(value).expanduser()
        if not candidate.is_dir():
            raise WorkspaceRootError(message)
        resolved = candidate.resolve(strict=True)
    except WorkspaceRootError:
        raise
    except (OSError, RuntimeError, ValueError):
        raise WorkspaceRootError(message) from None
    if not resolved.is_dir():
        raise WorkspaceRootError(message)
    return resolved


def _start_folder(start: Path | str | None) -> Path:
    if start is None:
        return Path(__file__).resolve().parent
    candidate = Path(start).expanduser().resolve()
    return candidate if candidate.is_dir() else candidate.parent


def _marker_root(here: Path) -> Path | None:
    for folder in (here, *here.parents):
        try:
            if (folder / _SKILL_MARKER).is_file():
                return folder
        except OSError:
            continue
    return None


def _fallback_root(here: Path) -> Path:
    folders = (here, *here.parents)
    git_root: Path | None = None
    for folder in folders:
        try:
            has_git = (folder / ".git").exists()
            has_modules = (folder / "modules").is_dir()
            has_kilo = (folder / ".kilo").is_dir()
        except OSError:
            continue
        if has_git and git_root is None:
            git_root = folder
        if (has_git and has_modules) or (has_kilo and (has_git or has_modules)):
            return folder
    if git_root is not None:
        return git_root
    for folder in folders:
        try:
            if (folder / "modules").is_dir():
                return folder
        except OSError:
            continue
    return here.parent if here.name.lower() == "styleboard" else here


def find_repo_root(start: Path | str | None = None) -> Path:
    explicit = _workspace_root_from_env()
    if explicit is not None:
        return explicit

    here = _start_folder(start)
    found = _marker_root(here)
    if found is not None:
        return found
    return _fallback_root(here)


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


def read_a6_token(root: Path) -> str:
    token = (os.environ.get("A6_API") or "").strip()
    if token:
        return token
    _load_root_env(root)
    return (os.environ.get("A6_API") or "").strip()


def _a6_endpoint_types(value: Any) -> set[str]:
    if isinstance(value, str):
        values = [value]
    elif isinstance(value, list):
        values = value
    else:
        return set()
    return {str(item).strip().lower() for item in values if str(item).strip()}


def _a6_translation_models(catalog: Any) -> list[dict[str, str]]:
    if not isinstance(catalog, list):
        return []
    available: set[str] = set()
    for item in catalog:
        if not isinstance(item, dict):
            continue
        model_id = str(item.get("id") or "").strip()
        if not model_id:
            continue
        endpoint_types = _a6_endpoint_types(item.get("supported_endpoint_types"))
        if not endpoint_types.intersection(A6_OPENAI_ENDPOINT_TYPES):
            continue
        available.add(model_id)
    return [
        {"id": model_id, "name": name}
        for model_id, name in A6_TRANSLATION_MODELS
        if model_id in available
    ]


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


def parse_narration_project_query(query: str) -> str:
    try:
        values = urllib.parse.parse_qs(
            query,
            keep_blank_values=True,
            strict_parsing=False,
            encoding="utf-8",
            errors="strict",
            max_num_fields=4,
        )
    except (ValueError, UnicodeError):
        raise NarrationError("request parameters are invalid") from None
    found = values.get("project")
    if not found or len(found) != 1 or not found[0]:
        raise NarrationError("request parameters are invalid")
    return found[0]


def parse_narration_audio_query(query: str) -> tuple[str, str]:
    try:
        values = urllib.parse.parse_qs(
            query,
            keep_blank_values=True,
            strict_parsing=False,
            encoding="utf-8",
            errors="strict",
            max_num_fields=6,
        )
    except (ValueError, UnicodeError):
        raise NarrationError("request parameters are invalid") from None
    project = values.get("project")
    line_id = values.get("id")
    if (
        not project
        or len(project) != 1
        or not project[0]
        or not line_id
        or len(line_id) != 1
        or not line_id[0]
    ):
        raise NarrationError("request parameters are invalid")
    return project[0], line_id[0]


def narration_now() -> str:
    return (
        datetime.datetime.now(datetime.timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )


def _normalize_narration_text(value: Any) -> str:
    if not isinstance(value, str):
        raise NarrationError("each sentence needs text")
    text = re.sub(r"\s+", " ", value.replace("\r\n", "\n").replace("\r", "\n")).strip()
    if not text:
        raise NarrationError("each sentence needs text")
    if len(text) > NARRATION_MAX_TEXT_CHARS:
        raise NarrationError(
            f"each sentence must be {NARRATION_MAX_TEXT_CHARS} characters or fewer"
        )
    for char in text:
        if unicodedata.category(char) in ("Cc", "Cs") or char in _BIDI_CONTROLS:
            raise NarrationError("sentence text contains unsupported characters")
    return text


def _safe_narration_line_id(value: Any) -> str:
    line_id = str(value or "").strip()
    if (
        not NARRATION_LINE_ID_RE.fullmatch(line_id)
        or line_id.endswith(".")
        or _windows_reserved(line_id)
    ):
        raise NarrationError(
            "each sentence id must be a safe file name (letters, digits, dot, dash, underscore)"
        )
    return line_id


def normalize_narration_lines(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        raise NarrationError("narration lines must be a list")
    if not value:
        raise NarrationError("add at least one sentence")
    if len(value) > NARRATION_MAX_LINES:
        raise NarrationError(f"a job may contain at most {NARRATION_MAX_LINES} sentences")
    lines: list[dict[str, Any]] = []
    seen: set[str] = set()
    total = 0
    for item in value:
        if not isinstance(item, dict):
            raise NarrationError("each narration line must be an object")
        line_id = _safe_narration_line_id(item.get("id"))
        if line_id in seen:
            raise NarrationError(f"duplicate sentence id: {line_id}")
        text = _normalize_narration_text(item.get("text"))
        total += len(text)
        if total > NARRATION_MAX_TOTAL_CHARS:
            raise NarrationError("the narration text is too long for one job")
        line: dict[str, Any] = {"id": line_id, "text": text}
        speed = item.get("speed")
        if speed is not None:
            if isinstance(speed, bool):
                raise NarrationError(f"sentence {line_id} has a non-numeric speed")
            try:
                speed = float(speed)
            except (TypeError, ValueError):
                raise NarrationError(f"sentence {line_id} has a non-numeric speed") from None
            if not 0.5 <= speed <= 1.5:
                raise NarrationError(f"sentence {line_id} speed must be between 0.5 and 1.5")
            line["speed"] = speed
        lines.append(line)
        seen.add(line_id)
    return lines


def _client_translation_lines(value: Any, text: str) -> list[dict[str, str]] | None:
    if not isinstance(value, list) or not value or len(value) > NARRATION_MAX_LINES:
        return None
    lines: list[dict[str, str]] = []
    seen: set[str] = set()
    total = 0
    for item in value:
        if not isinstance(item, dict):
            return None
        try:
            line_id = _safe_narration_line_id(item.get("id"))
        except NarrationError:
            return None
        raw_text = item.get("text")
        if not isinstance(raw_text, str) or not raw_text.strip():
            return None
        line_text = re.sub(r"\s+", " ", raw_text).strip()
        if len(line_text) > NARRATION_MAX_TEXT_CHARS or line_id in seen:
            return None
        seen.add(line_id)
        total += len(line_text)
        if total > NARRATION_MAX_TOTAL_CHARS:
            return None
        lines.append({"id": line_id, "text": line_text})
    joined = re.sub(r"\s+", " ", " ".join(line["text"] for line in lines)).strip()
    if joined != re.sub(r"\s+", " ", text).strip():
        return None
    return lines


def _translation_line_text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _translation_json(content: str) -> Any:
    value = content.strip()
    fenced = re.search(
        r"```[A-Za-z0-9_-]*\s*(.*?)```", value, re.DOTALL | re.IGNORECASE
    )
    if fenced:
        value = fenced.group(1).strip()
    try:
        return json.loads(value)
    except ValueError:
        pass
    for opener, closer in (("[", "]"), ("{", "}")):
        start = value.find(opener)
        end = value.rfind(closer)
        if 0 <= start < end:
            try:
                return json.loads(value[start : end + 1])
            except ValueError:
                continue
    return None


def _structured_translation_segments(
    value: Any, lines: list[dict[str, str]]
) -> tuple[list[dict[str, str]] | None, str]:
    payload = value
    if isinstance(payload, dict):
        for key in ("segments", "lines", "translations"):
            candidate = payload.get(key)
            if isinstance(candidate, list):
                payload = candidate
                break
        else:
            expected = {line["id"] for line in lines}
            if set(payload) == expected and all(
                _translation_line_text(item) for item in payload.values()
            ):
                return (
                    [
                        {"id": line["id"], "text": payload[line["id"]].strip()}
                        for line in lines
                    ],
                    "ids",
                )
            if any(
                key in payload for key in ("id", "text", "translation", "sinhala")
            ):
                payload = [payload]
    if not isinstance(payload, list) or not payload:
        return None, "none"
    if all(isinstance(item, str) for item in payload):
        if len(payload) != len(lines):
            return None, "none"
        segments = [
            {"id": line["id"], "text": item.strip()}
            for line, item in zip(lines, payload)
        ]
        if any(not segment["text"] for segment in segments):
            return None, "none"
        return segments, "order"
    if not all(isinstance(item, dict) for item in payload):
        return None, "none"
    ids = [str(item.get("id") or "").strip() for item in payload]
    if any(ids):
        if not all(ids):
            return None, "none"
        by_id: dict[str, str] = {}
        for item, line_id in zip(payload, ids):
            if line_id in by_id:
                return None, "none"
            text = _translation_line_text(
                item.get("text") or item.get("translation") or item.get("sinhala")
            )
            if not text:
                return None, "none"
            by_id[line_id] = text
        if set(by_id) != {line["id"] for line in lines}:
            return None, "none"
        return (
            [{"id": line["id"], "text": by_id[line["id"]]} for line in lines],
            "ids",
        )
    if len(payload) != len(lines):
        return None, "none"
    texts = [
        _translation_line_text(
            item.get("text") or item.get("translation") or item.get("sinhala")
        )
        for item in payload
    ]
    if any(not text for text in texts):
        return None, "none"
    return [
        {"id": line["id"], "text": text} for line, text in zip(lines, texts)
    ], "order"


def _translation_full_text(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, dict):
        for key in ("segments", "lines", "translations"):
            candidate = value.get(key)
            if isinstance(candidate, list):
                text = _translation_full_text(candidate)
                if text:
                    return text
        for key in ("text", "translation", "sinhala"):
            candidate = value.get(key)
            if isinstance(candidate, str):
                return candidate.strip()
        return ""
    if isinstance(value, list):
        parts = [_translation_full_text(item) for item in value]
        return "\n".join(part for part in parts if part)
    return ""


def _plain_translation_segments(
    content: str, lines: list[dict[str, str]]
) -> list[dict[str, str]]:
    parts = [part.strip() for part in content.splitlines() if part.strip()]
    if not parts or len(parts) != len(lines):
        return []
    return [
        {"id": line["id"], "text": part} for line, part in zip(lines, parts)
    ]


def normalize_narration_voice(value: Any) -> dict[str, str]:
    if not isinstance(value, dict):
        raise NarrationError("choose a voice for the narration job")
    voice_id = str(value.get("id") or "").strip()
    voice_name = str(value.get("name") or "").strip()
    if not voice_id or not voice_name:
        raise NarrationError("choose a voice for the narration job")
    if not VOICE_ID_RE.fullmatch(voice_id):
        raise NarrationError("the selected voice id is invalid")
    if len(voice_name) > 300 or not _safe_voice_text(voice_name):
        raise NarrationError("the selected voice name is invalid")
    if voice_name.casefold() == DEFAULT_VOICE_NAME.casefold():
        return {"id": DEFAULT_VOICE_ID, "name": DEFAULT_VOICE_NAME}
    if voice_id == DEFAULT_VOICE_ID:
        raise NarrationError("the default voice id must use its exact name")
    return {"id": voice_id, "name": voice_name}


def normalize_narration_confirmation(
    value: Any, lines: list[dict[str, Any]], voice: dict[str, str]
) -> None:
    if not isinstance(value, dict):
        raise NarrationError("explicit paid confirmation is required")
    sentences = value.get("sentences")
    if isinstance(sentences, bool) or not isinstance(sentences, int):
        raise NarrationError("explicit paid confirmation is required")
    if sentences != len(lines):
        raise NarrationError("the paid confirmation line count does not match")
    if str(value.get("voiceId") or "").strip() != voice["id"]:
        raise NarrationError("the paid confirmation voice id does not match")
    if str(value.get("voiceName") or "").strip() != voice["name"]:
        raise NarrationError("the paid confirmation voice name does not match")


def normalize_narration_ids(value: Any, label: str) -> list[str] | None:
    if value is None:
        return None
    if not isinstance(value, list):
        raise NarrationError(f"{label} must be a list of line ids")
    ids: list[str] = []
    seen: set[str] = set()
    for item in value:
        line_id = _safe_narration_line_id(item)
        if line_id in seen:
            continue
        seen.add(line_id)
        ids.append(line_id)
    if not ids:
        raise NarrationError(f"select at least one line for {label}")
    return ids


def _studio_has_secret(text: str) -> bool:
    return bool(STUDIO_SECRET_RE.search(text))


def _normalize_studio_text(
    value: Any, label: str, limit: int, *, single_line: bool = False
) -> str:
    if not isinstance(value, str):
        raise NarrationError(f"{label} must be text")
    text = value.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        raise NarrationError(f"{label} is required")
    if single_line:
        text = " ".join(part for part in text.splitlines() if part.strip())
    if len(text) > limit:
        raise NarrationError(f"{label} must be {limit} characters or fewer")
    for char in text:
        if char in "\n\t":
            continue
        if unicodedata.category(char) in ("Cc", "Cs") or char in _BIDI_CONTROLS:
            raise NarrationError(f"{label} contains unsupported characters")
    if _studio_has_secret(text):
        raise NarrationError(f"{label} must not contain secrets")
    return text


def _normalize_studio_string_list(
    value: Any, label: str, limit: int, max_chars: int
) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise NarrationError(f"{label} must be a list")
    if len(value) > limit:
        raise NarrationError(f"{label} may contain at most {limit} entries")
    items: list[str] = []
    seen: set[str] = set()
    for item in value:
        if not isinstance(item, str):
            raise NarrationError(f"each {label} entry must be text")
        text = item.replace("\r\n", "\n").replace("\r", "\n").strip()
        if not text:
            continue
        if "\n" in text:
            raise NarrationError(f"each {label} entry must be one line")
        if len(text) > max_chars:
            raise NarrationError(f"each {label} entry must be {max_chars} characters or fewer")
        for char in text:
            if unicodedata.category(char) in ("Cc", "Cs") or char in _BIDI_CONTROLS:
                raise NarrationError(f"{label} contains unsupported characters")
        if _studio_has_secret(text):
            raise NarrationError(f"{label} must not contain secrets")
        if text not in seen:
            seen.add(text)
            items.append(text)
    return items


def normalize_studio_inputs(value: Any) -> dict[str, Any]:
    allowed = {
        "channelProfile",
        "videoBrief",
        "competitorUrls",
        "thumbnailRefs",
        "thumbnailAuthorized",
        "imageReference",
        "imageReferenceAuthorized",
        "channelProfileId",
        "channelProfileVersion",
        "channelProfileRevision",
        "channelResearchId",
        "channelResearchVersion",
        "channelResearchRevision",
        "channelResearchText",
        "runtimeTarget",
    }
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise NarrationError("studio inputs must be an object")
    unknown = sorted(set(value) - allowed)
    if unknown:
        raise NarrationError(f"unsupported studio input: {unknown[0]}")
    inputs: dict[str, Any] = {
        "channelProfile": "",
        "videoBrief": "",
        "competitorUrls": [],
        "thumbnailRefs": [],
        "thumbnailAuthorized": False,
        "imageReference": "",
        "imageReferenceAuthorized": False,
        "channelProfileId": "",
        "channelProfileVersion": 0,
        "channelProfileRevision": "",
        "channelResearchId": "",
        "channelResearchVersion": 0,
        "channelResearchRevision": "",
        "channelResearchText": "",
        "runtimeTarget": "",
    }
    profile = value.get("channelProfile")
    if profile is not None:
        inputs["channelProfile"] = (
            ""
            if profile == ""
            else _normalize_studio_text(
                profile, "the channel profile", STUDIO_MAX_PROFILE_CHARS
            )
        )
    brief = value.get("videoBrief")
    if brief is not None:
        inputs["videoBrief"] = (
            ""
            if brief == ""
            else _normalize_studio_text(
                brief, "the video brief", STUDIO_MAX_BRIEF_CHARS
            )
        )
    inputs["competitorUrls"] = _normalize_studio_string_list(
        value.get("competitorUrls"),
        "competitor URL",
        STUDIO_MAX_COMPETITORS,
        STUDIO_MAX_URL_CHARS,
    )
    inputs["thumbnailRefs"] = _normalize_studio_string_list(
        value.get("thumbnailRefs"),
        "thumbnail reference",
        STUDIO_MAX_THUMBNAILS,
        STUDIO_MAX_URL_CHARS,
    )
    authorized = value.get("thumbnailAuthorized", False)
    if not isinstance(authorized, bool):
        raise NarrationError("thumbnail authorization must be true or false")
    inputs["thumbnailAuthorized"] = authorized
    reference = value.get("imageReference")
    if reference is not None:
        if not isinstance(reference, str):
            raise NarrationError("the image reference must be text")
        inputs["imageReference"] = (
            ""
            if not reference.strip()
            else _normalize_studio_text(
                reference,
                "the image reference",
                STUDIO_MAX_IMAGE_REFERENCE_CHARS,
                single_line=True,
            )
        )
    image_authorized = value.get("imageReferenceAuthorized", False)
    if not isinstance(image_authorized, bool):
        raise NarrationError("image reference authorization must be true or false")
    inputs["imageReferenceAuthorized"] = image_authorized
    profile_id = value.get("channelProfileId", "")
    if profile_id in (None, ""):
        inputs["channelProfileId"] = ""
    elif not isinstance(profile_id, str) or not re.fullmatch(
        r"rec_[A-Za-z0-9]{8,64}", profile_id.strip()
    ):
        raise NarrationError("the channel profile id is invalid")
    else:
        inputs["channelProfileId"] = profile_id.strip()
    profile_version = value.get("channelProfileVersion", 0)
    if (
        isinstance(profile_version, bool)
        or not isinstance(profile_version, int)
        or profile_version < 0
        or profile_version > STUDIO_MAX_RECORDS
    ):
        raise NarrationError("the channel profile version is invalid")
    inputs["channelProfileVersion"] = profile_version
    profile_revision = value.get("channelProfileRevision", "")
    if profile_revision in (None, ""):
        inputs["channelProfileRevision"] = ""
    elif not isinstance(profile_revision, str) or not re.fullmatch(
        r"[0-9a-f]{64}", profile_revision.strip()
    ):
        raise NarrationError("the channel profile revision is invalid")
    else:
        inputs["channelProfileRevision"] = profile_revision.strip()

    research_id = value.get("channelResearchId", "")
    if research_id in (None, ""):
        inputs["channelResearchId"] = ""
    elif not isinstance(research_id, str) or not re.fullmatch(
        r"rec_[A-Za-z0-9]{8,64}", research_id.strip()
    ):
        raise NarrationError("the channel research id is invalid")
    else:
        inputs["channelResearchId"] = research_id.strip()
    research_version = value.get("channelResearchVersion", 0)
    if (
        isinstance(research_version, bool)
        or not isinstance(research_version, int)
        or research_version < 0
        or research_version > STUDIO_MAX_RECORDS
    ):
        raise NarrationError("the channel research version is invalid")
    inputs["channelResearchVersion"] = research_version
    research_revision = value.get("channelResearchRevision", "")
    if research_revision in (None, ""):
        inputs["channelResearchRevision"] = ""
    elif not isinstance(research_revision, str) or not re.fullmatch(
        r"[0-9a-f]{64}", research_revision.strip()
    ):
        raise NarrationError("the channel research revision is invalid")
    else:
        inputs["channelResearchRevision"] = research_revision.strip()
    research_text = value.get("channelResearchText")
    if research_text in (None, ""):
        inputs["channelResearchText"] = ""
    elif not isinstance(research_text, str):
        raise NarrationError("the channel research text must be text")
    else:
        inputs["channelResearchText"] = _normalize_studio_text(
            research_text, "the channel research text", STUDIO_MAX_TEXT_CHARS
        )
    runtime_target = value.get("runtimeTarget")
    if runtime_target in (None, ""):
        inputs["runtimeTarget"] = ""
    elif not isinstance(runtime_target, str):
        raise NarrationError("the runtime target must be text")
    else:
        inputs["runtimeTarget"] = _normalize_studio_text(
            runtime_target,
            "the runtime target",
            STUDIO_MAX_RUNTIME_CHARS,
            single_line=True,
        )

    def check_reference(
        label: str,
        record_id: str,
        version: int,
        revision: str,
        content: str,
        content_label: str,
        *,
        content_requires_reference: bool = False,
    ) -> None:
        if content_requires_reference and content and not record_id:
            raise NarrationError(f"{label} requires its id, version, and revision")
        if not any((record_id, version, revision)):
            return
        if not record_id or not version or not revision or not content:
            raise NarrationError(
                f"{label} requires its id, version, revision, and content together"
            )
        expected = hashlib.sha256(content.encode("utf-8")).hexdigest()
        if revision != expected:
            raise NarrationError(
                f"{content_label} does not match its pinned revision; load the pinned version or pin the edited profile again"
            )

    check_reference(
        "the pinned channel profile",
        inputs["channelProfileId"],
        inputs["channelProfileVersion"],
        inputs["channelProfileRevision"],
        inputs["channelProfile"],
        "the channel profile text",
    )
    check_reference(
        "the pinned competitor research",
        inputs["channelResearchId"],
        inputs["channelResearchVersion"],
        inputs["channelResearchRevision"],
        inputs["channelResearchText"],
        "the competitor research text",
        content_requires_reference=True,
    )
    return inputs


def normalize_studio_sentences(value: Any) -> list[dict[str, str]]:
    if not isinstance(value, list):
        raise NarrationError("approved sentences must be a list")
    if not value:
        raise NarrationError("add at least one approved sentence")
    if len(value) > NARRATION_MAX_LINES:
        raise NarrationError(f"a script may contain at most {NARRATION_MAX_LINES} sentences")
    lines: list[dict[str, str]] = []
    seen: set[str] = set()
    total = 0
    for item in value:
        if not isinstance(item, dict):
            raise NarrationError("each approved sentence must be an object")
        if set(item) != {"id", "text"}:
            raise NarrationError("each approved sentence must contain only id and text")
        line_id = _safe_narration_line_id(item.get("id"))
        if line_id in seen:
            raise NarrationError(f"duplicate sentence id: {line_id}")
        text = _normalize_narration_text(item.get("text"))
        if _studio_has_secret(text):
            raise NarrationError("approved sentence text must not contain secrets")
        total += len(text)
        if total > NARRATION_MAX_TOTAL_CHARS:
            raise NarrationError("the approved script is too long")
        lines.append({"id": line_id, "text": text})
        seen.add(line_id)
    return lines


def normalize_studio_export_approval(value: Any, count: int) -> None:
    if not isinstance(value, dict):
        raise NarrationError("explicit script approval is required")
    if set(value) != {"sentenceCount"}:
        raise NarrationError("the script approval contains unsupported fields")
    sentences = value.get("sentenceCount")
    if isinstance(sentences, bool) or not isinstance(sentences, int):
        raise NarrationError("explicit script approval is required")
    if sentences != count:
        raise NarrationError("the approved sentence count does not match")


def public_studio_record(record: dict[str, Any]) -> dict[str, Any]:
    payload = {
        "id": record["id"],
        "kind": record["kind"],
        "version": record["version"],
        "title": record["title"],
        "createdAt": record["createdAt"],
        "text": record["text"],
    }
    if isinstance(record.get("prompt"), str):
        payload["prompt"] = record["prompt"]
    if isinstance(record.get("inputs"), dict):
        payload["inputs"] = record["inputs"]
    if isinstance(record.get("revision"), str):
        payload["revision"] = record["revision"]
    return payload


def public_narration_source(
    source: dict[str, Any],
    *,
    saved: bool,
    updated_at: str | None = None,
) -> dict[str, Any]:
    payload = {
        "schema": source["schema"],
        "segmentation": source["segmentation"],
        "language": source["language"],
        "text": source["text"],
        "lines": [dict(line) for line in source["lines"]],
        "wordCount": source["wordCount"],
        "charCount": source["charCount"],
        "revision": source["revision"],
        "saved": saved,
    }
    if updated_at:
        payload["updatedAt"] = updated_at
    return payload


def _write_json_atomic(path: Path, payload: Any) -> None:
    text = json.dumps(payload, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".part")
    try:
        with open(temporary, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        for attempt in range(3):
            try:
                os.replace(temporary, path)
                break
            except PermissionError:
                if attempt == 2:
                    raise
                time.sleep(0.02)
    except BaseException:
        try:
            temporary.unlink()
        except OSError:
            pass
        raise


def process_alive(pid: Any) -> bool:
    try:
        value = int(pid)
    except (TypeError, ValueError):
        return False
    if value <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes

            kernel32 = ctypes.windll.kernel32
            handle = kernel32.OpenProcess(0x1000, False, value)
            if not handle:
                return False
            try:
                exit_code = ctypes.c_ulong()
                if not kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                    return False
                return exit_code.value == 259
            finally:
                kernel32.CloseHandle(handle)
        except Exception:
            return False
    try:
        os.kill(value, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


class _NarrationJob:
    def __init__(
        self,
        *,
        job_id: str,
        project: str,
        voice: dict[str, str],
        sentence_count: int,
        total_lines: int,
        no_asr: bool,
        out_dir: Path,
        source_revision: str,
        only_ids: list[str] | None,
        retry_ids: list[str] | None,
        stop_file: Path,
    ):
        self.job_id = job_id
        self.project = project
        self.voice = dict(voice)
        self.sentence_count = sentence_count
        self.total_lines = total_lines
        self.no_asr = bool(no_asr)
        self.out_dir = out_dir
        self.source_revision = source_revision
        self.only_ids = list(only_ids or [])
        self.retry_ids = list(retry_ids or [])
        self.stop_file = stop_file
        self.status = "queued"
        self.processed = 0
        self.results: list[dict[str, Any]] = []
        self.log_tail: list[str] = []
        self.error: str | None = None
        self.started_at = narration_now()
        self.updated_at = self.started_at
        self.finished_at: str | None = None
        self.exit_code: int | None = None
        self.process: Any = None
        self.pid: int | None = None
        self.thread: threading.Thread | None = None
        self.finalized = False
        self.stop_requested = False
        self.stopped = False
        self.failed_lines = 0

    def state(self) -> dict[str, Any]:
        complete = (
            bool(self.sentence_count)
            and self.processed >= self.sentence_count
            and self.failed_lines == 0
            and not self.stopped
        )
        mode = "retry" if self.only_ids else "full"
        return {
            "schema": 1,
            "jobId": self.job_id,
            "project": self.project,
            "status": self.status,
            "mode": mode,
            "voice": dict(self.voice),
            "sentenceCount": self.sentence_count,
            "totalLines": self.total_lines,
            "onlyCount": len(self.only_ids),
            "retryCount": len(self.retry_ids),
            "processed": self.processed,
            "failed": self.failed_lines,
            "complete": complete,
            "noAsr": self.no_asr,
            "sourceRevision": self.source_revision,
            "stopRequested": self.stop_requested,
            "startedAt": self.started_at,
            "updatedAt": self.updated_at,
            "finishedAt": self.finished_at,
            "pid": self.pid,
            "exitCode": self.exit_code,
            "error": self.error,
            "results": [dict(result) for result in self.results],
            "logTail": list(self.log_tail),
            "cancellable": self.status in {"queued", "running", "orphaned"},
            "linesFile": f"{NARRATION_VOICE_DIR}/{NARRATION_LINES_NAME}",
            "sourceFile": f"{NARRATION_VOICE_DIR}/{NARRATION_SOURCE_NAME}",
            "outDir": f"{NARRATION_VOICE_DIR}/{NARRATION_OUT_DIR}",
        }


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
        a6_base_url: str = A6_BASE_URL,
        a6_token_provider: Callable[[], str] | None = None,
        a6_timeout: float = A6_REQUEST_TIMEOUT,
        a6_model_cache_ttl: float = A6_MODEL_CACHE_SECONDS,
        a6_opener: Callable[..., Any] | None = None,
        voice_cache_ttl: float = VOICE_CACHE_SECONDS,
        clock: Callable[[], float] | None = None,
        max_upload_bytes: int = UPLOAD_LIMIT,
        voice_timeout: float = VOICE_REQUEST_TIMEOUT,
        voice_page_limit: int = VOICE_PAGE_LIMIT,
        narration_script: Path | str | None = None,
        narration_python: str | None = None,
        process_factory: Callable[..., Any] | None = None,
        process_check: Callable[[Any], bool] | None = None,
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
        self.a6_base_url = str(a6_base_url).rstrip("/")
        self.a6_timeout = float(a6_timeout)
        self.a6_model_cache_ttl = float(a6_model_cache_ttl)
        self._a6_token_provider = a6_token_provider or (lambda: read_a6_token(self.repo_root))
        self._a6_opener = a6_opener or urllib.request.urlopen
        self._session_token = secrets.token_urlsafe(32)
        self._cache_lock = threading.Lock()
        self._cached_voices: list[dict[str, str]] | None = None
        self._cache_expires = 0.0
        self._a6_cache_lock = threading.Lock()
        self._cached_a6_models: list[dict[str, str]] | None = None
        self._a6_cache_expires = 0.0
        script = Path(narration_script) if narration_script is not None else self.repo_root / NARRATION_SCRIPT
        self.narration_script = script if script.is_absolute() else self.repo_root / script
        self.narration_python = narration_python or sys.executable
        self._process_factory = process_factory or subprocess.Popen
        self._process_check = process_check or process_alive
        self._job_lock = threading.Lock()
        self._status_lock = threading.Lock()
        self._studio_lock = threading.RLock()
        self._voice_file_lock = threading.RLock()
        self._active_job: _NarrationJob | None = None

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

    def _a6_request(
        self, path: str, *, token: str, body: dict[str, Any] | None = None
    ) -> Any:
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "User-Agent": "lemo-opuscar-composer/1",
        }
        data = None
        method = "GET"
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
            method = "POST"
        request = urllib.request.Request(
            f"{self.a6_base_url}{path}", data=data, headers=headers, method=method
        )
        response = None
        try:
            response = self._a6_opener(request, timeout=self.a6_timeout)
            raw = response.read(A6_RESPONSE_LIMIT + 1)
        except urllib.error.HTTPError as error:
            try:
                error.close()
            except Exception:
                pass
            if error.code in (401, 403):
                raise NarrationError("A6 rejected the API key.", 502) from None
            if error.code == 429:
                raise NarrationError("A6 is rate-limiting translation requests.", 502) from None
            if 500 <= error.code < 600:
                raise NarrationError("A6 translation is unavailable.", 502) from None
            raise NarrationError("A6 rejected the translation request.", 502) from None
        except (TimeoutError, socket.timeout):
            raise NarrationError("A6 translation timed out. Retry.", 504) from None
        except urllib.error.URLError as error:
            if isinstance(error.reason, (TimeoutError, socket.timeout)):
                raise NarrationError("A6 translation timed out. Retry.", 504) from None
            raise NarrationError("A6 translation could not be reached.", 502) from None
        except OSError:
            raise NarrationError("A6 translation could not be reached.", 502) from None
        except Exception:
            raise NarrationError("A6 translation is unavailable.", 502) from None
        finally:
            if response is not None:
                try:
                    response.close()
                except Exception:
                    pass
        if len(raw) > A6_RESPONSE_LIMIT:
            raise NarrationError("A6 returned an oversized response.", 502)
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeError, ValueError):
            raise NarrationError("A6 returned an invalid response.", 502) from None

    def _a6_models(self, *, refresh: bool = False) -> list[dict[str, str]]:
        if not refresh:
            with self._a6_cache_lock:
                if (
                    self._cached_a6_models is not None
                    and self._clock() < self._a6_cache_expires
                ):
                    return [dict(model) for model in self._cached_a6_models]
        try:
            token = (self._a6_token_provider() or "").strip()
        except Exception:
            token = ""
        if not token:
            raise NarrationError("A6_API is not set; Sinhala translation is unavailable.", 503)
        payload = self._a6_request(A6_MODELS_PATH, token=token)
        catalog = payload.get("data") if isinstance(payload, dict) else None
        models = _a6_translation_models(catalog)
        if not models:
            raise NarrationError(
                "No verified A6 chat model from the requested list is available.", 503
            )
        if self.a6_model_cache_ttl > 0:
            with self._a6_cache_lock:
                self._cached_a6_models = [dict(model) for model in models]
                self._a6_cache_expires = self._clock() + self.a6_model_cache_ttl
        return models

    def translation_catalog(self, *, refresh: bool = False) -> dict[str, Any]:
        languages = [
            {"id": A6_TRANSLATION_LANGUAGE, "name": A6_TRANSLATION_LANGUAGE_NAME}
        ]
        try:
            models = self._a6_models(refresh=refresh)
        except NarrationError as error:
            return {
                "available": False,
                "models": [],
                "defaultModel": "",
                "languages": languages,
                "defaultLanguage": A6_TRANSLATION_LANGUAGE,
                "error": error.message,
            }
        except Exception:
            return {
                "available": False,
                "models": [],
                "defaultModel": "",
                "languages": languages,
                "defaultLanguage": A6_TRANSLATION_LANGUAGE,
                "error": "A6 translation is unavailable.",
            }
        return {
            "available": True,
            "models": models,
            "defaultModel": models[0]["id"],
            "languages": languages,
            "defaultLanguage": A6_TRANSLATION_LANGUAGE,
        }

    def translate_narration(self, payload: Any) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise NarrationError("the translation request must be an object")
        language = str(payload.get("language") or A6_TRANSLATION_LANGUAGE).strip().lower()
        if language != A6_TRANSLATION_LANGUAGE:
            raise NarrationError("only Sinhala translation is available", 400)
        try:
            text = narration_source.normalize_source_text(payload.get("text"))
        except narration_source.SourceError as error:
            raise NarrationError(str(error)) from None
        models = self._a6_models()
        model = str(payload.get("model") or "").strip()
        if not model:
            model = models[0]["id"]
        model_names = {item["id"]: item["name"] for item in models}
        if model not in model_names:
            raise NarrationError("choose an available A6 translation model", 400)
        try:
            token = (self._a6_token_provider() or "").strip()
        except Exception:
            token = ""
        if not token:
            raise NarrationError("A6_API is not set; Sinhala translation is unavailable.", 503)
        line_value = payload.get("lines")
        if line_value is None:
            line_value = payload.get("segments")
        lines = _client_translation_lines(line_value, text)
        line_source = "client"
        if lines is None:
            line_source = "derived"
            try:
                lines = narration_source.build_narration_source(text)["lines"]
            except narration_source.SourceError:
                lines = []
                line_source = "none"
        if lines:
            line_payload = json.dumps(
                [{"id": line["id"], "text": line["text"]} for line in lines],
                ensure_ascii=False,
                separators=(",", ":"),
            )
            system_prompt = A6_TRANSLATION_LINE_SYSTEM_PROMPT
            user_prompt = f"{A6_TRANSLATION_LINE_USER_PROMPT}\n\n{line_payload}"
        else:
            system_prompt = A6_TRANSLATION_SYSTEM_PROMPT
            user_prompt = f"Translate this English voice-over into Sinhala:\n\n{text}"
        body = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.2,
            "max_tokens": min(
                A6_TRANSLATION_MAX_TOKENS, max(4096, len(text) // 2 + 2048)
            ),
            "stream": False,
        }
        response = self._a6_request(A6_CHAT_PATH, token=token, body=body)
        choices = response.get("choices") if isinstance(response, dict) else None
        choice = choices[0] if isinstance(choices, list) and choices else None
        message = choice.get("message") if isinstance(choice, dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        if isinstance(content, list):
            parts = [
                str(part.get("text") or "")
                for part in content
                if isinstance(part, dict)
            ]
            content = "\n".join(part for part in parts if part)
        if not isinstance(content, str) or not content.strip():
            raise NarrationError("A6 returned an empty translation.", 502)
        if isinstance(choice, dict) and choice.get("finish_reason") == "length":
            raise NarrationError(
                "The A6 translation was cut off; shorten the source and try again.", 502
            )
        translation = content.strip()
        segments: list[dict[str, str]] = []
        alignment = "none"
        warning = "Line-by-line alignment is unavailable for this source."
        if lines:
            structured = _translation_json(translation)
            if structured is not None:
                parsed, mode = _structured_translation_segments(structured, lines)
                if parsed:
                    segments = parsed
                    alignment = "line" if mode == "ids" else "positional"
                else:
                    fallback_text = _translation_full_text(structured)
                    if fallback_text:
                        translation = fallback_text
            elif not translation.lstrip().startswith(("[", "{")):
                segments = _plain_translation_segments(translation, lines)
                if segments:
                    alignment = "positional"
            if alignment == "positional":
                warning = (
                    "Lines were matched by position because the model did not return "
                    "matching line ids; verify the Sinhala lines against the audio."
                )
            elif alignment == "none":
                warning = (
                    "Line-by-line alignment is unavailable for this translation; "
                    "showing one Sinhala block."
                )
        if segments:
            translation = "\n".join(segment["text"] for segment in segments)
        return {
            "translation": translation,
            "segments": segments,
            "alignment": alignment,
            "alignmentWarning": warning,
            "lineCount": len(lines),
            "lineSource": line_source,
            "model": model,
            "modelName": model_names[model],
            "language": A6_TRANSLATION_LANGUAGE,
            "languageName": A6_TRANSLATION_LANGUAGE_NAME,
            "sourceChars": len(text),
            "chars": len(translation),
        }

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

    def _narration_project_dir(self, project: Any) -> Path:
        try:
            slug = validate_project(project)
        except AttachmentError as error:
            raise NarrationError(error.message, error.status) from None
        try:
            root = self._prepare_root()
        except AttachmentError as error:
            raise NarrationError(error.message, error.status) from None
        path = root / slug
        if not os.path.lexists(path) or _is_link(path) or not path.is_dir():
            raise NarrationError("video project was not found", 404)
        try:
            real = path.resolve(strict=True)
        except OSError:
            raise NarrationError("video project is unavailable", 500) from None
        if _norm(real.parent) != _norm(root):
            raise NarrationError("video project is unavailable", 500)
        return real

    def _narration_subdir(self, parent: Path, name: str) -> Path:
        try:
            return self._prepare_subdir(parent, name)
        except AttachmentError as error:
            raise NarrationError(error.message, error.status) from None

    def _voice_dir(self, project_dir: Path, *, create: bool) -> Path | None:
        path = project_dir / NARRATION_VOICE_DIR
        if not os.path.lexists(path):
            if not create:
                return None
            return self._narration_subdir(project_dir, NARRATION_VOICE_DIR)
        if _is_link(path) or not path.is_dir():
            raise NarrationError("narration directory is unavailable", 500)
        return path

    def _source_path(self, voice_dir: Path) -> Path:
        return voice_dir / NARRATION_SOURCE_NAME

    def _read_saved_source(self, project_dir: Path) -> tuple[dict[str, Any] | None, str | None]:
        voice_dir = self._voice_dir(project_dir, create=False)
        if voice_dir is None:
            return None, None
        path = self._source_path(voice_dir)
        if not os.path.lexists(path):
            return None, None
        if _is_link(path) or not path.is_file():
            raise NarrationError("saved narration source is unavailable", 500)
        try:
            if path.stat().st_size > NARRATION_BODY_LIMIT:
                raise NarrationError("saved narration source is too large", 500)
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError):
            raise NarrationError("saved narration source is not valid", 500) from None
        try:
            source = narration_source.canonical_source(payload)
        except narration_source.SourceError as error:
            raise NarrationError(f"saved narration source is not valid: {error}", 500) from None
        updated_at = payload.get("updatedAt") if isinstance(payload, dict) else None
        if not isinstance(updated_at, str) or len(updated_at) > 64:
            updated_at = None
        return source, updated_at

    def _legacy_source(self, project_dir: Path) -> dict[str, Any] | None:
        lines, _ = self._read_narration_lines(project_dir)
        if not lines:
            return None
        text = " ".join(str(line["text"]) for line in lines)
        try:
            return narration_source.build_narration_source(text, previous=lines)
        except narration_source.SourceError as error:
            raise NarrationError(f"saved narration lines are not valid: {error}", 500) from None

    def _project_source(
        self, project_dir: Path
    ) -> tuple[dict[str, Any] | None, bool, str | None]:
        source, updated_at = self._read_saved_source(project_dir)
        if source is not None:
            return source, True, updated_at
        source = self._legacy_source(project_dir)
        return source, False, None

    def save_narration_source(self, payload: Any) -> dict[str, Any]:
        with self._voice_file_lock:
            return self._save_narration_source(payload)

    def _save_narration_source(self, payload: Any) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise NarrationError("the narration source request must be an object")
        project = payload.get("project")
        project_dir = self._narration_project_dir(project)
        try:
            saved, _ = self._read_saved_source(project_dir)
        except NarrationError:
            saved = None
        previous = saved["lines"] if saved is not None else None
        if previous is None:
            try:
                legacy = self._legacy_source(project_dir)
            except NarrationError:
                legacy = None
            previous = legacy["lines"] if legacy is not None else None
        try:
            source = narration_source.build_narration_source(
                payload.get("text"), previous=previous
            )
        except narration_source.SourceError as error:
            raise NarrationError(str(error)) from None
        voice_dir = self._voice_dir(project_dir, create=True)
        if voice_dir is None:
            raise NarrationError("narration directory is unavailable", 500)
        path = self._source_path(voice_dir)
        if os.path.lexists(path) and (_is_link(path) or not path.is_file()):
            raise NarrationError("saved narration source is unavailable", 500)
        updated_at = narration_now()
        record = dict(source)
        record["updatedAt"] = updated_at
        try:
            _write_json_atomic(path, record)
        except OSError:
            raise NarrationError("could not save the narration source", 500) from None
        return {
            "project": project_dir.name,
            "source": public_narration_source(source, saved=True, updated_at=updated_at),
        }

    def _studio_dir(self, project_dir: Path, *, create: bool) -> Path | None:
        path = project_dir / STUDIO_DIR
        if not os.path.lexists(path):
            if not create:
                return None
            try:
                return self._prepare_subdir(project_dir, STUDIO_DIR)
            except AttachmentError as error:
                raise NarrationError(error.message, error.status) from None
        if _is_link(path) or not path.is_dir():
            raise NarrationError("studio directory is unavailable", 500)
        try:
            real = path.resolve(strict=True)
        except OSError:
            raise NarrationError("studio directory is unavailable", 500) from None
        if _norm(real.parent) != _norm(project_dir):
            raise NarrationError("studio directory is unavailable", 500)
        return real

    def _studio_kind_dir(self, project_dir: Path, kind: str, *, create: bool) -> Path | None:
        if kind not in STUDIO_KINDS:
            raise NarrationError("studio document kind is invalid")
        studio = self._studio_dir(project_dir, create=create)
        if studio is None:
            return None
        path = studio / kind
        if not os.path.lexists(path):
            if not create:
                return None
            try:
                return self._prepare_subdir(studio, kind)
            except AttachmentError as error:
                raise NarrationError(error.message, error.status) from None
        if _is_link(path) or not path.is_dir():
            raise NarrationError("studio document directory is unavailable", 500)
        try:
            real = path.resolve(strict=True)
        except OSError:
            raise NarrationError("studio document directory is unavailable", 500) from None
        if _norm(real.parent) != _norm(studio):
            raise NarrationError("studio document directory is unavailable", 500)
        return real

    def _channel_store_dir(self, *, create: bool) -> Path | None:
        try:
            root = self._prepare_root()
        except AttachmentError as error:
            raise NarrationError(error.message, error.status) from None
        studio = root / STUDIO_PROFILE_ROOT
        if not os.path.lexists(studio):
            if not create:
                return None
            try:
                studio = self._prepare_subdir(root, STUDIO_PROFILE_ROOT)
            except AttachmentError as error:
                raise NarrationError(error.message, error.status) from None
        elif _is_link(studio) or not studio.is_dir():
            raise NarrationError("channel profile store is unavailable", 500)
        try:
            real_studio = studio.resolve(strict=True)
        except OSError:
            raise NarrationError("channel profile store is unavailable", 500) from None
        if _norm(real_studio.parent) != _norm(root):
            raise NarrationError("channel profile store is unavailable", 500)
        channel = studio / STUDIO_PROFILE_STORE
        if not os.path.lexists(channel):
            if not create:
                return None
            try:
                channel = self._prepare_subdir(studio, STUDIO_PROFILE_STORE)
            except AttachmentError as error:
                raise NarrationError(error.message, error.status) from None
        elif _is_link(channel) or not channel.is_dir():
            raise NarrationError("channel profile store is unavailable", 500)
        try:
            real_channel = channel.resolve(strict=True)
        except OSError:
            raise NarrationError("channel profile store is unavailable", 500) from None
        if _norm(real_channel.parent) != _norm(studio):
            raise NarrationError("channel profile store is unavailable", 500)
        return real_channel

    def _channel_records(self) -> list[dict[str, Any]]:
        directory = self._channel_store_dir(create=False)
        if directory is None:
            return []
        try:
            entries = list(os.scandir(directory))
        except OSError:
            raise NarrationError("channel profiles are unavailable", 500) from None
        records: list[dict[str, Any]] = []
        for entry in entries:
            try:
                if entry.name.startswith(".") or not entry.name.endswith(".json"):
                    continue
                if _is_link(Path(entry.path)) or not entry.is_file(follow_symlinks=False):
                    continue
            except OSError:
                continue
            record = self._read_studio_record(
                Path(entry.path),
                project=STUDIO_PROFILE_OWNER,
                kind=STUDIO_PROFILE_KIND,
            )
            if record is not None:
                records.append(record)
        return records

    def _read_studio_record(
        self, path: Path, *, project: str, kind: str
    ) -> dict[str, Any] | None:
        if _is_link(path) or not path.is_file():
            return None
        try:
            if path.stat().st_size > STUDIO_MAX_RECORD_BYTES:
                return None
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError):
            return None
        if not isinstance(value, dict):
            return None
        version = value.get("version")
        title = value.get("title")
        text = value.get("text")
        if (
            value.get("project") != project
            or value.get("kind") != kind
            or isinstance(version, bool)
            or not isinstance(version, int)
            or version <= 0
            or not isinstance(title, str)
            or not title.strip()
            or len(title) > STUDIO_MAX_TITLE_CHARS
            or not isinstance(text, str)
            or not text.strip()
            or len(text) > STUDIO_MAX_TEXT_CHARS
        ):
            return None
        record_id = value.get("id")
        created_at = value.get("createdAt")
        if (
            not isinstance(record_id, str)
            or not re.fullmatch(r"rec_[A-Za-z0-9]{8,64}", record_id)
            or not isinstance(created_at, str)
            or len(created_at) > 64
        ):
            return None
        record: dict[str, Any] = {
            "id": record_id,
            "kind": kind,
            "version": version,
            "title": title.strip(),
            "createdAt": created_at,
            "text": text,
        }
        prompt = value.get("prompt")
        if prompt is not None:
            if (
                not isinstance(prompt, str)
                or not prompt.strip()
                or len(prompt) > STUDIO_MAX_PROMPT_CHARS
            ):
                return None
            record["prompt"] = prompt
        inputs = value.get("inputs")
        if isinstance(inputs, dict):
            try:
                record["inputs"] = normalize_studio_inputs(inputs)
            except NarrationError:
                return None
        revision = value.get("revision")
        expected = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if revision is not None and revision != expected:
            return None
        record["revision"] = expected
        return record

    def _studio_records(self, project_dir: Path, kind: str) -> list[dict[str, Any]]:
        kind_dir = self._studio_kind_dir(project_dir, kind, create=False)
        if kind_dir is None:
            return []
        try:
            entries = list(os.scandir(kind_dir))
        except OSError:
            raise NarrationError("studio documents are unavailable", 500) from None
        records: list[dict[str, Any]] = []
        for entry in entries:
            try:
                if entry.name.startswith(".") or not entry.name.endswith(".json"):
                    continue
                if _is_link(Path(entry.path)) or not entry.is_file(follow_symlinks=False):
                    continue
            except OSError:
                continue
            record = self._read_studio_record(
                Path(entry.path), project=project_dir.name, kind=kind
            )
            if record is not None:
                records.append(record)
        return records

    def list_studio_records(self, project: Any) -> dict[str, Any]:
        project_dir = self._narration_project_dir(project)
        all_records: list[dict[str, Any]] = []
        latest: dict[str, dict[str, Any]] = {}
        counts: dict[str, int] = {}
        with self._studio_lock:
            for kind in STUDIO_KINDS:
                records = self._studio_records(project_dir, kind)
                if records:
                    counts[kind] = len(records)
                    latest[kind] = public_studio_record(max(records, key=lambda item: item["version"]))
                    all_records.extend(records)
        all_records.sort(
            key=lambda item: (item["createdAt"], item["version"]), reverse=True
        )
        return {
            "project": project_dir.name,
            "records": [public_studio_record(record) for record in all_records],
            "latest": latest,
            "counts": counts,
        }

    def get_studio_profile(self) -> dict[str, Any]:
        with self._studio_lock:
            records = self._channel_records()
        if not records:
            return {"profile": None}
        latest = max(records, key=lambda item: item["version"])
        return {"profile": public_studio_record(latest)}

    def save_studio_profile(self, payload: Any) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise NarrationError("the studio profile request must be an object")
        allowed = {"channelProfile"}
        unknown = sorted(set(payload) - allowed)
        if unknown:
            raise NarrationError(f"unsupported studio profile field: {unknown[0]}")
        profile = _normalize_studio_text(
            payload.get("channelProfile"),
            "the channel profile",
            STUDIO_MAX_PROFILE_CHARS,
        )
        directory = self._channel_store_dir(create=True)
        if directory is None:
            raise NarrationError("channel profile store is unavailable", 500)
        with self._studio_lock:
            existing = self._channel_records()
            record_base: dict[str, Any] = {
                "schema": 1,
                "project": STUDIO_PROFILE_OWNER,
                "kind": STUDIO_PROFILE_KIND,
                "title": STUDIO_KIND_TITLES[STUDIO_PROFILE_KIND],
                "createdAt": narration_now(),
                "text": profile,
                "revision": hashlib.sha256(profile.encode("utf-8")).hexdigest(),
                "inputs": normalize_studio_inputs({"channelProfile": profile}),
            }
            record = self._store_versioned_record(
                directory, record_base, existing, "a channel profile"
            )
        return {"profile": public_studio_record(record)}

    def _store_versioned_record(
        self,
        directory: Path,
        record_base: dict[str, Any],
        existing: list[dict[str, Any]],
        label: str,
    ) -> dict[str, Any]:
        if len(existing) >= STUDIO_MAX_RECORDS:
            raise NarrationError(
                f"{label} may have at most {STUDIO_MAX_RECORDS} versions",
                409,
            )
        version = max((record["version"] for record in existing), default=0) + 1
        for _ in range(8):
            record = dict(record_base)
            record["id"] = f"rec_{secrets.token_hex(10)}"
            record["version"] = version
            serialized = (
                json.dumps(record, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
            )
            encoded = serialized.encode("utf-8")
            if len(encoded) > STUDIO_MAX_RECORD_BYTES:
                raise NarrationError(f"{label} is too large", 413)
            path = directory / f"v{version:04d}-{record['id']}.json"
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
            try:
                descriptor = os.open(path, flags, 0o600)
            except FileExistsError:
                version += 1
                continue
            except OSError:
                raise NarrationError(f"could not store {label}", 500) from None
            try:
                with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
                    stream.write(serialized)
                    stream.flush()
                    os.fsync(stream.fileno())
            except OSError:
                _unlink(path)
                raise NarrationError(f"could not store {label}", 500) from None
            return record
        raise NarrationError(f"could not choose a {label} version", 500)

    def save_studio_record(self, payload: Any) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise NarrationError("the studio record request must be an object")
        allowed = {"project", "kind", "title", "text", "prompt", "inputs"}
        unknown = sorted(set(payload) - allowed)
        if unknown:
            raise NarrationError(f"unsupported studio record field: {unknown[0]}")
        kind = payload.get("kind")
        if not isinstance(kind, str) or kind not in STUDIO_KINDS:
            raise NarrationError("studio document kind is invalid")
        text = _normalize_studio_text(
            payload.get("text"), "the studio document", STUDIO_MAX_TEXT_CHARS
        )
        prompt_value = payload.get("prompt")
        prompt = None
        if prompt_value not in (None, ""):
            prompt = _normalize_studio_text(
                prompt_value, "the studio handoff prompt", STUDIO_MAX_PROMPT_CHARS
            )
        title_value = payload.get("title")
        title = (
            STUDIO_KIND_TITLES[kind]
            if title_value is None
            else _normalize_studio_text(
                title_value, "the studio document title", STUDIO_MAX_TITLE_CHARS, single_line=True
            )
        )
        inputs = (
            normalize_studio_inputs(payload.get("inputs"))
            if "inputs" in payload
            else None
        )
        project_dir = self._narration_project_dir(payload.get("project"))
        kind_dir = self._studio_kind_dir(project_dir, kind, create=True)
        if kind_dir is None:
            raise NarrationError("studio document directory is unavailable", 500)
        with self._studio_lock:
            existing = self._studio_records(project_dir, kind)
            record_base: dict[str, Any] = {
                "schema": 1,
                "project": project_dir.name,
                "kind": kind,
                "title": title,
                "createdAt": narration_now(),
                "text": text,
                "revision": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            }
            if prompt is not None:
                record_base["prompt"] = prompt
            if inputs is not None:
                record_base["inputs"] = inputs
            record = self._store_versioned_record(
                kind_dir, record_base, existing, "a studio document"
            )
            return {
                "project": project_dir.name,
                "record": public_studio_record(record),
            }

    def export_approved_script(self, payload: Any) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise NarrationError("the script export request must be an object")
        allowed = {"project", "approved", "sentences", "approval"}
        unknown = sorted(set(payload) - allowed)
        if unknown:
            raise NarrationError(f"unsupported script export field: {unknown[0]}")
        if payload.get("approved") is not True:
            raise NarrationError("explicit script approval is required")
        sentences = normalize_studio_sentences(payload.get("sentences"))
        normalize_studio_export_approval(payload.get("approval"), len(sentences))
        project_dir = self._narration_project_dir(payload.get("project"))
        with self._voice_file_lock:
            if self._narration_job_is_active():
                raise NarrationError("stop the running narration job before replacing its source", 409)
            try:
                source = narration_source.build_source_from_lines(sentences)
            except narration_source.SourceError as error:
                raise NarrationError(str(error)) from None
            voice_dir = self._narration_subdir(project_dir, NARRATION_VOICE_DIR)
            source_path = voice_dir / NARRATION_SOURCE_NAME
            lines_path = voice_dir / NARRATION_LINES_NAME
            for path, label in (
                (source_path, "narration source"),
                (lines_path, "narration lines"),
            ):
                if os.path.lexists(path) and (_is_link(path) or not path.is_file()):
                    raise NarrationError(f"{label} are unavailable", 500)
            record = dict(source)
            record["updatedAt"] = narration_now()
            try:
                _write_json_atomic(source_path, record)
                _write_json_atomic(lines_path, source["lines"])
            except OSError:
                raise NarrationError("could not export the approved narration source", 500) from None
        digest = hashlib.sha256(
            json.dumps(source["lines"], ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode(
                "utf-8"
            )
        ).hexdigest()
        return {
            "project": project_dir.name,
            "exported": True,
            "count": len(sentences),
            "sourceFile": f"{NARRATION_VOICE_DIR}/{NARRATION_SOURCE_NAME}",
            "linesFile": f"{NARRATION_VOICE_DIR}/{NARRATION_LINES_NAME}",
            "revision": source["revision"],
            "sha256": digest,
        }

    def _read_narration_lines(self, project_dir: Path) -> tuple[list[dict[str, Any]], str | None]:
        voice_dir = project_dir / NARRATION_VOICE_DIR
        if not os.path.lexists(voice_dir):
            return [], None
        if _is_link(voice_dir) or not voice_dir.is_dir():
            raise NarrationError("narration directory is unavailable", 500)
        for name, source in (
            (NARRATION_LINES_NAME, "composer-lines"),
            (NARRATION_SEED_NAME, "lines"),
        ):
            path = voice_dir / name
            if not os.path.lexists(path):
                continue
            if _is_link(path) or not path.is_file():
                raise NarrationError("narration lines are unavailable", 500)
            try:
                if path.stat().st_size > NARRATION_BODY_LIMIT:
                    raise NarrationError("saved narration lines are too large", 500)
                payload = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, ValueError):
                raise NarrationError("saved narration lines are not valid", 500) from None
            if not isinstance(payload, list):
                raise NarrationError("saved narration lines are not valid", 500)
            if len(payload) > NARRATION_MAX_LINES:
                raise NarrationError("saved narration has too many sentences", 500)
            lines: list[dict[str, Any]] = []
            seen: set[str] = set()
            for item in payload:
                if not isinstance(item, dict):
                    continue
                try:
                    line_id = _safe_narration_line_id(item.get("id"))
                except NarrationError:
                    continue
                text = item.get("text")
                if not isinstance(text, str) or not text.strip() or line_id in seen:
                    continue
                if len(text) > NARRATION_MAX_TEXT_CHARS:
                    continue
                line: dict[str, Any] = {"id": line_id, "text": text.strip()}
                speed = item.get("speed")
                if speed is not None and not isinstance(speed, bool):
                    try:
                        speed = float(speed)
                    except (TypeError, ValueError):
                        speed = None
                    if speed is not None and 0.5 <= speed <= 1.5:
                        line["speed"] = speed
                lines.append(line)
                seen.add(line_id)
            return lines, source
        return [], None

    def _peek_narration_count(self, project_dir: Path) -> tuple[int | None, bool]:
        try:
            source, saved, _ = self._project_source(project_dir)
        except NarrationError:
            return None, False
        if source is None:
            return None, False
        return len(source["lines"]), saved

    def list_projects(self) -> dict[str, Any]:
        try:
            root = self._prepare_root()
        except AttachmentError as error:
            raise NarrationError(error.message, error.status) from None
        projects: list[dict[str, Any]] = []
        try:
            entries = list(os.scandir(root))
        except OSError:
            raise NarrationError("video projects are unavailable", 500) from None
        for entry in entries:
            try:
                name = entry.name
                validate_project(name)
                if _is_link(Path(entry.path)) or not entry.is_dir(follow_symlinks=False):
                    continue
            except (AttachmentError, OSError):
                continue
            project_dir = Path(entry.path)
            sentences, source_saved = self._peek_narration_count(project_dir)
            projects.append(
                {
                    "slug": name,
                    "sentences": sentences,
                    "sourceSaved": source_saved,
                }
            )
        projects.sort(key=lambda item: item["slug"])
        return {
            "projects": projects,
            "defaultVoice": {"id": DEFAULT_VOICE_ID, "name": DEFAULT_VOICE_NAME},
        }

    def narration_payload(self, project: Any) -> dict[str, Any]:
        project_dir = self._narration_project_dir(project)
        slug = project_dir.name
        source, saved, updated_at = self._project_source(project_dir)
        return {
            "project": slug,
            "lines": [dict(line) for line in source["lines"]] if source else [],
            "source": (
                public_narration_source(source, saved=saved, updated_at=updated_at)
                if source
                else None
            ),
            "maxLines": NARRATION_MAX_LINES,
            "defaultVoice": {"id": DEFAULT_VOICE_ID, "name": DEFAULT_VOICE_NAME},
            "status": self._narration_status_for(slug, project_dir),
        }

    def narration_status(self, project: Any) -> dict[str, Any]:
        project_dir = self._narration_project_dir(project)
        return self._narration_status_for(project_dir.name, project_dir)

    def _read_json_map(
        self, path: Path, *, limit: int, label: str
    ) -> dict[str, Any]:
        if not os.path.lexists(path):
            return {}
        if _is_link(path) or not path.is_file():
            raise NarrationError(f"{label} is unavailable", 500)
        try:
            if path.stat().st_size > limit:
                raise NarrationError(f"{label} is too large", 500)
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError):
            return {}
        return payload if isinstance(payload, dict) else {}

    def _read_take_status(self, out_dir: Path, line_id: str) -> dict[str, Any]:
        path = out_dir / ".narration-status" / f"{line_id}.json"
        if not os.path.lexists(path):
            return {}
        if _is_link(path) or not path.is_file():
            return {}
        try:
            if path.stat().st_size > NARRATION_BODY_LIMIT:
                return {}
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError):
            return {}
        if not isinstance(payload, dict) or payload.get("line_id") != line_id:
            return {}
        return payload

    def _safe_words(self, value: Any, remaining: int) -> tuple[list[list[Any]], bool]:
        if not isinstance(value, list):
            return [], False
        words: list[list[Any]] = []
        for item in value[: min(remaining, 1200)]:
            if not isinstance(item, list) or len(item) < 3:
                continue
            text = item[0]
            if not isinstance(text, str) or not text.strip():
                continue
            start = item[1]
            end = item[2]
            if (
                isinstance(start, bool)
                or isinstance(end, bool)
                or not isinstance(start, (int, float))
                or not isinstance(end, (int, float))
            ):
                continue
            words.append([text.strip()[:200], round(float(start), 3), round(float(end), 3)])
        return words, len(value) > len(words)

    def narration_takes(self, project: Any) -> dict[str, Any]:
        project_dir = self._narration_project_dir(project)
        source, saved, updated_at = self._project_source(project_dir)
        if source is None:
            return {
                "project": project_dir.name,
                "source": None,
                "lines": [],
                "wordsAvailable": False,
            }
        voice_dir = self._voice_dir(project_dir, create=False)
        out_dir = voice_dir / NARRATION_OUT_DIR if voice_dir is not None else None
        out_exists = bool(
            out_dir is not None
            and os.path.lexists(out_dir)
            and not _is_link(out_dir)
            and out_dir.is_dir()
        )
        durations = (
            self._read_json_map(
                out_dir / "dur.json", limit=NARRATION_BODY_LIMIT, label="narration durations"
            )
            if out_exists
            else {}
        )
        words_map = (
            self._read_json_map(
                out_dir / "words.json",
                limit=NARRATION_BODY_LIMIT * 4,
                label="narration words",
            )
            if out_exists
            else {}
        )
        result_lines: list[dict[str, Any]] = []
        words_total = 0
        words_truncated = False
        for line in source["lines"]:
            line_id = line["id"]
            status = self._read_take_status(out_dir, line_id) if out_exists else {}
            wav = status.get("wav") if isinstance(status.get("wav"), dict) else {}
            duration = wav.get("duration")
            if not isinstance(duration, (int, float)) or isinstance(duration, bool):
                duration = durations.get(line_id)
            if not isinstance(duration, (int, float)) or isinstance(duration, bool):
                duration = None
            audio = False
            if out_exists:
                path = out_dir / f"{line_id}.wav"
                if os.path.lexists(path) and not _is_link(path) and path.is_file():
                    try:
                        audio = 0 < path.stat().st_size <= NARRATION_AUDIO_LIMIT
                    except OSError:
                        audio = False
            asr_record = status.get("asr") if isinstance(status.get("asr"), dict) else {}
            raw_words = asr_record.get("words")
            if not isinstance(raw_words, list):
                raw_words = words_map.get(line_id)
            remaining = max(0, 60000 - words_total)
            words, cut = self._safe_words(raw_words, remaining)
            words_total += len(words)
            words_truncated = words_truncated or cut
            transcript = asr_record.get("transcript")
            if not isinstance(transcript, str):
                transcript = " ".join(word[0] for word in words).strip()
            asr = None
            if asr_record or words:
                asr = {
                    "status": str(asr_record.get("status") or ("done" if words else ""))[:32]
                    or None,
                    "transcript": transcript[:12000],
                    "words": words,
                    "match": asr_record.get("match")
                    if isinstance(asr_record.get("match"), bool)
                    else None,
                    "why": str(asr_record.get("why") or "")[:500] or None,
                    "error": str(asr_record.get("error") or "")[:500] or None,
                    "language": str(asr_record.get("language") or "")[:32] or None,
                }
            result_lines.append(
                {
                    "id": line_id,
                    "text": line["text"],
                    "duration": round(float(duration), 3)
                    if isinstance(duration, (int, float))
                    and not isinstance(duration, bool)
                    else None,
                    "audio": audio,
                    "status": str(status.get("status") or "")[:32] or None,
                    "error": str(status.get("error") or "")[:500] or None,
                    "asr": asr,
                }
            )
        return {
            "project": project_dir.name,
            "source": public_narration_source(source, saved=saved, updated_at=updated_at),
            "lines": result_lines,
            "wordsAvailable": bool(words_total),
            "wordsTruncated": words_truncated,
        }

    def open_narration_audio(self, project: Any, line_id: Any) -> tuple[Path, int]:
        try:
            safe_id = _safe_narration_line_id(line_id)
        except NarrationError:
            raise NarrationError("narration line was not found", 404) from None
        project_dir = self._narration_project_dir(project)
        source, _, _ = self._project_source(project_dir)
        if source is None or safe_id not in {line["id"] for line in source["lines"]}:
            raise NarrationError("narration line was not found", 404)
        voice_dir = self._voice_dir(project_dir, create=False)
        if voice_dir is None:
            raise NarrationError("narration audio was not found", 404)
        out_dir = voice_dir / NARRATION_OUT_DIR
        if not os.path.lexists(out_dir) or _is_link(out_dir) or not out_dir.is_dir():
            raise NarrationError("narration audio was not found", 404)
        path = out_dir / f"{safe_id}.wav"
        if not os.path.lexists(path) or _is_link(path) or not path.is_file():
            raise NarrationError("narration audio was not found", 404)
        try:
            size = path.stat().st_size
        except OSError:
            raise NarrationError("narration audio was not found", 404) from None
        if size <= 0 or size > NARRATION_AUDIO_LIMIT:
            raise NarrationError("narration audio is unavailable", 500)
        try:
            real = path.resolve(strict=True)
        except OSError:
            raise NarrationError("narration audio was not found", 404) from None
        if _norm(real.parent) != _norm(out_dir.resolve()):
            raise NarrationError("narration audio is unavailable", 500)
        return real, size

    def _status_file(self, project_dir: Path) -> Path:
        voice_dir = project_dir / NARRATION_VOICE_DIR
        out_dir = voice_dir / NARRATION_OUT_DIR
        return out_dir / NARRATION_STATUS_NAME

    def _idle_job_state(self, project: str) -> dict[str, Any]:
        return {
            "schema": 1,
            "jobId": "",
            "project": project,
            "status": "idle",
            "mode": "full",
            "voice": {"id": "", "name": ""},
            "sentenceCount": 0,
            "totalLines": 0,
            "onlyCount": 0,
            "retryCount": 0,
            "processed": 0,
            "failed": 0,
            "complete": False,
            "noAsr": False,
            "sourceRevision": "",
            "stopRequested": False,
            "startedAt": None,
            "updatedAt": None,
            "finishedAt": None,
            "pid": None,
            "exitCode": None,
            "error": None,
            "results": [],
            "logTail": [],
            "cancellable": False,
            "linesFile": f"{NARRATION_VOICE_DIR}/{NARRATION_LINES_NAME}",
            "sourceFile": f"{NARRATION_VOICE_DIR}/{NARRATION_SOURCE_NAME}",
            "outDir": f"{NARRATION_VOICE_DIR}/{NARRATION_OUT_DIR}",
        }

    def _public_job_state(self, value: dict[str, Any], project: str) -> dict[str, Any]:
        state = self._idle_job_state(project)
        status = str(value.get("status") or "unknown")
        state["status"] = status if status in NARRATION_STATUSES else "unknown"
        state["jobId"] = str(value.get("jobId") or "")[:80]
        voice = value.get("voice")
        if isinstance(voice, dict):
            state["voice"] = {
                "id": str(voice.get("id") or "")[:200],
                "name": str(voice.get("name") or "")[:300],
            }
        for key in (
            "sentenceCount",
            "totalLines",
            "onlyCount",
            "retryCount",
            "processed",
            "failed",
            "pid",
            "exitCode",
        ):
            number = value.get(key)
            if isinstance(number, int) and not isinstance(number, bool):
                state[key] = number
        mode = str(value.get("mode") or "")
        state["mode"] = mode if mode in {"full", "retry"} else "full"
        state["complete"] = value.get("complete") is True
        state["noAsr"] = value.get("noAsr") is True
        state["stopRequested"] = value.get("stopRequested") is True
        state["cancellable"] = (
            value.get("cancellable") is True
            and state["status"] in {"queued", "running", "orphaned"}
            and bool(state.get("pid"))
        )
        revision = value.get("sourceRevision")
        if isinstance(revision, str) and len(revision) <= 128:
            state["sourceRevision"] = revision
        for key in ("startedAt", "updatedAt", "finishedAt"):
            timestamp = value.get(key)
            if isinstance(timestamp, str) and len(timestamp) <= 64:
                state[key] = timestamp
        error = value.get("error")
        if isinstance(error, str):
            state["error"] = self._scrub_narration_text(error)[:1500]
        results = value.get("results")
        if isinstance(results, list):
            public_results: list[dict[str, Any]] = []
            for item in results[:NARRATION_MAX_LINES]:
                if not isinstance(item, dict):
                    continue
                public_results.append(
                    {
                        "id": str(item.get("id") or "")[:80],
                        "status": str(item.get("status") or "")[:32],
                        "duration": item.get("duration")
                        if isinstance(item.get("duration"), (int, float))
                        and not isinstance(item.get("duration"), bool)
                        else None,
                        "asr": str(item.get("asr") or "")[:64] or None,
                        "error": self._scrub_narration_text(str(item.get("error") or ""))[:500]
                        or None,
                    }
                )
            state["results"] = public_results
        log_tail = value.get("logTail")
        if isinstance(log_tail, list):
            state["logTail"] = [
                self._scrub_narration_text(str(line))[:500]
                for line in log_tail[-NARRATION_LOG_LINES:]
            ]
        return state

    def _read_persisted_job(self, project_dir: Path, project: str) -> dict[str, Any] | None:
        path = self._status_file(project_dir)
        with self._status_lock:
            if not os.path.lexists(path):
                return None
            if _is_link(path) or not path.is_file():
                raise NarrationError("narration status is unavailable", 500)
            try:
                if path.stat().st_size > NARRATION_BODY_LIMIT:
                    raise NarrationError("narration status is unavailable", 500)
                value = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, ValueError):
                state = self._idle_job_state(project)
                state["status"] = "unknown"
                state["error"] = "Saved narration status could not be read."
                return state
        if not isinstance(value, dict) or value.get("project") != project:
            state = self._idle_job_state(project)
            state["status"] = "unknown"
            state["error"] = "Saved narration status does not match this project."
            return state
        return self._public_job_state(value, project)

    def _narration_status_for(self, project: str, project_dir: Path) -> dict[str, Any]:
        state = self._read_persisted_job(project_dir, project)
        if state is None:
            return self._idle_job_state(project)
        status = state.get("status")
        if status not in {"queued", "running", "orphaned"}:
            return state
        with self._job_lock:
            active = self._active_job
            if active is not None and active.job_id == state.get("jobId"):
                active_state = active.state()
                if (
                    active.status in {"completed", "failed", "stopped"}
                    and not active.finalized
                ):
                    active_state["status"] = "running"
                return self._public_job_state(active_state, project)
            fresh = self._read_persisted_job(project_dir, project)
            if fresh is not None:
                state = fresh
                status = state.get("status")
                if status not in {"queued", "running", "orphaned"}:
                    return state
        alive = bool(state.get("pid")) and self._process_check(state.get("pid"))
        if alive:
            if status != "orphaned":
                state["status"] = "orphaned"
                state["error"] = (
                    "A narration process from an earlier launcher session is still running. "
                    "Wait for it to finish before starting another job."
                )
                state["updatedAt"] = narration_now()
                self._write_status(project_dir, state)
            return state
        state["status"] = "interrupted"
        state["error"] = (
            "The launcher restarted before this narration job finished. "
            "Inspect voice/out before starting another job."
        )
        state["updatedAt"] = narration_now()
        self._write_status(project_dir, state)
        return state

    def _narration_job_is_active(self) -> bool:
        active = self._active_job
        if active is not None and active.status in {"queued", "running"}:
            if active.thread is None or active.thread.is_alive():
                return True
        return self._has_live_narration_job()

    def _has_live_narration_job(self) -> bool:
        try:
            root = self._prepare_root()
            entries = list(os.scandir(root))
        except (AttachmentError, OSError):
            return False
        for entry in entries:
            try:
                name = entry.name
                validate_project(name)
                if _is_link(Path(entry.path)) or not entry.is_dir(follow_symlinks=False):
                    continue
            except (AttachmentError, OSError):
                continue
            project_dir = Path(entry.path)
            try:
                state = self._read_persisted_job(project_dir, name)
            except NarrationError:
                continue
            if not state or state.get("status") not in {"queued", "running", "orphaned"}:
                continue
            pid = state.get("pid")
            if pid and self._process_check(pid):
                return True
        return False

    def _write_status(self, project_dir: Path, state: dict[str, Any]) -> None:
        if _is_link(self._status_file(project_dir).parent):
            return
        try:
            with self._status_lock:
                _write_json_atomic(self._status_file(project_dir), state)
        except OSError:
            pass

    def _write_narration_lines(self, voice_dir: Path, lines: list[dict[str, Any]]) -> Path:
        path = voice_dir / NARRATION_LINES_NAME
        if os.path.lexists(path) and (_is_link(path) or not path.is_file()):
            raise NarrationError("narration lines are unavailable", 500)
        try:
            _write_json_atomic(path, lines)
        except OSError:
            raise NarrationError("could not save narration lines", 500) from None
        return path

    def _narration_command(
        self,
        lines_path: Path,
        out_dir: Path,
        voice: dict[str, str],
        no_asr: bool,
        *,
        only_ids: list[str] | None = None,
        retry_ids: list[str] | None = None,
        stop_file: Path | None = None,
    ) -> list[str]:
        command = [
            self.narration_python,
            str(self.narration_script),
            "--lines",
            str(lines_path),
            "--out-dir",
            str(out_dir),
            "--voice-name",
            voice["name"],
            "--throttle",
            format(NARRATION_THROTTLE_SECONDS, "g"),
            "--wrapper-attempts",
            str(NARRATION_WRAPPER_ATTEMPTS),
            "--retry-delay",
            format(NARRATION_RETRY_DELAY, "g"),
        ]
        if voice["id"] == DEFAULT_VOICE_ID:
            command.extend(["--voice-id", DEFAULT_VOICE_ID])
        if no_asr:
            command.append("--no-asr")
        for line_id in only_ids or []:
            command.extend(["--only-line", line_id])
        for line_id in retry_ids or []:
            command.extend(["--retry-line", line_id])
        if stop_file is not None:
            command.extend(["--stop-file", str(stop_file)])
        return command

    def _persist_job(self, job: _NarrationJob) -> None:
        if _is_link(job.out_dir):
            return
        try:
            with self._status_lock:
                _write_json_atomic(job.out_dir / NARRATION_STATUS_NAME, job.state())
        except OSError:
            pass

    def start_narration(self, payload: Any) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise NarrationError("the narration request must be an object")
        project = payload.get("project")
        project_dir = self._narration_project_dir(project)
        slug = project_dir.name
        with self._voice_file_lock:
            source, saved, _ = self._project_source(project_dir)
        if source is None or not saved:
            raise NarrationError(
                "save the English narration source before recording", 409
            )
        requested_revision = payload.get("sourceRevision")
        if not isinstance(requested_revision, str) or not requested_revision:
            raise NarrationError(
                "save the English narration source before recording", 409
            )
        if requested_revision != source["revision"]:
            raise NarrationError(
                "the saved narration source changed; save it again before recording", 409
            )
        only_ids = normalize_narration_ids(payload.get("onlyIds"), "onlyIds")
        retry_ids = normalize_narration_ids(payload.get("retryIds"), "retryIds")
        source_ids = [line["id"] for line in source["lines"]]
        source_id_set = set(source_ids)
        if only_ids:
            unknown = sorted(set(only_ids) - source_id_set)
            if unknown:
                raise NarrationError(
                    "onlyIds contains line ids that are not in the saved source: "
                    + ", ".join(unknown)
                )
        if retry_ids:
            unknown = sorted(set(retry_ids) - source_id_set)
            if unknown:
                raise NarrationError(
                    "retryIds contains line ids that are not in the saved source: "
                    + ", ".join(unknown)
                )
            if only_ids is None:
                only_ids = list(retry_ids)
            elif set(retry_ids) - set(only_ids):
                raise NarrationError("retryIds must be included in onlyIds")
        selected_set = set(only_ids) if only_ids is not None else None
        selected_lines = [
            line
            for line in source["lines"]
            if selected_set is None or line["id"] in selected_set
        ]
        if not selected_lines:
            raise NarrationError("no saved lines are selected for narration")
        voice = normalize_narration_voice(payload.get("voice"))
        no_asr = payload.get("noAsr")
        if no_asr is None:
            no_asr = False
        if not isinstance(no_asr, bool):
            raise NarrationError("noAsr must be true or false")
        normalize_narration_confirmation(payload.get("confirm"), selected_lines, voice)
        if not self.narration_script.is_file():
            raise NarrationError("the video-production narration helper is unavailable", 503)
        with self._job_lock:
            active = self._active_job
            if active is not None and active.thread is not None and active.thread.is_alive():
                raise NarrationError("another narration job is already running", 409)
            persisted = self._read_persisted_job(project_dir, slug)
            if persisted is not None and persisted.get("status") in {"queued", "running", "orphaned"}:
                pid = persisted.get("pid")
                if pid and self._process_check(pid):
                    raise NarrationError("another narration job is already running", 409)
            if self._has_live_narration_job():
                raise NarrationError("another narration job is already running", 409)
            with self._voice_file_lock:
                current_source, current_saved, _ = self._project_source(project_dir)
                if (
                    current_source is None
                    or not current_saved
                    or current_source["revision"] != source["revision"]
                ):
                    raise NarrationError(
                        "the saved narration source changed; save it again before recording", 409
                    )
                voice_dir = self._narration_subdir(project_dir, NARRATION_VOICE_DIR)
                out_dir = self._narration_subdir(voice_dir, NARRATION_OUT_DIR)
                lines_path = self._write_narration_lines(voice_dir, source["lines"])
                stop_file = out_dir / NARRATION_STOP_NAME
                _unlink(stop_file)
                command = self._narration_command(
                    lines_path,
                    out_dir,
                    voice,
                    no_asr,
                    only_ids=only_ids,
                    retry_ids=retry_ids,
                    stop_file=stop_file,
                )
                job = _NarrationJob(
                    job_id=secrets.token_hex(8),
                    project=slug,
                    voice=voice,
                    sentence_count=len(selected_lines),
                    total_lines=len(source["lines"]),
                    no_asr=no_asr,
                    out_dir=out_dir,
                    source_revision=source["revision"],
                    only_ids=only_ids,
                    retry_ids=retry_ids,
                    stop_file=stop_file,
                )
                job.status = "running"
                self._persist_job(job)
                self._active_job = job
            child_env = os.environ.copy()
            child_env["PYTHONUNBUFFERED"] = "1"
            child_env["PYTHONIOENCODING"] = "utf-8"
            try:
                job.process = self._process_factory(
                    command,
                    cwd=str(self.repo_root),
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    bufsize=1,
                    env=child_env,
                )
            except Exception as error:
                job.status = "failed"
                job.error = f"could not start the narration job: {error}"
                job.finished_at = narration_now()
                job.updated_at = job.finished_at
                self._persist_job(job)
                raise NarrationError("could not start the narration job", 503) from None
            pid = getattr(job.process, "pid", None)
            if isinstance(pid, int) and not isinstance(pid, bool):
                job.pid = pid
            job.thread = threading.Thread(
                target=self._watch_narration,
                args=(job,),
                name=f"narration-{job.job_id}",
                daemon=True,
            )
            self._persist_job(job)
            started = self._public_job_state(job.state(), slug)
            job.thread.start()
            return started

    def stop_narration(self, project: Any) -> dict[str, Any]:
        project_dir = self._narration_project_dir(project)
        slug = project_dir.name
        state = self._narration_status_for(slug, project_dir)
        if state.get("status") not in {"queued", "running", "orphaned"}:
            raise NarrationError("no narration job is running", 409)
        with self._job_lock:
            voice_dir = self._voice_dir(project_dir, create=False)
            if voice_dir is None:
                raise NarrationError("no narration job is running", 409)
            out_dir = voice_dir / NARRATION_OUT_DIR
            if not os.path.lexists(out_dir) or _is_link(out_dir) or not out_dir.is_dir():
                raise NarrationError("narration output is unavailable", 500)
            stop_file = out_dir / NARRATION_STOP_NAME
            if os.path.lexists(stop_file) and (_is_link(stop_file) or not stop_file.is_file()):
                raise NarrationError("could not request a stop", 500)
            try:
                stop_file.write_text("stop\n", encoding="utf-8")
            except OSError:
                raise NarrationError("could not request a stop", 500) from None
            active = self._active_job
            if active is not None and active.job_id == state.get("jobId"):
                active.stop_requested = True
                active.updated_at = narration_now()
                self._persist_job(active)
            else:
                persisted = self._read_persisted_job(project_dir, slug)
                if persisted is not None:
                    persisted["stopRequested"] = True
                    persisted["updatedAt"] = narration_now()
                    self._write_status(project_dir, persisted)
        return self._narration_status_for(slug, project_dir)

    def _scrub_narration_text(self, text: str) -> str:
        token = ""
        try:
            token = (self._token_provider() or "").strip()
        except Exception:
            token = ""
        if not token:
            token = (os.environ.get("AI33_API") or "").strip()
        return text.replace(token, "***") if token else text

    def _consume_narration_line(self, job: _NarrationJob, raw: str) -> None:
        line = str(raw).rstrip("\r\n")
        if not line:
            return
        line = self._scrub_narration_text(line)[:500]
        job.log_tail.append(line)
        if len(job.log_tail) > NARRATION_LOG_LINES:
            del job.log_tail[:-NARRATION_LOG_LINES]
        stopped = NARRATION_STOPPED_RE.match(line)
        if stopped:
            job.stopped = True
            job.stop_requested = True
            job.updated_at = narration_now()
            self._persist_job(job)
            return
        error_match = NARRATION_LINE_ERROR_RE.match(line)
        if error_match:
            line_id = error_match.group(1)
            message = error_match.group(2).strip()
            for result in reversed(job.results):
                if result.get("id") == line_id and result.get("status") == "failed":
                    result["error"] = message[:500]
                    break
            job.updated_at = narration_now()
            self._persist_job(job)
            return
        match = NARRATION_PROGRESS_RE.match(line)
        if not match:
            return
        line_id = match.group(1)
        status = match.group(3)
        duration = float(match.group(2))
        job.processed += 1
        if status == "failed":
            job.failed_lines += 1
        record = {
            "id": line_id,
            "status": status,
            "duration": duration,
            "asr": match.group(4),
        }
        existing = next(
            (item for item in job.results if item.get("id") == line_id), None
        )
        if existing is not None:
            existing.update(record)
        elif len(job.results) < NARRATION_MAX_LINES:
            job.results.append(record)
        job.updated_at = narration_now()
        self._persist_job(job)

    def _watch_narration(self, job: _NarrationJob) -> None:
        code: int | None = None
        failure: str | None = None
        try:
            stream = getattr(job.process, "stdout", None)
            if stream is not None:
                for raw in stream:
                    self._consume_narration_line(job, raw)
            code = job.process.wait()
        except Exception as error:
            failure = str(error)
        job.finished_at = narration_now()
        job.updated_at = job.finished_at
        if isinstance(code, int) and not isinstance(code, bool):
            job.exit_code = code
        if failure is not None:
            job.status = "failed"
            job.error = f"narration helper failed: {failure}"
        elif job.stopped and job.failed_lines == 0:
            job.status = "stopped"
            job.error = None
        elif job.exit_code != 0:
            job.status = "failed"
            first_failure = next(
                (
                    item
                    for item in job.results
                    if item.get("status") == "failed" and item.get("error")
                ),
                None,
            )
            if first_failure is not None:
                job.error = str(first_failure.get("error"))
            elif job.failed_lines:
                job.error = (
                    f"{job.failed_lines} narration line(s) failed; "
                    "inspect the log and retry unfinished lines"
                )
            else:
                job.error = (
                    job.log_tail[-1]
                    if job.log_tail
                    else f"narration helper exited with code {code}"
                )
        elif job.processed < job.sentence_count:
            if job.stop_requested:
                job.status = "stopped"
                job.error = None
            else:
                job.status = "failed"
                job.error = (
                    f"narration stopped after {job.processed} of {job.sentence_count} sentences"
                )
        else:
            job.status = "completed"
        if job.error:
            job.error = self._scrub_narration_text(str(job.error))[:1500]
        self._persist_job(job)
        job.finalized = True
        with self._job_lock:
            if self._active_job is job:
                self._active_job = None
