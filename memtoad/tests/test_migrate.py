import json
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

import memtoad_testkit  # noqa: F401  (puts src on sys.path)
from memtoad import check, fmt, layout, migrate

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
NOSTORE = os.path.join(FIXTURES, "nostore", "diary")
STORE = os.path.join(FIXTURES, "store", "diary")
EXPORT = os.path.join(FIXTURES, "store", "export.jsonl")
DATE = "2026-11-29"
HAVE_GIT = shutil.which("git") is not None


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class MigrateCase(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.tmp = tempfile.mkdtemp(prefix="memtoad-migrate-")
        subprocess.run(["git", "init", "-q", self.tmp], check=True)
        self.out = os.path.join(self.tmp, "out")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def copy(self, src, name="diary"):
        dst = os.path.join(self.tmp, name)
        shutil.copytree(src, dst)
        return dst

    def edit(self, path, old, new):
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn(old, text)
        fmt.write_text(path, text.replace(old, new, 1))

    def parse(self, path):
        with open(path, "rb") as fh:
            return fmt.parse_record(fh.read())

    def records(self, out=None):
        return {r.id: r for r in layout.load(out or self.out).records}

    def run_ok(self, diary, **kw):
        kw.setdefault("date", DATE)
        result = migrate.run(diary, self.out, **kw)
        self.assertEqual(result.errors, [], result.errors)
        self.assertTrue(result.written)
        return result


class NoStore(MigrateCase):
    def test_migrates_and_verifies(self):
        result = self.run_ok(NOSTORE)
        self.assertEqual(result.mode, "shared")
        recs = self.records()
        self.assertEqual(sorted(recs), sorted([
            "retries-use-backoff", "retries-are-fixed-interval", "cache-is-per-endpoint", "check-before-the-call",
            "committer-style-heading",
            "old-install-script-lesson", "state", "architectural_decisions", "lessons_learned", "session_context"]))
        self.assertEqual(check.run(self.out, use_git=False).diary.problems, [])

    def test_entries_are_verbatim_and_principles(self):
        self.run_ok(NOSTORE)
        rec = self.records()["retries-use-backoff"]
        self.assertEqual(rec.meta, {"id": "retries-use-backoff", "kind": "decision", "date": "2026-11-18",
                                    "level": "principle", "supersedes": ["retries-are-fixed-interval"]})
        self.assertTrue(rec.body.startswith("## retries-use-backoff (November 18, 2026)\n"))
        self.assertIn("### Why", rec.body)  # a sub-section stays in its entry
        self.assertIn("## not-a-heading-inside-a-fence", rec.body)  # a fenced heading isn't an entry
        self.assertFalse(rec.body.endswith("\n"))
        # The 2.0 label stays in the verbatim heading, so the text hash doesn't move; front matter carries the relation.
        self.assertIn("superseded by retries-use-backoff", self.records()["retries-are-fixed-interval"].body)
        self.assertEqual(self.records()["retries-are-fixed-interval"].meta["date"], "2026-06")

    def test_odd_lines_are_carried(self):
        self.run_ok(NOSTORE)
        carried = self.records()["architectural_decisions"]
        self.assertEqual(carried.meta["source"], "memtoad/tests/fixtures/nostore/diary/architectural_decisions.md")
        for text in ("Design principles for the fixture project.", "Last full review: November 20, 2026",
                     "### a-deeper-heading-before-any-entry", "Text under a heading that isn't an entry",
                     "# 2026 divider"):
            self.assertIn(text, carried.body)
        self.assertNotIn("# Architectural Decisions", carried.body)  # the file title is structure
        # In 2.0 an entry runs to the next heading, so a line after the last entry's `---` is part of that entry.
        self.assertIn("---\nA loose line between entries", self.records()["old-install-script-lesson"].body)

    def test_session_context(self):
        self.run_ok(NOSTORE)
        state = self.records()["state"]
        self.assertEqual(state.meta["date"], "2026-11-20")  # from the Last updated line
        self.assertTrue(state.body.startswith("## Arc\n"))
        for name in ("## Current State", "## Most Recent Sessions", "### November 20, 2026"):
            self.assertIn(name, state.body)
        self.assertNotIn("Open Items", state.body)
        carried = self.records()["session_context"].body
        for text in ("# Session Context — Fixture", "## Open Items", "- Ship 1.1.", "## Key Diary Files"):
            self.assertIn(text, carried)

    def test_every_line_is_accounted_for_once(self):
        result = self.run_ok(NOSTORE)
        for source in result.sources:
            nonblank = {i for i, l in enumerate(source.lines) if l.strip()}
            self.assertEqual(set(source.claims), nonblank, source.rel)

    def test_output_is_deterministic(self):
        self.run_ok(NOSTORE)
        first = self.snapshot(self.out)
        second_out = os.path.join(self.tmp, "out2")
        migrate.run(NOSTORE, second_out, date=DATE)
        self.assertEqual(self.snapshot(second_out), first)

    def snapshot(self, root):
        files = {}
        for dirpath, _dirs, names in os.walk(root):
            for name in names:
                path = os.path.join(dirpath, name)
                with open(path, "rb") as fh:
                    files[os.path.relpath(path, root)] = fh.read()
        return files

    def test_report_has_no_line_text(self):
        self.run_ok(NOSTORE)
        with open(os.path.join(self.out, migrate.REPORT_JSON), encoding="utf-8") as fh:
            report = fh.read()
        for text in ("thundering herd", "Ship 1.1", "fixture project is at version"):
            self.assertNotIn(text, report)
        data = json.loads(report)
        self.assertTrue(data["ok"])
        self.assertEqual(data["files"]["memtoad/tests/fixtures/nostore/diary/session_context.md"]["counts"],
                         {"a": 7, "b": 1, "c": 6})

    def test_the_diary_is_never_written(self):
        diary = self.copy(NOSTORE)
        before = self.snapshot(diary)
        self.run_ok(diary)
        self.assertEqual(self.snapshot(diary), before)


class AuthorSlugs(MigrateCase):
    """Text after a heading's date makes 2.0's slug rule fold the date into the id. Without a store nothing recorded
    that id, and the author's cross-references use the leading slug, so that is the id."""

    HEADINGS = ("## queue-before-cache (July 2026) (→ ADR-0001)\n\nThe queue rule.\n\n---\n\n"
                "## inline-config-only (June 2026) — SUPERSEDED July 2026\n\nOld rule. (→ queue-before-cache)\n\n---\n\n"
                "## a-long-author-slug-that-runs-past-the-sixty-character-cut (July 2026) (→ ADR-0007)\n\nLong.\n\n---\n\n"
                "## parse-MixedCase-names (June 2026)\n\nMixed case.\n\n---\n\n"
                "## one-cache-per-node (July 2026) — ⛔ SUPERSEDED (August 6, 2026)\n\nOne cache.\n\n---\n\n")

    def diary_with_odd_headings(self):
        diary = self.copy(NOSTORE)
        path = os.path.join(diary, "architectural_decisions.md")
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        at = text.index("\n## ") + 1
        fmt.write_text(path, text[:at] + self.HEADINGS + text[at:])
        return diary

    def test_the_leading_slug_is_the_id(self):
        diary = self.diary_with_odd_headings()
        self.run_ok(diary)
        recs = self.records()
        self.assertIn("queue-before-cache", recs)
        self.assertIn("inline-config-only", recs)
        self.assertNotIn("queue-before-cache-july-2026", recs)
        self.assertEqual(recs["queue-before-cache"].meta["date"], "2026-07")
        self.assertEqual(recs["a-long-author-slug-that-runs-past-the-sixty-character-cut"].meta["date"], "2026-07")
        self.assertEqual(recs["parse-mixedcase-names"].meta["date"], "2026-06")  # ids are lowercase
        self.assertEqual(recs["one-cache-per-node"].meta["date"], "2026-07")  # not the later note's date
        from memtoad_testkit import compare_migration
        self.assertEqual(compare_migration.compare(diary, self.out)[1], {})


class Store(MigrateCase):
    def test_migrates_from_the_export(self):
        result = self.run_ok(STORE, export_path=EXPORT)
        self.assertEqual(result.export_used, 3)
        self.assertEqual(result.export_skipped, {"diary (diary-chunk)": 3, "project_rows": 1})
        self.assertEqual(result.not_migrated, ["memstore/"])
        rec = self.records()["queue-is-tracked"]
        self.assertEqual(rec.meta["level"], "detail")
        self.assertEqual(rec.meta["index"], "Queue is tracked (Nov 18, 2026), active")  # verbatim: nothing is dropped
        self.assertEqual(self.records()["queue-is-tracked"].meta["supersedes"], ["queue-is-advice"])  # digest label
        self.assertTrue(rec.meta["digest"].startswith("**Queue is tracked (Nov 18, 2026).**"))
        with open(EXPORT, encoding="utf-8") as fh:
            docs = {r["id"]: r["document"] for r in map(json.loads, fh) if r["metadata"]["kind"] == "diary-entry"}
        for rid, doc in docs.items():
            self.assertEqual(self.records()[rid.split("#")[1]].body, doc)  # byte for byte
        self.assertIn("naïve café", self.records()["status-words-go-stale"].body)
        self.assertEqual(self.records()["queue-is-advice"].meta["date"], "2026-06")
        self.assertEqual(check.run(self.out, use_git=False).diary.problems, [])

    def test_divergent_session_context_is_carried_whole(self):
        self.run_ok(STORE, export_path=EXPORT)
        self.assertEqual(self.records()["state"].body, "")
        self.assertEqual(self.records()["state"].meta["date"], DATE)  # no Last updated line: the migration date
        self.assertIn("## Currently Working On", self.records()["session_context"].body)

    def test_a_store_needs_the_export(self):
        with self.assertRaisesRegex(migrate.MigrateError, "memstore export"):
            migrate.run(STORE, self.out, date=DATE)

    def test_digest_with_no_archived_text(self):
        export = os.path.join(self.tmp, "export.jsonl")
        with open(EXPORT, encoding="utf-8") as fh:
            rows = [l for l in fh if '"id": "diary/lessons_learned#status-words-go-stale"' not in l]
        fmt.write_text(export, "".join(rows))
        result = migrate.run(STORE, self.out, export_path=export, date=DATE)
        self.assertTrue(any("the export has no archived text" in e for e in result.errors), result.errors)
        self.assertFalse(result.written)
        self.assertFalse(os.path.exists(os.path.join(self.out, "records")))
        self.assertTrue(os.path.exists(os.path.join(self.out, migrate.REPORT_MD)))

    def test_orphan_export_row_stops_migration(self):
        export = os.path.join(self.tmp, "export.jsonl")
        shutil.copy(EXPORT, export)
        row = {"id": "diary/lessons_learned#renamed-away", "document": "## renamed-away (June 2026)\n\nOnly here.",
               "metadata": {"kind": "diary-entry", "date": "2026-06"}}
        with open(export, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row) + "\n")
        result = migrate.run(STORE, self.out, export_path=export, date=DATE)
        self.assertTrue(any("renamed-away" in e and "no digest or entry points to" in e for e in result.errors))

    def test_a_customised_region_header_is_carried(self):
        diary = self.copy(STORE)
        self.edit(os.path.join(diary, "architectural_decisions.md"),
                  "**Index** (newest first; the digests below follow the same order)",
                  "**Index** (newest first; our own note about the order)")
        self.run_ok(diary, export_path=EXPORT)
        self.assertIn("**Index** (newest first; our own note about the order)",
                      self.records()["architectural_decisions"].body)
        self.assertIsNotNone(self.records()["queue-is-tracked"].meta.get("index"))  # still read as the Index

    def test_index_count_mismatch_carries_the_index(self):
        diary = self.copy(STORE)
        self.edit(os.path.join(diary, "lessons_learned.md"), "- Status words go stale (Nov 2, 2026)\n", "")
        result = self.run_ok(diary, export_path=EXPORT)
        self.assertTrue(any("0 Index lines but 1 digests" in w for w in result.warnings), result.warnings)
        self.assertIsNone(self.records()["status-words-go-stale"].meta.get("index"))


