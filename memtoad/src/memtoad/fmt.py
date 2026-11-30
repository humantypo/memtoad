"""Strict JSON and the record file format (design §4.1, "The file format").

A record file is:

    ---
    { ...strict JSON front matter... }
    ---
    body, kept byte for byte

The front matter ends at the first line after line 1 that is exactly ``---``. That is safe because a JSON
string can't hold a raw newline, so no JSON value can produce such a line.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile

DELIM = "---"


# Characters that could change what a terminal shows: controls, and the bidirectional overrides.
_UNSAFE = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f\u200e\u200f\u202a-\u202e\u2066-\u2069]")


def printable(text) -> str:
    """Text safe to print: record text is the project's, and may hold anything."""
    return _UNSAFE.sub("\ufffd", str(text))


class FormatError(ValueError):
    """A file is not in the strict format."""


def _reject_duplicates(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise FormatError(f"duplicate key {key!r}")
        obj[key] = value
    return obj


def _reject_constant(name):
    raise FormatError(f"{name} is not allowed")


def loads(text: str):
    """Parse strict JSON: no duplicate keys, no NaN or Infinity, no byte-order mark."""
    if text.startswith("\ufeff"):
        raise FormatError("a byte-order mark is not allowed")
    try:
        return json.loads(text, object_pairs_hook=_reject_duplicates, parse_constant=_reject_constant)
    except FormatError:
        raise
    except json.JSONDecodeError as exc:
        raise FormatError(f"invalid JSON: {exc}") from None


def dumps(obj) -> str:
    """Canonical JSON: sorted keys, two-space indent, non-ASCII kept. No trailing newline."""
    return json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False)


def decode(data: bytes) -> str:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise FormatError(f"not UTF-8: {exc}") from None
    if text.startswith("\ufeff"):
        raise FormatError("a byte-order mark is not allowed")
    return text


def parse_record(data: bytes):
    """Split a record file into (front matter dict, body str). The body is returned exactly as stored."""
    meta, _front, body = parse_record_raw(data)
    return meta, body


def parse_record_raw(data: bytes):
    """Like parse_record, plus the front matter text as stored, for the canonical-form check."""
    text = decode(data)
    if not text.startswith(DELIM + "\n"):
        raise FormatError("line 1 must be exactly '---'")
    start = len(DELIM) + 1
    pos = start
    while True:
        nl = text.find("\n", pos)
        line = text[pos:] if nl == -1 else text[pos:nl]
        if line == DELIM:
            front = text[start:pos]
            body = "" if nl == -1 else text[nl + 1:]
            break
        if nl == -1:
            raise FormatError("no closing '---' line after the front matter")
        pos = nl + 1
    if "\r" in front:
        raise FormatError("front matter must use \\n line endings, not \\r\\n")
    meta = loads(front)
    if not isinstance(meta, dict):
        raise FormatError("front matter must be a JSON object")
    return meta, front, body


def emit_record(meta: dict, body: str) -> str:
    return f"{DELIM}\n{dumps(meta)}\n{DELIM}\n{body}"


def text_hash(body: str) -> str:
    """A record's text hash: its body only, so front-matter changes never count as a change of text (§4.1)."""
    return "sha256:" + hashlib.sha256(body.encode("utf-8")).hexdigest()


def is_canonical_front(meta: dict, front: str) -> bool:
    """Canonical is a formatting rule only: the fields as written, with sorted keys and two-space indent."""
    return front == dumps(meta) + "\n"


def _file_mode(path) -> int:
    if os.path.exists(path):
        return os.stat(path).st_mode & 0o777
    umask = os.umask(0)
    os.umask(umask)
    return 0o666 & ~umask


def write_text(path, text: str) -> None:
    """Write atomically: a temp file in the same directory, then a rename, so a crash never truncates a file."""
    directory = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(prefix=".memtoad-", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        os.chmod(tmp, _file_mode(path))  # mkstemp makes 0600; keep the file's own mode
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise
