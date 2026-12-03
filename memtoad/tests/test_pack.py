"""`memtoad pack` (design §4.6): everything a reviewer needs, as it was at one commit."""

import contextlib
import io
import os
import shutil
import unittest

import memtoad_testkit as kit
from memtoad import cli, pack
from test_scope import HYBRID, RepoCase, git, state


class PackCase(RepoCase):
    def setUp(self):
        super().setUp()
        self.out = os.path.join(self.tmp, "pack-out.md")

    def fill(self):
        self.add(kit.decision("rule-old", "Old text.\n"))
        self.add(kit.decision("rule-new", "## rule-new (November 2026)\n\nNew text.\r\nKept bytes  \n", supersedes=["rule-old"]))
        self.add(kit.decision("rule-detail", "Hidden in the views.\n", level="detail"))
        self.add(kit.lesson("lesson-gone", "Gone text.\n", retired={"date": "2026-11", "reason": "over"}))
        self.add(kit.lesson("lesson-one", "Lesson text.\n"))
        self.add(({"id": "why", "kind": "purpose", "date": "2026-11"}, "Keep memory usable.\n"))
        self.add(({"id": "ship", "kind": "objective", "date": "2026-11", "status": "in progress",
                   "proposed_status": {"to": "done", "date": "2026-11-27"}}, "Ship it.\n"))
        self.add(state("## Current State\n\nThe state.\n"))
        self.add(({"id": "lessons_learned", "kind": "carried", "date": "2026-11", "source": "diary/lessons_learned.md"},
                  "Partly lifted since.\n"))
        self.write_queue([
            kit.row("q-0001", "rule-detail", "rule-new", "New text.", opened_at="1525792"),
            kit.row("q-0002", "lesson-one", None, "said aloud", found_by="owner", state="dismissed", reason="still holds"),
            kit.row("q-0003", "rule-old", None, "said", found_by="owner", state="dismissed", reason="about a dead rule"),
            kit.row("q-0004", "rule-old", "rule-new", "New text.", state="applied", outcome="superseded"),
            kit.row("q-0005", "rule-detail", None, "a 2.0 line", found_by="migration", source="old/diary/lessons_learned.md")])

    def commit(self):
        git(self.top, "add", "-A")
        git(self.top, "commit", "-qm", "x")
        return git(self.top, "rev-parse", "HEAD").strip()

    def pack(self, commit="HEAD"):
        if os.path.exists(self.out):
            os.remove(self.out)
        pack.write(self.diary, commit, self.out)
        with open(self.out, encoding="utf-8", newline="") as fh:
            return fh.read()


class Contents(PackCase):
    def test_everything_in_force_in_full(self):
        self.fill()
        sha = self.commit()
        text = self.pack()
        self.assertIn(sha, text)
        for part in ("New text.\r\nKept bytes  \n", "Hidden in the views.", "Lesson text.", "Keep memory usable.", "Ship it.",
                     "in progress", "proposed: done, 2026-11-27", "The state.", "Partly lifted since.",
                     "diary/records/decisions/rule-detail.md"):
            self.assertIn(part, text)
        for gone in ("Old text.", "Gone text."):
            self.assertNotIn(gone, text)

    def test_rows(self):
        self.fill()
        self.commit()
        text = self.pack()
        for part in ("q-0001", "> New text.", "1525792", "q-0005", "old/diary/lessons_learned.md", "q-0002", "still holds"):
            self.assertIn(part, text)
        for part in ("q-0003", "q-0004", "memtoad queue"):  # a dead rule's dismissal, settled rows, commands
            self.assertNotIn(part, text)

    def test_it_says_what_is_left_out(self):
        self.fill()
        self.commit()
        for part in ("auto-memory", "CLAUDE.md", "the local queue's open rows"):
            self.assertIn(part, self.pack())

    def test_no_open_rows_is_stated(self):
        self.add(kit.decision("a"))
        self.commit()
        self.assertIn("No open rows in the tracked queue.", self.pack())

    def test_deterministic(self):
        self.fill()
        self.commit()
        self.assertEqual(self.pack(), self.pack())


