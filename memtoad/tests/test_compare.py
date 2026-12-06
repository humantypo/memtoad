"""The one-shot comparison (compare_migration.py) must catch what it exists to catch."""

import json
import os
import re
import shutil
import subprocess
import unittest

import memtoad_testkit  # noqa: F401  (puts src on sys.path)
from memtoad_testkit import compare_migration
from memtoad import fmt
from test_migrate import EXPORT, HAVE_GIT, NOSTORE, STORE, MigrateCase


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class Compare(MigrateCase):
    def edit_file(self, rel, change):
        path = os.path.join(self.out, "records", *rel.split("/"))
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        new = change(text)
        self.assertNotEqual(new, text)
        fmt.write_text(path, new)

    def fresh(self, diary, export=None):
        self.out = os.path.join(self.tmp, "out-%d" % len(os.listdir(self.tmp)))
        self.run_ok(diary, export_path=export)

    def found(self, diary, export=None):
        return set(compare_migration.compare(diary, self.out, export)[1])

    def test_clean_migrations_have_no_differences(self):
        for diary, export in ((NOSTORE, None), (STORE, EXPORT)):
            self.fresh(diary, export)
            self.assertEqual(self.found(diary, export), set())

    def test_hybrid_and_private(self):
        diary = self.copy(NOSTORE)
        for rule in ("diary/session_context.md\n", "diary/\n"):
            fmt.write_text(os.path.join(self.tmp, ".gitignore"), rule)
            self.fresh(diary)
            self.assertEqual(self.found(diary), set())

    def test_every_kind_of_damage_is_seen(self):
        queue, go = "decisions/queue-is-tracked.md", self.edit_file

        def extra():
            decisions = os.path.join(self.out, "records", "decisions")
            shutil.copy(os.path.join(decisions, "queue-is-tracked.md"), os.path.join(decisions, "x.md"))
            go("decisions/x.md", lambda t: t.replace('"id": "queue-is-tracked"', '"id": "x"'))

        for what, damage in (
                ("text", lambda: go(queue, lambda t: t.replace("never acted on.\n", "").replace("was never acted on.", "was"))),
                ("text", lambda: go("lessons/status-words-go-stale.md", lambda t: t + "\n")),
                ("digest", lambda: go(queue, lambda t: re.sub(r'("digest": ")', r"\1x", t))),
                ("index", lambda: go(queue, lambda t: t.replace(", active", ""))),
                ("date", lambda: go(queue, lambda t: t.replace('"date": "2026-11-18"', '"date": "2026-11-19"'))),
                ("in or out of force", lambda: go(queue, lambda t: t.replace('"queue-is-advice"', "", 1))),
                ("in or out of force", lambda: go("lessons/status-words-go-stale.md", lambda t: t.replace(
                    '"level"', '"retired": {"date": "2026-11", "reason": "x"},\n  "level"'))),
                ("missing record", lambda: os.remove(os.path.join(self.out, "records", *queue.split("/")))),
                ("record with no 2.0 entry", extra),
                ("session line not kept", lambda: go("carried/session_context.md", lambda t: t.replace("divergent", "d"))),
                ("line outside entries not kept", lambda: go("carried/lessons_learned.md", lambda t: t.replace("compacted", "c")))):
            with self.subTest(what):
                self.fresh(STORE, EXPORT)
                damage()
                self.assertIn(what, self.found(STORE, EXPORT))

    def test_a_diary_with_no_session_file(self):
        diary = self.copy(NOSTORE)
        os.remove(os.path.join(diary, "session_context.md"))
        self.fresh(diary)
        self.assertEqual(self.found(diary), set())

    def test_archived_text_nothing_points_to(self):
        self.fresh(STORE, EXPORT)
        export = os.path.join(self.tmp, "more.jsonl")
        shutil.copy(EXPORT, export)
        with open(export, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"id": "diary/lessons_learned#lost", "document": "x",
                                 "metadata": {"kind": "diary-entry"}}) + "\n")
        self.assertIn("archived text nothing points to", self.found(STORE, export))

    def test_it_shares_no_code_with_memtoad(self):
        with open(compare_migration.__file__, encoding="utf-8") as fh:
            self.assertNotRegex(fh.read(), r"(?m)^\s*(import|from) .*memtoad")

    def test_ids_are_printed_only_when_asked(self):
        self.fresh(STORE, EXPORT)
        os.remove(os.path.join(self.out, "records", "decisions", "queue-is-tracked.md"))
        for flag, shown in (([], False), (["--ids"], True)):
            res = subprocess.run([shutil.which("python3"), compare_migration.__file__, STORE, self.out, EXPORT, *flag],
                                 capture_output=True, text=True)
            self.assertEqual((res.returncode, "queue-is-tracked" in res.stdout), (1, shown), res.stdout + res.stderr)


if __name__ == "__main__":
    unittest.main()
