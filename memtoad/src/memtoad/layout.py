"""Find the record roots, derive the mode, and load records and queues (design §4.1, §4.2, §4.11).

Loading never raises on a bad file: it records a problem against the path and moves on, so `check` can
report everything in one pass.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from memtoad import fmt, model

# (directory under diary/, scope). The order matters: tracked before local (design §4.8, step 2).
ROOTS = (("records", "tracked"), ("local", "local"))
QUEUE_FILE = "queue.json"

# Everything else a root may hold besides state.md and the record subdirectories (§4.4, §4.6, §4.9, §4.11).
# Anything not listed is reported, so a misnamed file or directory can't silently drop out of the records.
OTHER_FILES = (QUEUE_FILE, ".render-manifest.json", "misses.md", "session_context.md")

MODES = {
    ("tracked",): "shared",
    ("tracked", "local"): "hybrid",
    ("local",): "private",
}


@dataclass
class Root:
    name: str
    scope: str
    path: str


@dataclass
class Record:
    id: str
    kind: str
    meta: dict
    body: str
    path: str
    root: Root
    subdir: str  # "decisions", "lessons", "goals", "carried", or "" for state.md

    def searchable_text(self) -> str:
        """The text evidence may quote: the body, plus the Index line and digest."""
        parts = [self.body]
        for key in ("index", "digest"):
            value = self.meta.get(key)
            if isinstance(value, str):
                parts.append(value)
        return "\n".join(parts)


@dataclass
class Queue:
    path: str
    root: Root
    rows: list


@dataclass
class Problem:
    level: str  # "error" or "warning"
    path: str
    message: str


@dataclass
class Diary:
    path: str
    roots: list
    mode: str
    records: list = field(default_factory=list)
    queues: list = field(default_factory=list)
    problems: list = field(default_factory=list)
    stage: list = field(default_factory=list)  # what git tracks of the diary, to stage by name (scope.py)
    asks: list = field(default_factory=list)  # (entry, what, tracked, may hold a conversation): a question (scope.py)
    hidden: bool = False  # Private, with the diary's rule in .git/info/exclude: memtoad leaves no trace in git (scope.py)

    @property
    def ignore_file(self) -> str:
        """Where an answer about an assistant file is written."""
        return ".git/info/exclude" if self.hidden else ".gitignore"

    def error(self, path, message):
        self.problems.append(Problem("error", path, message))

    def warning(self, path, message):
        self.problems.append(Problem("warning", path, message))


def find_roots(diary_path: str) -> list:
    roots = []
    for name, scope in ROOTS:
        path = os.path.join(diary_path, name)
        if os.path.isdir(path):
            roots.append(Root(name, scope, path))
    return roots


def derive_mode(roots) -> str:
    """Shared when only records/ exists, Hybrid when both do, Private when only local/ does (§4.11)."""
    return MODES.get(tuple(r.scope for r in roots), "none")


def _record_files(diary, root: Root):
    for name in sorted(os.listdir(root.path)):
        path = os.path.join(root.path, name)
        if name == model.STATE_FILE and os.path.isfile(path):
            yield "", path
        elif name in model.KIND_DIRS and os.path.isdir(path):
            for inner in sorted(os.listdir(path)):
                inner_path = os.path.join(path, inner)
                if inner.endswith(".md") and os.path.isfile(inner_path):
                    yield name, inner_path
                elif inner != ".DS_Store":
                    diary.warning(inner_path, f"not read: {name}/ holds only <id>.md record files")
        elif name in OTHER_FILES and os.path.isfile(path):
            continue
        elif name != ".DS_Store":
            diary.warning(path, "not read: not a record, a record directory or a known diary file")


def _load_record(diary: Diary, root: Root, subdir: str, path: str):
    with open(path, "rb") as fh:
        data = fh.read()
    try:
        meta, body = fmt.parse_record(data)
    except fmt.FormatError as exc:
        diary.error(path, str(exc))
        return None
    problems = model.validate_record(meta)
    for message in problems:
        diary.error(path, message)
    kind, rec_id = meta.get("kind"), meta.get("id")
    if not isinstance(kind, str) or kind not in model.KINDS or not isinstance(rec_id, str):
        return None

    if subdir == "":
        if kind != "state":
            diary.error(path, f"{model.STATE_FILE} must hold the state record, not kind {kind!r}")
    else:
        if kind not in model.KIND_DIRS[subdir]:
            diary.error(path, f"kind {kind!r} doesn't belong in {subdir}/")
        expected = rec_id + ".md"
        if os.path.basename(path) != expected:
            diary.error(path, f"file name must be {expected!r}, from its id")
    return Record(rec_id, kind, meta, body, path, root, subdir)


def _load_queue(diary: Diary, root: Root):
    path = os.path.join(root.path, QUEUE_FILE)
    if not os.path.isfile(path):
        return None
    with open(path, "rb") as fh:
        data = fh.read()
    try:
        rows = fmt.loads(fmt.decode(data))
    except fmt.FormatError as exc:
        diary.error(path, str(exc))
        return None
    if not isinstance(rows, list):
        diary.error(path, "a queue file must be a JSON list of rows")
        return None
    return Queue(path, root, rows)


def load(diary_path: str) -> Diary:
    roots = find_roots(diary_path)
    diary = Diary(diary_path, roots, derive_mode(roots))
    if not roots:
        diary.error(diary_path, "no records: neither diary/records/ nor diary/local/ exists")
        return diary
    for root in roots:
        for subdir, path in _record_files(diary, root):
            record = _load_record(diary, root, subdir, path)
            if record is not None:
                diary.records.append(record)
        queue = _load_queue(diary, root)
        if queue is not None:
            diary.queues.append(queue)
    return diary