class AtTheCommit(PackCase):
    def test_the_working_tree_and_index_do_not_matter(self):
        self.fill()
        first = self.commit()
        before = self.pack()
        self.add(kit.decision("rule-new", "Uncommitted.\n"))
        self.add(kit.decision("later", "Staged.\n"))
        git(self.top, "add", "diary/records/decisions/later.md")
        os.remove(os.path.join(self.diary, "records", "queue.json"))
        self.assertEqual(self.pack(), before)
        shutil.rmtree(os.path.join(self.diary, "records"))  # not even when nothing is left on disk
        self.assertEqual(self.pack(first), before)

    def test_an_older_commit(self):
        self.fill()
        first = self.commit()
        before = self.pack(first[:8])
        self.add(kit.decision("rule-new", "Later.\n"))
        self.add(kit.decision("rule-later", "Later too.\n"))
        os.remove(os.path.join(self.diary, "records", "goals", "why.md"))
        self.commit()
        self.assertEqual(self.pack(first[:8]), before)
        self.assertIn("Later.", self.pack())

    def test_attributes_do_not_drop_or_change_records(self):
        self.fill()
        with open(os.path.join(self.top, ".gitattributes"), "w") as fh:
            fh.write("*.md export-ignore\n*.md ident\n")
        self.add(kit.decision("ident", "Keyword $Id$ stays.\n"))
        self.commit()
        self.assertIn("Keyword $Id$ stays.", self.pack())

    def test_a_diary_in_a_subdirectory(self):
        self.fill()
        os.makedirs(os.path.join(self.top, "sub dir"))
        os.rename(self.diary, os.path.join(self.top, "sub dir", "diary"))
        self.diary = os.path.join(self.top, "sub dir", "diary")
        self.commit()
        self.assertIn("Hidden in the views.", self.pack())


class Refusals(PackCase):
    def refused(self, fragment, commit="HEAD"):
        with self.assertRaisesRegex(pack.PackError, fragment):
            pack.write(self.diary, commit, self.out)
        self.assertFalse(os.path.exists(self.out))

    def test_bad_commits(self):
        self.fill()
        self.refused("no commit")
        self.commit()
        for bad in ("nope", "--all", "HEAD:diary"):
            self.refused("no commit", bad)

    def test_a_commit_with_errors(self):
        self.fill()
        self.add(kit.decision("bad", supersedes=["missing"]))
        self.commit()
        self.refused("missing")

    def test_outside_git(self):
        self.fill()
        shutil.rmtree(os.path.join(self.top, ".git"))
        self.refused("git repository")

    def test_an_existing_file_is_kept(self):
        self.fill()
        self.commit()
        with open(self.out, "w") as fh:
            fh.write("mine")
        with self.assertRaisesRegex(pack.PackError, "exists"):
            pack.write(self.diary, "HEAD", self.out)
        with open(self.out) as fh:
            self.assertEqual(fh.read(), "mine")

    def test_private_has_no_pack(self):
        self.ignore("diary/\n")
        self.add(kit.decision("a"), root="local")
        self.commit()
        self.refused("no tracked records")


class Hybrid(PackCase):
    def test_local_text_stays_out_and_the_pack_says_so(self):
        self.ignore(HYBRID)
        self.add(kit.decision("a"))
        self.add(state("## Current State\n\nprivate words\n"), root="local")
        self.write_queue([kit.row("q-0001", "a", None, "private words", found_by="owner")], root="local")
        self.commit()
        text = self.pack()
        self.assertNotIn("private words", text)
        self.assertIn("No state record is tracked", text)

    def test_a_force_added_local_file_still_stays_out(self):
        self.ignore(HYBRID)
        self.add(kit.decision("a"))
        self.add(state("private words\n"), root="local")
        git(self.top, "add", "-f", "diary/local/state.md")
        self.commit()
        self.assertNotIn("private words", self.pack())


class Cli(PackCase):
    def test_cli(self):
        self.fill()
        self.commit()
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            self.assertEqual(cli.main(["pack", "--diary", self.diary, "--at", "HEAD", "--out", self.out]), 0)
            self.assertEqual(cli.main(["pack", "--diary", self.diary, "--at", "HEAD", "--out", self.out]), 1)
        self.assertTrue(os.path.exists(self.out))


if __name__ == "__main__":
    unittest.main()