class Labels(MigrateCase):
    def test_labels_become_front_matter_without_rows(self):
        result = self.run_ok(NOSTORE)
        recs = self.records()
        self.assertEqual(recs["old-install-script-lesson"].meta["retired"],
                         {"date": "2026-11", "reason": "the install scripts were removed"})
        self.assertEqual(recs["retries-use-backoff"].meta["supersedes"], ["retries-are-fixed-interval"])
        self.assertNotIn("retired", recs["committer-style-heading"].meta)  # not 2.0's label grammar: in force
        self.assertNotIn("supersedes", recs["committer-style-heading"].meta)
        self.assertEqual(len(result.labels), 2)
        self.assertFalse(os.path.exists(os.path.join(self.out, "records", "queue.json")))

    def test_sept_and_short_months(self):
        diary = self.copy(NOSTORE)
        self.edit(os.path.join(diary, "lessons_learned.md"), "retired Nov 2026:", "retired Sept 2026:")
        self.run_ok(diary)
        self.assertEqual(self.records()["old-install-script-lesson"].meta["retired"]["date"], "2026-09")

    def test_malformed_label_stops(self):
        diary = self.copy(NOSTORE)
        self.edit(os.path.join(diary, "architectural_decisions.md"), "superseded by retries-use-backoff",
                  "superseded by Retries_Use_Backoff")
        result = migrate.run(diary, self.out, date=DATE)
        self.assertTrue(any("looks labelled but does not match" in e for e in result.errors), result.errors)
        self.assertFalse(result.written)

    def test_missing_successor_stops(self):
        diary = self.copy(NOSTORE)
        self.edit(os.path.join(diary, "architectural_decisions.md"), "superseded by retries-use-backoff",
                  "superseded by no-such-entry")
        result = migrate.run(diary, self.out, date=DATE)
        self.assertTrue(any("'no-such-entry', which isn't an entry" in e for e in result.errors), result.errors)

    def test_verify_catches_a_label_lost_in_front_matter(self):
        result = self.run_ok(NOSTORE)
        path = os.path.join(self.out, "records", "decisions", "retries-use-backoff.md")
        meta, body = self.parse(path)
        del meta["supersedes"]
        fmt.write_text(path, fmt.emit_record(meta, body))
        result.errors = []
        migrate.verify(result, self.out, None)
        self.assertTrue(any("retries-are-fixed-interval was out of force in 2.0" in e for e in result.errors),
                        result.errors)


