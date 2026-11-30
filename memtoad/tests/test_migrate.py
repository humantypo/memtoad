import json
import os
import shutil
import subprocess
import tempfile
import unittest

import memtoad_testkit  # noqa: F401  (puts src on sys.path)
from memtoad import check, fmt, layout, migrate

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
NOSTORE = os.path.join(FIXTURES, "nostore", "diary")
STORE = os.path.join(FIXTURES, "store", "diary")
EXPORT = os.path.join(FIXTURES, "store", "export.jsonl")
DATE = "2026-11-29"
HAVE_GIT = shutil.which("git") is not None


class MigrateCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="memtoad-migrate-")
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
        kw.setdefault("tracking", "shared")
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
        self.assertEqual(check.run(self.out, write=False).diary.problems, [])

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
        migrate.run(NOSTORE, second_out, date=DATE, tracking="shared")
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


class Store(MigrateCase):
    def test_migrates_from_the_export(self):
        result = self.run_ok(STORE, export_path=EXPORT)
        self.assertEqual(result.export_used, 3)
        self.assertEqual(result.export_skipped, {"diary (diary-chunk)": 3, "sample_runs": 1})
        self.assertEqual(result.not_migrated, ["memstore/"])
        rec = self.records()["queue-is-tracked"]
        self.assertEqual(rec.meta["level"], "detail")
        self.assertEqual(rec.meta["index"], "Queue is tracked (Nov 18, 2026)")  # the ", active" status word dropped
        self.assertEqual(result.status_words_dropped, 1)
        self.assertEqual(self.records()["queue-is-tracked"].meta["supersedes"], ["queue-is-advice"])  # digest label
        self.assertTrue(rec.meta["digest"].startswith("**Queue is tracked (Nov 18, 2026).**"))
        with open(EXPORT, encoding="utf-8") as fh:
            docs = {r["id"]: r["document"] for r in map(json.loads, fh) if r["metadata"]["kind"] == "diary-entry"}
        for rid, doc in docs.items():
            self.assertEqual(self.records()[rid.split("#")[1]].body, doc)  # byte for byte
        self.assertIn("naïve café", self.records()["status-words-go-stale"].body)
        self.assertEqual(self.records()["queue-is-advice"].meta["date"], "2026-06")
        self.assertEqual(check.run(self.out, write=False).diary.problems, [])

    def test_divergent_session_context_is_carried_whole(self):
        self.run_ok(STORE, export_path=EXPORT)
        self.assertEqual(self.records()["state"].body, "")
        self.assertEqual(self.records()["state"].meta["date"], DATE)  # no Last updated line: the migration date
        self.assertIn("## Currently Working On", self.records()["session_context"].body)

    def test_a_store_needs_the_export(self):
        with self.assertRaisesRegex(migrate.MigrateError, "memstore export"):
            migrate.run(STORE, self.out, date=DATE, tracking="shared")

    def test_digest_with_no_archived_text(self):
        export = os.path.join(self.tmp, "export.jsonl")
        with open(EXPORT, encoding="utf-8") as fh:
            rows = [l for l in fh if '"id": "diary/lessons_learned#status-words-go-stale"' not in l]
        fmt.write_text(export, "".join(rows))
        result = migrate.run(STORE, self.out, export_path=export, date=DATE, tracking="shared")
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
        result = migrate.run(STORE, self.out, export_path=export, date=DATE, tracking="shared")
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
    def queue(self, root="records"):
        with open(os.path.join(self.out, root, "queue.json"), encoding="utf-8") as fh:
            return json.load(fh)

    def test_labels_become_front_matter_with_applied_rows(self):
        result = self.run_ok(NOSTORE)
        recs = self.records()
        self.assertEqual(recs["old-install-script-lesson"].meta["retired"],
                         {"date": "2026-11", "reason": "the install scripts were removed"})
        self.assertNotIn("retired", recs["committer-style-heading"].meta)  # not 2.0's label grammar: in force
        self.assertNotIn("supersedes", recs["committer-style-heading"].meta)
        rows = self.queue()
        self.assertEqual([(r["id"], r["subject"], r["by"], r["outcome"], r["state"], r["found_by"]) for r in rows], [
            ("q-0001", "retries-are-fixed-interval", "retries-use-backoff", "superseded", "applied", "migration"),
            ("q-0002", "old-install-script-lesson", None, "retired", "applied", "migration")])
        self.assertEqual(rows[0]["source"], {"file": "memtoad/tests/fixtures/nostore/diary/architectural_decisions.md",
                                             "line": 27})
        self.assertEqual(rows[0]["evidence"], "retries-are-fixed-interval (June 2026; superseded by retries-use-backoff)")
        self.assertEqual(set(rows[0]["hashes"]), {"retries-are-fixed-interval", "retries-use-backoff"})
        self.assertEqual(rows[0]["opened_at"], subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True,
                                                              text=True, cwd=FIXTURES).stdout.strip() or None)
        self.assertEqual(len(result.labels), 2)
        self.assertEqual(check.run(self.out, write=False).diary.problems, [])

    def test_sept_and_short_months(self):
        diary = self.copy(NOSTORE)
        self.edit(os.path.join(diary, "lessons_learned.md"), "retired Nov 2026:", "retired Sept 2026:")
        self.run_ok(diary)
        self.assertEqual(self.records()["old-install-script-lesson"].meta["retired"]["date"], "2026-09")
        self.assertIsNone(self.queue()[0]["opened_at"])  # outside git: no HEAD

    def test_malformed_label_stops(self):
        diary = self.copy(NOSTORE)
        self.edit(os.path.join(diary, "architectural_decisions.md"), "superseded by retries-use-backoff",
                  "superseded by Retries_Use_Backoff")
        result = migrate.run(diary, self.out, date=DATE, tracking="shared")
        self.assertTrue(any("looks labelled but does not match" in e for e in result.errors), result.errors)
        self.assertFalse(result.written)

    def test_missing_successor_stops(self):
        diary = self.copy(NOSTORE)
        self.edit(os.path.join(diary, "architectural_decisions.md"), "superseded by retries-use-backoff",
                  "superseded by no-such-entry")
        result = migrate.run(diary, self.out, date=DATE, tracking="shared")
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


