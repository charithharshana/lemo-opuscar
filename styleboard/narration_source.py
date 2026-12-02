"""Turn an English narration source into stable, natural TTS lines.

The source is the editable script. Segmentation is deterministic and shared by
Save and Generate, so the paid confirmation always names the exact lines the
helper will synthesize:

- blank lines are paragraph breaks;
- sentences are split without breaking common abbreviations, initials, decimals,
  or ellipses;
- short sentences are merged until a line is substantial (about 8-30 words) so a
  100-line script does not become 100 tiny paid requests;
- overlong sentences are split at clause boundaries or, last, at whitespace;
- existing line IDs are reused when the same text survives an edit, keeping
  saved takes attached across small rewrites.

Limits stay inside the launcher and AI33 contract: 500 lines, 4000 characters
per line, and 200,000 characters per source.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from typing import Any, Iterable

SCHEMA_VERSION = 1
SEGMENTATION_VERSION = 1
MAX_LINES = 500
MAX_TEXT_CHARS = 4000
MAX_TOTAL_CHARS = 200000
MIN_WORDS = 8
TARGET_WORDS = 28
MAX_WORDS = 55
MAX_SEGMENT_CHARS = 420
LINE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
WORD_RE = re.compile(r"[A-Za-z0-9]+(?:['\u2019-][A-Za-z0-9]+)*")
_ABBREVIATIONS = frozenset(
    {
        "mr",
        "mrs",
        "ms",
        "dr",
        "prof",
        "sr",
        "jr",
        "st",
        "mt",
        "vs",
        "etc",
        "e.g",
        "i.e",
        "cf",
        "approx",
        "dept",
        "est",
        "fig",
        "no",
        "vol",
        "al",
        "inc",
        "ltd",
        "co",
        "corp",
        "u.s",
        "u.k",
        "a.m",
        "p.m",
    }
)
_CLOSERS = "\"'\u201d\u2019)]}"


class SourceError(ValueError):
    """A user-facing source validation or segmentation failure."""


def normalize_source_text(value: Any) -> str:
    if not isinstance(value, str):
        raise SourceError("the narration source must be text")
    text = value.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        raise SourceError("write the English narration source first")
    if len(text) > MAX_TOTAL_CHARS:
        raise SourceError(
            f"the narration source must be {MAX_TOTAL_CHARS} characters or fewer"
        )
    for char in text:
        if char in "\n\t":
            continue
        if unicodedata.category(char) in ("Cc", "Cs"):
            raise SourceError("the narration source contains unsupported characters")
    return text


def word_count(text: str) -> int:
    return len(WORD_RE.findall(text))


def _is_decimal(text: str, index: int) -> bool:
    return (
        0 < index < len(text) - 1
        and text[index - 1].isdigit()
        and text[index + 1].isdigit()
    )


def _token_before(text: str, index: int) -> str:
    start = index
    while start > 0 and (text[start - 1].isalnum() or text[start - 1] in ".'\u2019"):
        start -= 1
    return text[start:index].strip(".").lower()


def _is_abbreviation(text: str, index: int) -> bool:
    token = _token_before(text, index)
    if not token:
        return False
    if token in _ABBREVIATIONS:
        return True
    # Initials: J. R. R. Tolkien, U.S.A., and similar dotted capitals.
    parts = token.split(".")
    if len(parts) > 1 and all(len(part) == 1 and part.isalpha() for part in parts):
        return True
    if len(token) == 1 and token.isalpha() and text[index - 1].isupper():
        return True
    return False


def split_sentences(paragraph: str) -> list[str]:
    """Split one whitespace-normalized paragraph into sentence-like units."""
    text = re.sub(r"\s+", " ", paragraph).strip()
    if not text:
        return []
    sentences: list[str] = []
    start = 0
    index = 0
    while index < len(text):
        char = text[index]
        if char not in ".!?":
            index += 1
            continue
        if char == "." and (_is_decimal(text, index) or _is_abbreviation(text, index)):
            index += 1
            continue
        end = index + 1
        while end < len(text) and text[end] in _CLOSERS:
            end += 1
        if end < len(text) and not text[end].isspace():
            index += 1
            continue
        sentence = text[start:end].strip()
        if sentence:
            sentences.append(sentence)
        while end < len(text) and text[end].isspace():
            end += 1
        start = end
        index = end
    tail = text[start:].strip()
    if tail:
        sentences.append(tail)
    return sentences


def _split_long_sentence(sentence: str) -> list[str]:
    if word_count(sentence) <= TARGET_WORDS and len(sentence) <= MAX_SEGMENT_CHARS:
        return [sentence]
    pieces = [
        part.strip()
        for part in re.split(r"(?<=[;:,])\s+|(?<=\u2014)\s+|(?<=\u2013)\s+", sentence)
        if part.strip()
    ]
    chunks: list[str] = []
    buffer = ""
    for piece in pieces:
        if len(piece) > MAX_SEGMENT_CHARS:
            if buffer:
                chunks.append(buffer)
                buffer = ""
            words = piece.split()
            line = ""
            for word in words:
                candidate = f"{line} {word}".strip()
                if line and len(candidate) > MAX_SEGMENT_CHARS:
                    chunks.append(line)
                    line = word
                else:
                    line = candidate
            if line:
                chunks.append(line)
            continue
        candidate = f"{buffer} {piece}".strip()
        if buffer and (
            len(candidate) > MAX_SEGMENT_CHARS or word_count(candidate) > MAX_WORDS
        ):
            chunks.append(buffer)
            buffer = piece
        else:
            buffer = candidate
            if word_count(buffer) >= TARGET_WORDS:
                chunks.append(buffer)
                buffer = ""
    if buffer:
        chunks.append(buffer)
    if len(chunks) > 1 and word_count(chunks[-1]) < MIN_WORDS:
        merged = f"{chunks[-2]} {chunks[-1]}"
        if len(merged) <= MAX_TEXT_CHARS:
            chunks[-2:] = [merged]
    return chunks


def _paragraph_segments(paragraph: str) -> list[str]:
    segments: list[str] = []
    buffer = ""
    for sentence in split_sentences(paragraph):
        for piece in _split_long_sentence(sentence):
            candidate = f"{buffer} {piece}".strip()
            if buffer and (
                len(candidate) > MAX_SEGMENT_CHARS
                or word_count(candidate) > MAX_WORDS
            ):
                segments.append(buffer)
                buffer = piece
            else:
                buffer = candidate
            if word_count(buffer) >= TARGET_WORDS:
                segments.append(buffer)
                buffer = ""
    if buffer:
        segments.append(buffer)
    return segments


def _merge_short(segments: list[str]) -> list[str]:
    """Merge tiny lines with a neighbour while keeping the reading order."""
    merged = [segment for segment in segments if segment.strip()]
    index = 0
    while index < len(merged) and len(merged) > 1:
        segment = merged[index]
        if word_count(segment) >= MIN_WORDS:
            index += 1
            continue
        if index + 1 < len(merged):
            candidate = f"{segment} {merged[index + 1]}"
            if (
                len(candidate) <= MAX_SEGMENT_CHARS
                and word_count(candidate) <= MAX_WORDS
            ):
                merged[index : index + 2] = [candidate]
                continue
        if index > 0:
            candidate = f"{merged[index - 1]} {segment}"
            if (
                len(candidate) <= MAX_SEGMENT_CHARS
                and word_count(candidate) <= MAX_WORDS
            ):
                merged[index - 1 : index + 1] = [candidate]
                index -= 1
                continue
        index += 1
    return merged


def _fit_line_count(segments: list[str]) -> list[str]:
    merged = list(segments)
    while len(merged) > MAX_LINES:
        best_index = -1
        best_words = None
        for index in range(len(merged) - 1):
            candidate = f"{merged[index]} {merged[index + 1]}"
            if len(candidate) > MAX_TEXT_CHARS:
                continue
            words = word_count(candidate)
            if best_words is None or words < best_words:
                best_words = words
                best_index = index
        if best_index < 0:
            raise SourceError(
                f"the source needs more than {MAX_LINES} lines and cannot be merged "
                f"under {MAX_TEXT_CHARS} characters per line"
            )
        merged[best_index : best_index + 2] = [
            f"{merged[best_index]} {merged[best_index + 1]}"
        ]
    return merged


def segment_narration_source(value: Any) -> list[str]:
    text = normalize_source_text(value)
    paragraphs = [
        paragraph
        for paragraph in re.split(r"\n\s*\n+", text)
        if paragraph.strip()
    ]
    segments: list[str] = []
    for paragraph in paragraphs:
        segments.extend(_paragraph_segments(paragraph))
    segments = _merge_short(segments)
    segments = _fit_line_count(segments)
    cleaned: list[str] = []
    for segment in segments:
        segment = re.sub(r"\s+", " ", segment).strip()
        if not segment:
            continue
        if len(segment) > MAX_TEXT_CHARS:
            raise SourceError(
                f"a narration line exceeds {MAX_TEXT_CHARS} characters"
            )
        cleaned.append(segment)
    if not cleaned:
        raise SourceError("write the English narration source first")
    return cleaned


def _line_key(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _next_line_id(used: set[str]) -> str:
    for index in range(1, 10000):
        candidate = f"l{index:03d}"
        if candidate not in used:
            return candidate
    raise SourceError("the source uses too many line IDs")


def assign_line_ids(
    segments: Iterable[str],
    previous: Iterable[dict[str, Any]] | None = None,
) -> list[dict[str, str]]:
    previous_ids: dict[str, list[str]] = {}
    used: set[str] = set()
    for item in previous or []:
        if not isinstance(item, dict):
            continue
        line_id = str(item.get("id") or "").strip()
        text = item.get("text")
        if (
            not line_id
            or not LINE_ID_RE.fullmatch(line_id)
            or not isinstance(text, str)
            or not text.strip()
            or line_id in used
        ):
            continue
        previous_ids.setdefault(_line_key(text), []).append(line_id)
        used.add(line_id)
    for values in previous_ids.values():
        values.reverse()
    lines: list[dict[str, str]] = []
    for segment in segments:
        key = _line_key(segment)
        available = previous_ids.get(key)
        if available:
            line_id = available.pop()
        else:
            line_id = _next_line_id(used)
        used.add(line_id)
        lines.append({"id": line_id, "text": segment})
    return lines


def build_narration_source(
    value: Any,
    previous: Iterable[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    text = normalize_source_text(value)
    segments = segment_narration_source(text)
    lines = assign_line_ids(segments, previous)
    payload = {
        "segmentation": SEGMENTATION_VERSION,
        "text": text,
        "lines": [{"id": line["id"], "text": line["text"]} for line in lines],
    }
    revision = hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode(
            "utf-8"
        )
    ).hexdigest()
    return {
        "schema": SCHEMA_VERSION,
        "segmentation": SEGMENTATION_VERSION,
        "language": "en",
        "text": text,
        "lines": lines,
        "wordCount": word_count(text),
        "charCount": len(text),
        "revision": revision,
    }


def build_source_from_lines(value: Any) -> dict[str, Any]:
    """Build a canonical source from approved complete-sentence objects."""
    if not isinstance(value, list) or not value:
        raise SourceError("approved narration must be a non-empty list of id and text lines")
    lines: list[dict[str, str]] = []
    seen: set[str] = set()
    total = 0
    for item in value:
        if not isinstance(item, dict) or set(item) != {"id", "text"}:
            raise SourceError("approved narration lines may contain only id and text")
        line_id = str(item.get("id") or "").strip()
        line_text = item.get("text")
        if not isinstance(line_text, str):
            raise SourceError("approved narration has an empty line")
        if not LINE_ID_RE.fullmatch(line_id) or line_id in seen:
            raise SourceError("approved narration has an invalid line id")
        line_text = re.sub(r"\s+", " ", line_text).strip()
        if not line_text:
            raise SourceError("approved narration has an empty line")
        if len(line_text) > MAX_TEXT_CHARS:
            raise SourceError("approved narration has an overlong line")
        total += len(line_text)
        if total > MAX_TOTAL_CHARS:
            raise SourceError("approved narration is too long")
        lines.append({"id": line_id, "text": line_text})
        seen.add(line_id)
    text = " ".join(line["text"] for line in lines)
    if len(text) > MAX_TOTAL_CHARS:
        raise SourceError("approved narration is too long")
    try:
        return canonical_source(
            {
                "schema": SCHEMA_VERSION,
                "segmentation": SEGMENTATION_VERSION,
                "language": "en",
                "text": text,
                "lines": lines,
            }
        )
    except SourceError as error:
        raise SourceError(str(error)) from None


def canonical_source(source: dict[str, Any]) -> dict[str, Any]:
    """Validate and normalize a saved source record before it is trusted."""
    if not isinstance(source, dict):
        raise SourceError("saved narration source is not valid")
    if source.get("schema") != SCHEMA_VERSION:
        raise SourceError("saved narration source has an unsupported schema")
    text = normalize_source_text(source.get("text"))
    raw_lines = source.get("lines")
    if not isinstance(raw_lines, list) or not raw_lines:
        raise SourceError("saved narration source has no lines")
    if len(raw_lines) > MAX_LINES:
        raise SourceError("saved narration source has too many lines")
    lines: list[dict[str, str]] = []
    seen: set[str] = set()
    total = 0
    for item in raw_lines:
        if not isinstance(item, dict):
            raise SourceError("saved narration source has an invalid line")
        line_id = str(item.get("id") or "").strip()
        line_text = item.get("text")
        if not LINE_ID_RE.fullmatch(line_id) or line_id in seen:
            raise SourceError("saved narration source has an invalid line id")
        if not isinstance(line_text, str) or not line_text.strip():
            raise SourceError("saved narration source has an empty line")
        line_text = re.sub(r"\s+", " ", line_text).strip()
        if len(line_text) > MAX_TEXT_CHARS:
            raise SourceError("saved narration source has an overlong line")
        total += len(line_text)
        if total > MAX_TOTAL_CHARS:
            raise SourceError("saved narration source is too long")
        lines.append({"id": line_id, "text": line_text})
        seen.add(line_id)
    joined = re.sub(r"\s+", " ", " ".join(line["text"] for line in lines)).strip()
    if joined != re.sub(r"\s+", " ", text).strip():
        raise SourceError("saved narration source lines do not match its text")
    payload = {
        "segmentation": SEGMENTATION_VERSION,
        "text": text,
        "lines": lines,
    }
    revision = hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode(
            "utf-8"
        )
    ).hexdigest()
    return {
        "schema": SCHEMA_VERSION,
        "segmentation": SEGMENTATION_VERSION,
        "language": "en",
        "text": text,
        "lines": lines,
        "wordCount": word_count(text),
        "charCount": len(text),
        "revision": revision,
    }


def source_revision(source: dict[str, Any]) -> str:
    return canonical_source(source)["revision"]