FLAG = "- Possible supersession, not applied: cache-is-per-endpoint narrows retries-are-fixed-interval."


def seed(quote=FLAG, file="diary/session_context.md", **fields):
    return dict({"file": file, "quote": quote, "found_by": "compaction", "subject": "retries-are-fixed-interval",
                 "by": "cache-is-per-endpoint"}, **fields)


class Seeds(MigrateCase):
    def seeds(self, *seeds):
        path = os.path.join(self.tmp, "seeds.json")
        fmt.write_text(path, fmt.dumps(list(seeds)) + "\n")
        return path

    def rows(self, root="records"):
        with open(os.path.join(self.out, root, "queue.json"), encoding="utf-8") as fh:
            return json.load(fh)

    def test_a_flag_is_an_open_row_and_is_carried_too(self):
        result = self.run_ok(self.copy(NOSTORE), seeds_path=self.seeds(seed()))
        row = self.rows()[0]
        self.assertEqual((row["id"], row["state"], row["found_by"], row["evidence"], row["source"], row["opened_at"]),
                         ("q-0001", "open", "compaction", FLAG, "diary/session_context.md", None))
        self.assertIn(FLAG, self.records()["session_context"].body)
        self.assertEqual(check.run(self.out, use_git=False).diary.problems, [])
        self.assertTrue(any("already out of force" in w for w in result.warnings))

    def test_a_quote_the_file_no_longer_holds_is_refused(self):
        result = migrate.run(self.copy(NOSTORE), self.out, date=DATE, seeds_path=self.seeds(seed("old text")))
        self.assertTrue(any("quote isn't in" in e for e in result.errors), result.errors)
        self.assertFalse(result.written)

    def test_bad_seeds(self):
        for fields, message in (({"subject": "state"}, "must name two different"), ({"subject": None}, "must name two"),
                                ({"by": "nope"}, "must name two"), ({"by": "retries-are-fixed-interval"}, "two different"),
                                ({"found_by": "owner"}, "found_by must be"), ({"file": "x.md"}, "file must be one of"),
                                ({"quote": " "}, "quote isn't in"), ({"quote": "e"}, "exactly once")):
            with self.subTest(fields):
                shutil.rmtree(os.path.join(self.tmp, "diary"), ignore_errors=True)
                out = os.path.join(self.tmp, "o-" + str(abs(hash(str(fields)))))
                result = migrate.run(self.copy(NOSTORE), out, date=DATE, seeds_path=self.seeds(seed(**fields)))
                self.assertTrue(any(message in e for e in result.errors), result.errors)
        for bad in ({"file": "f"}, dict(seed(), line=3), "x"):
            shutil.rmtree(os.path.join(self.tmp, "diary"), ignore_errors=True)
            with self.assertRaises(migrate.MigrateError):
                migrate.run(self.copy(NOSTORE), self.out, date=DATE, seeds_path=self.seeds(bad))

    def test_every_finding_is_a_row_but_an_exact_repeat_is_one(self):
        prose = seed("An odd trailing line", "diary/architectural_decisions.md", found_by="migration")
        self.run_ok(self.copy(NOSTORE), seeds_path=self.seeds(seed(), prose, seed()))
        self.assertEqual([r["evidence"] for r in self.rows()], [FLAG, "An odd trailing line"])

    def test_by_may_be_left_out(self):
        one = seed()
        del one["by"]
        self.run_ok(self.copy(NOSTORE), seeds_path=self.seeds(one))
        self.assertIsNone(self.rows()[0]["by"])

    def test_verify_compares_the_rows_with_the_seeds(self):
        result = self.run_ok(self.copy(NOSTORE), seeds_path=self.seeds(seed()))
        queue = os.path.join(self.out, "records", "queue.json")
        rows = self.rows()
        for changed in ([dict(rows[0], evidence="reworded")], [], rows + [dict(rows[0], id="q-0002")],
                        [dict(rows[0], state="dismissed", reason="x")]):
            fmt.write_text(queue, fmt.dumps(changed) + "\n")
            result.errors = []
            migrate.verify(result, self.out, None)
            self.assertTrue(any("aren't the 1 seeds" in e for e in result.errors), result.errors)

    def test_hybrid_rows_stay_in_their_files_scope(self):
        diary = self.copy(NOSTORE)
        fmt.write_text(os.path.join(self.tmp, ".gitignore"), "diary/session_context.md\n")
        prose = seed("An odd trailing line", "diary/architectural_decisions.md", found_by="migration")
        self.run_ok(diary, seeds_path=self.seeds(seed(), prose))
        self.assertEqual([r["evidence"] for r in self.rows("local")], [FLAG])
        self.assertEqual([r["evidence"] for r in self.rows()], ["An odd trailing line"])
        self.assertEqual(check.run(self.out, use_git=False).diary.problems, [])