class Seeds(MigrateCase):
    def seed_file(self, diary_rel, line_text, line_no, path_text=None, **fields):
        seed = {"file": diary_rel, "line": line_no, "line_hash": fmt.text_hash(path_text or line_text),
                "found_by": "compaction", "subject": "retries-are-fixed-interval", "by": "cache-is-per-endpoint"}
        seed.update(fields)
        path = os.path.join(self.tmp, "seeds.json")
        fmt.write_text(path, fmt.dumps([seed]) + "\n")
        return path

    def line_of(self, path, text):
        with open(path, encoding="utf-8") as fh:
            return fh.read().split("\n").index(text) + 1

    def test_a_flag_becomes_an_open_row_not_carried_text(self):
        diary = self.copy(NOSTORE)
        n = self.line_of(os.path.join(diary, "session_context.md"), FLAG)
        result = self.run_ok(diary, seeds_path=self.seed_file("diary/session_context.md", FLAG, n))
        with open(os.path.join(self.out, "records", "queue.json"), encoding="utf-8") as fh:
            rows = json.load(fh)
        row = rows[-1]
        self.assertEqual((row["state"], row["found_by"], row["evidence"], row["source"], row["hashes"]),
                         ("open", "compaction", FLAG, {"file": "diary/session_context.md", "line": n}, {}))
        self.assertNotIn("Possible supersession", self.records()["session_context"].body)  # (b), not carried
        source = next(s for s in result.sources if s.stem == "session_context")
        self.assertEqual((source.claims[n - 1].category, source.claims[n - 1].target), ("b", row["id"]))
        self.assertEqual(check.run(self.out, write=False).diary.problems, [])

    def test_a_seed_on_an_entry_line_keeps_the_line_verbatim(self):
        diary = self.copy(NOSTORE)
        text = "An odd trailing line that belongs to the entry."
        n = self.line_of(os.path.join(diary, "architectural_decisions.md"), text)
        self.run_ok(diary, seeds_path=self.seed_file("diary/architectural_decisions.md", text, n,
                                                     found_by="migration"))
        self.assertIn(text, self.records()["cache-is-per-endpoint"].body)

    def test_verify_checks_rows_both_ways(self):
        diary = self.copy(NOSTORE)
        text = "An odd trailing line that belongs to the entry."  # an (a) line: no line claim points at its row
        n = self.line_of(os.path.join(diary, "architectural_decisions.md"), text)
        result = self.run_ok(diary, seeds_path=self.seed_file("diary/architectural_decisions.md", text, n,
                                                              found_by="migration"))
        queue = os.path.join(self.out, "records", "queue.json")
        with open(queue, encoding="utf-8") as fh:
            rows = json.load(fh)
        for tamper, message in (
                (lambda r: r[-1].update(evidence="An odd line, reworded."), "doesn't match its seed"),
                (lambda r: r[0].update(evidence="not in the heading"), "doesn't match its label"),
                (lambda r: r.append(dict(r[-1], id="q-0099")), "no label or seed of this migration"),
                (lambda r: r.pop(), "meant to be written but isn't")):
            with self.subTest(message):
                changed = json.loads(json.dumps(rows))
                tamper(changed)
                fmt.write_text(queue, fmt.dumps(changed) + "\n")
                result.errors = []
                migrate.verify(result, self.out, None)
                self.assertTrue(any(message in e for e in result.errors), result.errors)

    def test_seeding_an_out_of_force_subject_warns(self):
        diary = self.copy(NOSTORE)
        n = self.line_of(os.path.join(diary, "session_context.md"), FLAG)
        result = self.run_ok(diary, seeds_path=self.seed_file("diary/session_context.md", FLAG, n))
        self.assertTrue(any("already out of force by a 2.0 label" in w for w in result.warnings), result.warnings)

    def test_a_stale_seed_is_refused(self):
        diary = self.copy(NOSTORE)
        n = self.line_of(os.path.join(diary, "session_context.md"), FLAG)
        result = migrate.run(diary, self.out, date=DATE, tracking="shared",
                             seeds_path=self.seed_file("diary/session_context.md", FLAG, n, path_text="old text"))
        self.assertTrue(any("hash doesn't match" in e for e in result.errors), result.errors)

    def test_a_seed_must_name_rules(self):
        diary = self.copy(NOSTORE)
        n = self.line_of(os.path.join(diary, "session_context.md"), FLAG)
        for fields, message in (({"subject": "state"}, "must name decisions or lessons"),
                                ({"subject": None}, "must name decisions or lessons"),
                                ({"by": "retries-are-fixed-interval"}, "same record"),
                                ({"found_by": "owner"}, "found_by must be")):
            with self.subTest(fields):
                out = os.path.join(self.tmp, "o-" + str(abs(hash(str(fields)))))
                result = migrate.run(diary, out, date=DATE, tracking="shared",
                                     seeds_path=self.seed_file("diary/session_context.md", FLAG, n, **fields))
                self.assertTrue(any(message in e for e in result.errors), result.errors)

    def test_a_seed_that_repeats_a_label_is_covered(self):
        diary = self.copy(NOSTORE)
        text = "Retries waited a fixed two seconds."
        n = self.line_of(os.path.join(diary, "architectural_decisions.md"), text)
        result = self.run_ok(diary, seeds_path=self.seed_file("diary/architectural_decisions.md", text, n,
                                                              found_by="migration", by="retries-use-backoff"))
        self.assertEqual(result.seeds, [("diary/architectural_decisions.md", n, "q-0001", "covered")])
        self.assertEqual(len(result.rows), 2)  # no second row for the same override


