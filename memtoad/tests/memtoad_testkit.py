"""Shared helpers for the memtoad tests: build diaries in a temp directory.

Importing this module puts ../src on sys.path, so the tests run from a source checkout without installing:

    python3 -m unittest discover -s memtoad/tests
"""

import importlib.util
import os
import shutil
import sys
import tempfile
import unittest

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from memtoad import fmt  # noqa: E402

# The independent comparison sits beside run.py, outside the package, and shares no code with it.
_spec = importlib.util.spec_from_file_location(
    "compare_migration", os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "compare_migration.py"))
compare_migration = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(compare_migration)

KIND_SUBDIR = {"decision": "decisions", "lesson": "lessons", "purpose": "goals", "objective": "goals",
               "non-goal": "goals", "carried": "carried"}


def decision(rec_id, body="A rule and its reason.\n", **extra):
    meta = {"id": rec_id, "kind": "decision", "date": "2026-11-18", "level": "principle"}
    meta.update(extra)
    return meta, body


def lesson(rec_id, body="A lesson.\n", **extra):
    meta = {"id": rec_id, "kind": "lesson", "date": "2026-06", "level": "detail"}
    meta.update(extra)
    return meta, body


def row(row_id, subject, by, evidence, state="open", found_by="capture", **extra):
    r = {"id": row_id, "subject": subject, "by": by, "found_by": found_by, "evidence": evidence, "state": state}
    r.update(extra)
    return r


class DiaryCase(unittest.TestCase):
    """A TestCase with a fresh temp diary at self.diary."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="memtoad-test-")
        self.diary = os.path.join(self.tmp, "diary")
        os.makedirs(self.diary)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def root(self, name="records"):
        path = os.path.join(self.diary, name)
        os.makedirs(path, exist_ok=True)
        return path

    def write_record(self, meta, body, root="records", subdir=None, filename=None):
        if meta.get("kind") == "state":
            directory = self.root(root)
            filename = filename or "state.md"
        else:
            directory = os.path.join(self.root(root), subdir or KIND_SUBDIR[meta["kind"]])
            os.makedirs(directory, exist_ok=True)
            filename = filename or meta["id"] + ".md"
        path = os.path.join(directory, filename)
        fmt.write_text(path, fmt.emit_record(meta, body))
        return path

    def add(self, pair, root="records"):
        meta, body = pair
        return self.write_record(meta, body, root=root)

    def write_queue(self, rows, root="records", raw=None):
        path = os.path.join(self.root(root), "queue.json")
        fmt.write_text(path, raw if raw is not None else fmt.dumps(rows) + "\n")
        return path

    def read(self, path):
        with open(path, encoding="utf-8") as fh:
            return fh.read()

    def body_hash(self, body):
        return fmt.text_hash(body)