class Refusals(MigrateCase):
    def test_empty_slug(self):
        diary = self.copy(NOSTORE)
        self.edit(os.path.join(diary, "lessons_learned.md"), "## check-before-the-call (November 19, 2026)",
                  "## !!! (November 19, 2026)")
        result = migrate.run(diary, self.out, date=DATE)
        self.assertTrue(any("no usable 2.0 slug ('')" in e for e in result.errors), result.errors)
        self.assertFalse(result.written)

    def test_undated_entry_keeps_a_null_date(self):
        diary = self.copy(NOSTORE)
        self.edit(os.path.join(diary, "lessons_learned.md"), "## check-before-the-call (November 19, 2026)",
                  "## check-before-the-call")
        result = self.run_ok(diary)
        self.assertTrue(any("undated in 2.0" in w for w in result.warnings), result.warnings)
        self.assertIsNone(self.records()["check-before-the-call"].meta["date"])  # never the migration date

    def test_cross_file_duplicate_slug(self):
        diary = self.copy(NOSTORE)
        self.edit(os.path.join(diary, "lessons_learned.md"), "## check-before-the-call (",
                  "## retries-use-backoff (")
        result = migrate.run(diary, self.out, date=DATE)
        self.assertTrue(any("'retries-use-backoff' would be used twice" in e for e in result.errors), result.errors)

    def test_bad_arguments(self):
        with self.assertRaisesRegex(migrate.MigrateError, "--date"):
            migrate.run(NOSTORE, self.out, date="2026-11")
        os.makedirs(self.out)
        fmt.write_text(os.path.join(self.out, "x"), "")
        with self.assertRaisesRegex(migrate.MigrateError, "empty directory"):
            migrate.run(NOSTORE, self.out, date=DATE)
        diary = self.copy(NOSTORE)
        with self.assertRaisesRegex(migrate.MigrateError, "inside it"):
            migrate.run(diary, os.path.join(diary, "out"), date=DATE)
        os.makedirs(os.path.join(diary, "records"))
        with self.assertRaisesRegex(migrate.MigrateError, "migrated already"):
            migrate.run(diary, os.path.join(self.tmp, "o2"), date=DATE)

    def test_outside_git(self):
        diary = self.copy(NOSTORE)
        shutil.rmtree(os.path.join(self.tmp, ".git"))
        with self.assertRaisesRegex(migrate.MigrateError, "isn't in a git repository"):
            migrate.run(diary, self.out, date=DATE)