class Refusals(MigrateCase):
    def test_empty_slug(self):
        diary = self.copy(NOSTORE)
        self.edit(os.path.join(diary, "lessons_learned.md"), "## check-before-the-call (November 19, 2026)",
                  "## !!! (November 19, 2026)")
        result = migrate.run(diary, self.out, date=DATE, tracking="shared")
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
        result = migrate.run(diary, self.out, date=DATE, tracking="shared")
        self.assertTrue(any("'retries-use-backoff' would be used twice" in e for e in result.errors), result.errors)

    def test_bad_arguments(self):
        with self.assertRaisesRegex(migrate.MigrateError, "--date"):
            migrate.run(NOSTORE, self.out, date="2026-11", tracking="shared")
        os.makedirs(self.out)
        fmt.write_text(os.path.join(self.out, "x"), "")
        with self.assertRaisesRegex(migrate.MigrateError, "empty directory"):
            migrate.run(NOSTORE, self.out, date=DATE, tracking="shared")
        diary = self.copy(NOSTORE)
        with self.assertRaisesRegex(migrate.MigrateError, "inside it"):
            migrate.run(diary, os.path.join(diary, "out"), date=DATE, tracking="shared")
        os.makedirs(os.path.join(diary, "records"))
        with self.assertRaisesRegex(migrate.MigrateError, "migrated already"):
            migrate.run(diary, os.path.join(self.tmp, "o2"), date=DATE, tracking="shared")

    @unittest.skipUnless(HAVE_GIT, "git is not installed")
    def test_outside_git_needs_tracking(self):
        with self.assertRaisesRegex(migrate.MigrateError, "--tracking"):
            migrate.run(self.copy(NOSTORE), self.out, date=DATE)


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
    line_of = Seeds.line_of

    def repo(self, gitignore):
        top = os.path.join(self.tmp, "repo")
        os.makedirs(top)
        subprocess.run(["git", "init", "-q", top], check=True)
        shutil.copytree(NOSTORE, os.path.join(top, "diary"))
        if gitignore:
            fmt.write_text(os.path.join(top, ".gitignore"), gitignore)
        return os.path.join(top, "diary")

    def test_shared(self):
        result = self.run_ok(self.repo(""), tracking=None)
        self.assertEqual(result.mode, "shared")
        self.assertFalse(os.path.exists(os.path.join(self.out, "local")))

    def test_hybrid(self):
        result = self.run_ok(self.repo("# Memtoad [mode: hybrid]\ndiary/session_context.md\n"), tracking=None)
        self.assertEqual(result.mode, "hybrid")
        recs = self.records()
        self.assertEqual(recs["state"].root.scope, "local")
        self.assertEqual(recs["session_context"].root.scope, "local")
        self.assertEqual(recs["architectural_decisions"].root.scope, "tracked")
        self.assertEqual(recs["retries-use-backoff"].root.scope, "tracked")
        self.assertEqual(layout.load(self.out).mode, "hybrid")

    def test_private(self):
        result = self.run_ok(self.repo("diary/\nCLAUDE.md\n"), tracking=None)
        self.assertEqual(result.mode, "private")
        self.assertFalse(os.path.exists(os.path.join(self.out, "records")))
        self.assertEqual({r.root.scope for r in self.records().values()}, {"local"})

    def test_tracking_flag_can_not_override_git(self):
        diary = self.repo("diary/session_context.md\n")
        with self.assertRaisesRegex(migrate.MigrateError, "disagrees with git, which says hybrid"):
            migrate.run(diary, self.out, date=DATE, tracking="shared")
        self.assertFalse(os.path.exists(self.out))
        self.run_ok(diary, tracking="hybrid")  # agreeing is fine

    def test_source_paths_do_not_depend_on_the_flag(self):
        diary = self.repo("")
        self.run_ok(diary, tracking=None)
        first = self.records()["session_context"].meta["source"]
        shutil.rmtree(self.out)
        self.run_ok(diary, tracking="shared")
        self.assertEqual(self.records()["session_context"].meta["source"], first)
        self.assertEqual(first, "diary/session_context.md")

    def test_hybrid_flag_collision_keeps_one_tracked_row(self):
        diary = self.repo("diary/session_context.md\n")
        prose = "An odd trailing line that belongs to the entry."
        flag_line = self.line_of(os.path.join(diary, "session_context.md"), FLAG)
        prose_line = self.line_of(os.path.join(diary, "architectural_decisions.md"), prose)
        seeds = [  # the local flag listed first: tracked files are still processed first
            {"file": "diary/session_context.md", "line": flag_line, "line_hash": fmt.text_hash(FLAG),
             "found_by": "compaction", "subject": "retries-are-fixed-interval", "by": "cache-is-per-endpoint"},
            {"file": "diary/architectural_decisions.md", "line": prose_line, "line_hash": fmt.text_hash(prose),
             "found_by": "migration", "subject": "retries-are-fixed-interval", "by": "cache-is-per-endpoint"}]
        path = os.path.join(self.tmp, "seeds.json")
        fmt.write_text(path, fmt.dumps(seeds) + "\n")
        result = self.run_ok(diary, tracking=None, seeds_path=path)
        self.assertFalse(os.path.exists(os.path.join(self.out, "local", "queue.json")))  # no local row at all
        with open(os.path.join(self.out, "records", "queue.json"), encoding="utf-8") as fh:
            tracked = json.load(fh)
        open_rows = [r for r in tracked if r["state"] == "open"]
        self.assertEqual(len(open_rows), 1)
        self.assertEqual(open_rows[0]["evidence"], prose)  # tracked evidence only
        self.assertIn(("diary/session_context.md", flag_line, open_rows[0]["id"], "covered"), result.seeds)
        self.assertNotIn("Possible supersession", self.records()["session_context"].body)  # mapped, not copied

    def test_hybrid_flag_goes_to_the_local_queue(self):
        diary = self.repo("diary/session_context.md\n")
        n = self.line_of(os.path.join(diary, "session_context.md"), FLAG)
        path = os.path.join(self.tmp, "seeds.json")
        fmt.write_text(path, fmt.dumps([{"file": "diary/session_context.md", "line": n,
                                         "line_hash": fmt.text_hash(FLAG), "found_by": "compaction",
                                         "subject": "retries-are-fixed-interval",
                                         "by": "cache-is-per-endpoint"}]) + "\n")
        self.run_ok(diary, tracking=None, seeds_path=path)
        with open(os.path.join(self.out, "local", "queue.json"), encoding="utf-8") as fh:
            local = json.load(fh)
        self.assertEqual([r["evidence"] for r in local], [FLAG])
        self.assertEqual(check.run(self.out, write=False).diary.problems, [])

    def test_unsupported_combination(self):
        with self.assertRaisesRegex(migrate.MigrateError, "unsupported tracking"):
            migrate.run(self.repo("diary/lessons_learned.md\n"), self.out, date=DATE)


if __name__ == "__main__":
    unittest.main()