class Verification(MigrateCase):
    def test_verify_catches_a_changed_record(self):
        result = self.run_ok(NOSTORE)
        path = os.path.join(self.out, "records", "decisions", "cache-is-per-endpoint.md")
        meta, body = self.parse(path)
        fmt.write_text(path, fmt.emit_record(meta, body.replace("An odd trailing line", "A changed line")))
        result.errors = []
        migrate.verify(result, self.out, None)
        self.assertTrue(any("not found at its place in cache-is-per-endpoint" in e for e in result.errors))

    def test_verify_catches_a_dropped_carried_line(self):
        result = self.run_ok(NOSTORE)
        path = os.path.join(self.out, "records", "carried", "architectural_decisions.md")
        meta, body = self.parse(path)
        fmt.write_text(path, fmt.emit_record(meta, body.replace("# 2026 divider", "")))
        result.errors = []
        migrate.verify(result, self.out, None)
        self.assertTrue(any("not found at its place in architectural_decisions" in e for e in result.errors))

    def test_verify_catches_an_export_mismatch(self):
        result = self.run_ok(STORE, export_path=EXPORT)
        path = os.path.join(self.out, "records", "lessons", "status-words-go-stale.md")
        meta, body = self.parse(path)
        fmt.write_text(path, fmt.emit_record(meta, body.replace("café", "cafe")))
        result.errors = []
        migrate.verify(result, self.out, EXPORT)
        self.assertTrue(any("differs from the export byte for byte" in e for e in result.errors), result.errors)


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class TrackingFromGit(MigrateCase):
    def repo(self, gitignore):
        top = os.path.join(self.tmp, "repo")
        os.makedirs(top)
        subprocess.run(["git", "init", "-q", top], check=True)
        shutil.copytree(NOSTORE, os.path.join(top, "diary"))
        if gitignore:
            fmt.write_text(os.path.join(top, ".gitignore"), gitignore)
        return os.path.join(top, "diary")

    def test_shared(self):
        result = self.run_ok(self.repo(""))
        self.assertEqual(result.mode, "shared")
        self.assertFalse(os.path.exists(os.path.join(self.out, "local")))

    def test_hybrid(self):
        result = self.run_ok(self.repo("# Memtoad [mode: hybrid]\ndiary/session_context.md\n"))
        self.assertEqual(result.mode, "hybrid")
        recs = self.records()
        self.assertEqual(recs["state"].root.scope, "local")
        self.assertEqual(recs["session_context"].root.scope, "local")
        self.assertEqual(recs["architectural_decisions"].root.scope, "tracked")
        self.assertEqual(recs["retries-use-backoff"].root.scope, "tracked")
        self.assertEqual(layout.load(self.out).mode, "hybrid")

    def test_hybrid_with_no_session_file_is_still_hybrid(self):
        diary = self.repo("diary/session_context.md\n")
        os.remove(os.path.join(diary, "session_context.md"))
        result = self.run_ok(diary)
        self.assertEqual(result.mode, "hybrid")  # git says so, though the ignored file is absent
        self.assertEqual(layout.load(self.out).mode, "hybrid")
        self.assertTrue(os.path.isdir(os.path.join(self.out, "local")))

    def test_private(self):
        result = self.run_ok(self.repo("diary/\nCLAUDE.md\n"))
        self.assertEqual(result.mode, "private")
        self.assertFalse(os.path.exists(os.path.join(self.out, "records")))
        self.assertEqual({r.root.scope for r in self.records().values()}, {"local"})

    def test_unsupported_combination(self):
        with self.assertRaisesRegex(migrate.MigrateError, "unsupported tracking"):
            migrate.run(self.repo("diary/lessons_learned.md\n"), self.out, date=DATE)


if __name__ == "__main__":
    unittest.main()
