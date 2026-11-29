import contextlib
import io
import json
import os
import unittest

import memtoad_testkit as kit
from memtoad import check, cli, fmt


def messages(report, level=None):
    return [p.message for p in report.diary.problems if level is None or p.level == level]


class Layout(kit.DiaryCase):
    def test_mode_is_derived_from_the_roots(self):
        self.add(kit.decision("d"))
        self.assertEqual(check.run(self.diary).diary.mode, "shared")
        self.add(({"id": "state", "kind": "state", "date": "2026-11-28"}, "Current state.\n"), root="local")
        self.assertEqual(check.run(self.diary).diary.mode, "hybrid")

    def test_private_mode(self):
        self.add(kit.decision("d"), root="local")
        report = check.run(self.diary)
        self.assertEqual(report.diary.mode, "private")
        self.assertEqual(report.errors, [])

    def test_no_roots_is_an_error(self):
        self.assertIn("no records", messages(check.run(self.diary))[0])

    def test_clean_diary(self):
        self.add(kit.decision("old"))
        self.add(kit.decision("new", supersedes=["old"]))
        self.add(kit.lesson("l"))
        self.add(({"id": "state", "kind": "state", "date": "2026-11-28"}, "Current state.\n"))
        report = check.run(self.diary)
        self.assertEqual(report.diary.problems, [])
        self.assertEqual(len(report.diary.records), 4)

    def test_file_placement(self):
        self.write_record(*kit.decision("d"), filename="other.md")
        self.write_record(*kit.lesson("l"), subdir="decisions")
        fmt.write_text(os.path.join(self.root(), "state.md"),
                       fmt.emit_record({"id": "x", "kind": "purpose", "date": "2026-11"}, ""))
        found = messages(check.run(self.diary))
        self.assertTrue(any("file name must be 'd.md'" in m for m in found), found)
        self.assertTrue(any("kind 'lesson' doesn't belong in decisions/" in m for m in found), found)
        self.assertTrue(any("must hold the state record" in m for m in found), found)

    def test_unparseable_record_is_reported_not_raised(self):
        path = os.path.join(self.root(), "decisions")
        os.makedirs(path)
        with open(os.path.join(path, "bad.md"), "w") as fh:
            fh.write("---\nid: bad\n---\n")
        self.assertIn("invalid JSON", messages(check.run(self.diary))[0])

    def test_ids_are_one_namespace_across_kinds_and_roots(self):
        self.add(kit.decision("same"))
        self.add(kit.lesson("same"))
        self.add(kit.decision("other"), root="local")
        self.add(kit.lesson("other"), root="local")
        found = messages(check.run(self.diary), "error")
        self.assertEqual(sum("is also used by" in m for m in found), 2, found)


class Supersedes(kit.DiaryCase):
    def test_targets(self):
        self.add(kit.decision("a", supersedes=["missing", "a", "state"]))
        self.add(({"id": "state", "kind": "state", "date": "2026-11-28"}, ""))
        found = messages(check.run(self.diary), "error")
        self.assertTrue(any("'missing', which doesn't exist" in m for m in found), found)
        self.assertTrue(any("can't supersede itself" in m for m in found), found)
        self.assertTrue(any("a state record, which can't be a target" in m for m in found), found)

    def test_a_lesson_can_be_superseded_by_a_decision(self):
        self.add(kit.lesson("old-lesson"))
        self.add(kit.decision("new", supersedes=["old-lesson"]))
        self.assertEqual(check.run(self.diary).errors, [])

    def test_cycles(self):
        self.add(kit.decision("a", supersedes=["c"]))
        self.add(kit.decision("b", supersedes=["a"]))
        self.add(kit.decision("c", supersedes=["b"]))
        found = messages(check.run(self.diary), "error")
        self.assertTrue(any("supersedes cycle" in m for m in found), found)

    def test_two_successors_is_a_warning(self):
        self.add(kit.decision("old"))
        self.add(kit.decision("x", supersedes=["old"]))
        self.add(kit.decision("y", supersedes=["old"]))
        report = check.run(self.diary)
        self.assertEqual(report.errors, [])
        self.assertIn("superseded by more than one record: x, y", messages(report, "warning")[0])


class Queues(kit.DiaryCase):
    def setUp(self):
        super().setUp()
        self.add(kit.decision("ttl-five-minutes", "Cache TTL is five minutes everywhere.\n"))
        self.add(kit.decision("ttl-per-endpoint", "Cache TTL is set per endpoint.\n"))

    def test_valid_queue(self):
        self.write_queue([kit.row("q-0001", "ttl-five-minutes", "ttl-per-endpoint", "set per endpoint")])
        report = check.run(self.diary)
        self.assertEqual(report.errors, [])

    def test_rows_must_name_real_rule_records(self):
        self.add(({"id": "state", "kind": "state", "date": "2026-11-28"}, "state text\n"))
        self.write_queue([kit.row("q-0001", "gone", "ttl-per-endpoint", "set per endpoint"),
                          kit.row("q-0002", "state", "ttl-per-endpoint", "set per endpoint")])
        found = messages(check.run(self.diary), "error")
        self.assertTrue(any("names 'gone', which doesn't exist" in m for m in found), found)
        self.assertTrue(any("a state record, which can't be a target" in m for m in found), found)

    def test_one_open_row_per_override_across_queues(self):
        self.add(({"id": "state", "kind": "state", "date": "2026-11-28"}, "per endpoint, said the flag\n"),
                 root="local")
        self.write_queue([kit.row("q-0001", "ttl-five-minutes", "ttl-per-endpoint", "set per endpoint")])
        self.write_queue([kit.row("q-0002", "ttl-five-minutes", "ttl-per-endpoint", "per endpoint, said the flag")],
                         root="local")
        found = messages(check.run(self.diary), "error")
        self.assertTrue(any("another open row covers the same override" in m for m in found), found)

    def test_row_ids_are_unique_across_queues(self):
        self.add(({"id": "state", "kind": "state", "date": "2026-11-28"}, "x\n"), root="local")
        self.write_queue([kit.row("q-0001", "ttl-five-minutes", None, "five minutes", found_by="owner")])
        self.write_queue([kit.row("q-0001", "ttl-per-endpoint", None, "x", found_by="owner")], root="local")
        found = messages(check.run(self.diary), "error")
        self.assertTrue(any("row id q-0001 is also used in" in m for m in found), found)

    def test_evidence_rule(self):
        self.write_queue([
            kit.row("q-0001", "ttl-five-minutes", "ttl-per-endpoint", "invented text"),
            kit.row("q-0002", "ttl-per-endpoint", None, "invented text", found_by="owner", state="applied",
                    outcome="retired"),
            kit.row("q-0003", "ttl-five-minutes", None, "from the 2.0 file", found_by="compaction",
                    source={"file": "diary/session_context.md", "line": 3}),
        ])
        report = check.run(self.diary)
        errors, warnings = messages(report, "error"), messages(report, "warning")
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("q-0001", report.errors[0].path)
        self.assertTrue(any("settled row" in m for m in warnings), warnings)

    def test_tracked_row_can_not_quote_local_text(self):
        self.add(({"id": "state", "kind": "state", "date": "2026-11-28"}, "private work state\n"), root="local")
        self.write_queue([kit.row("q-0001", "ttl-five-minutes", None, "private work state", found_by="owner")])
        found = messages(check.run(self.diary), "error")
        self.assertTrue(any("isn't found verbatim in any tracked record" in m for m in found), found)

    def test_evidence_may_quote_index_or_digest(self):
        self.add(kit.decision("d", "body\n", index="The Index line", digest="The digest text."))
        self.write_queue([kit.row("q-0001", "d", None, "digest text", found_by="owner")])
        self.assertEqual(check.run(self.diary).errors, [])

    def test_non_canonical_queue_is_a_warning(self):
        rows = [kit.row("q-0002", "ttl-five-minutes", None, "five minutes", found_by="owner"),
                kit.row("q-0001", "ttl-per-endpoint", None, "per endpoint", found_by="owner")]
        self.write_queue(rows, raw=json.dumps(rows))
        report = check.run(self.diary)
        self.assertEqual(report.errors, [])
        self.assertIn("not in canonical form", messages(report, "warning")[0])

    def test_unparseable_queue(self):
        self.write_queue(None, raw='[{"id": "q-0001", "id": "q-0002"}]')
        self.assertIn("duplicate key", messages(check.run(self.diary))[0])


class Reopen(kit.DiaryCase):
    def setUp(self):
        super().setUp()
        self.old = kit.decision("ttl-five-minutes", "Cache TTL is five minutes everywhere.\n")
        self.new = kit.decision("ttl-per-endpoint", "Cache TTL is set per endpoint.\n")
        self.old_path = self.add(self.old)
        self.add(self.new)
        self.dismissed = kit.row(
            "q-0007", "ttl-five-minutes", "ttl-per-endpoint", "set per endpoint", state="dismissed",
            reason="different caches", hashes={"ttl-five-minutes": self.body_hash(self.old[1]),
                                               "ttl-per-endpoint": self.body_hash(self.new[1])})
        self.other = kit.row("q-0003", "ttl-per-endpoint", None, "per endpoint", found_by="owner",
                             state="applied", outcome="retired")
        self.queue = self.write_queue([self.dismissed, self.other])

    def test_unchanged_texts_stay_dismissed(self):
        report = check.run(self.diary)
        self.assertEqual(report.reopened, [])
        self.assertEqual(report.errors, [])

    def test_front_matter_change_does_not_reopen(self):
        meta, body = self.old
        self.write_record(dict(meta, level="detail", retired={"date": "2026-11", "reason": "replaced"}), body)
        self.assertEqual(check.run(self.diary).reopened, [])

    def test_changed_text_reopens_and_rewrites_canonically(self):
        meta, _ = self.old
        self.write_record(meta, "Cache TTL is five minutes, except for search.\n")
        report = check.run(self.diary)
        self.assertEqual([(r[1], r[2]) for r in report.reopened],
                         [("q-0007", "the text of ttl-five-minutes changed")])
        rows = json.loads(self.read(self.queue))
        self.assertEqual([r["id"] for r in rows], ["q-0003", "q-0007"])  # sorted by number
        reopened = rows[1]
        self.assertEqual(reopened["state"], "open")
        self.assertEqual(reopened["reason"], "different caches")  # kept as history
        self.assertEqual(set(reopened["hashes"]), {"ttl-five-minutes", "ttl-per-endpoint"})
        self.assertEqual(self.read(self.queue), fmt.dumps(rows) + "\n")
        self.assertEqual(check.run(self.diary).reopened, [])  # idempotent: the row is open now

    def test_dry_run_writes_nothing(self):
        meta, _ = self.old
        self.write_record(meta, "Changed.\n")
        before = self.read(self.queue)
        report = check.run(self.diary, write=False)
        self.assertEqual(len(report.reopened), 1)
        self.assertEqual(self.read(self.queue), before)

    def test_deleted_record_is_an_error_not_a_reopen(self):
        os.remove(self.old_path)
        report = check.run(self.diary)
        self.assertTrue(any("doesn't exist" in m for m in messages(report, "error")))
        self.assertEqual(report.reopened, [])

    def test_no_reopen_onto_an_open_duplicate(self):
        meta, _ = self.old
        self.write_record(meta, "Changed, and the text says set per endpoint.\n")
        dup = kit.row("q-0009", "ttl-five-minutes", "ttl-per-endpoint", "set per endpoint")
        self.write_queue([self.dismissed, self.other, dup])
        before = self.read(self.queue)
        report = check.run(self.diary)
        self.assertEqual(report.reopened, [])
        self.assertTrue(any("but another open row covers the same override" in m
                            for m in messages(report, "error")))
        self.assertEqual(self.read(self.queue), before)


class NothingDropsSilently(kit.DiaryCase):
    def test_unexpected_files_and_directories_are_reported(self):
        self.add(kit.decision("d"))
        root = self.root()
        os.makedirs(os.path.join(root, "decision"))  # singular: a misspelled directory
        fmt.write_text(os.path.join(root, "decision", "x.md"), fmt.emit_record(*kit.decision("x")))
        os.makedirs(os.path.join(root, "goals", "sub"))
        fmt.write_text(os.path.join(root, "note.md"), "loose text\n")
        fmt.write_text(os.path.join(root, "decisions", "y.MD"), "upper-case extension\n")
        warnings = [(os.path.relpath(p.path, root), p.message) for p in check.run(self.diary).diary.problems
                    if p.level == "warning"]
        paths = sorted(w[0] for w in warnings)
        self.assertEqual(paths, sorted(["decision", os.path.join("decisions", "y.MD"),
                                        os.path.join("goals", "sub"), "note.md"]), warnings)

    def test_known_files_are_not_reported(self):
        self.add(kit.decision("d"))
        root = self.root()
        for name in ("misses.md", "reviews.json", ".render-manifest.json", "session_context.md"):
            fmt.write_text(os.path.join(root, name), "[]\n")
        self.write_queue([])
        self.assertEqual(check.run(self.diary).diary.problems, [])

    def test_a_valid_diary_has_no_warnings(self):
        self.add(kit.decision("a", "text a\n"))
        self.add(kit.decision("b", "text b\n"))
        self.write_queue([kit.row("q-0001", "a", "b", "text b"),
                          kit.row("q-0002", "b", None, "text b", found_by="owner", state="applied",
                                  outcome="retired")])
        self.assertEqual(check.run(self.diary).diary.problems, [])

    def test_non_canonical_front_matter_is_a_warning(self):
        path = os.path.join(self.root(), "decisions")
        os.makedirs(path)
        fmt.write_text(os.path.join(path, "d.md"),
                       '---\n{"kind": "decision", "id": "d", "date": "2026-11", "level": "detail"}\n---\nx\n')
        report = check.run(self.diary)
        self.assertEqual(report.errors, [])
        self.assertIn("front matter not in canonical form", messages(report, "warning")[0])


class ReopenHeldBack(kit.DiaryCase):
    def test_errors_hold_back_the_write_but_not_the_report(self):
        self.add(kit.decision("a", "text a\n"))
        self.add(kit.decision("b", "text b\n"))
        self.add(kit.decision("broken", supersedes=["missing"]))
        queue = self.write_queue([kit.row("q-0001", "a", "b", "text b", state="dismissed", reason="no",
                                          hashes={"a": self.body_hash("text a\n"),
                                                  "b": self.body_hash("text b\n")})])
        self.write_record(kit.decision("a")[0], "text a, edited\n")
        before = self.read(queue)
        report = check.run(self.diary)
        self.assertTrue(report.held_back)
        self.assertEqual([r[1] for r in report.reopened], ["q-0001"])
        self.assertEqual(self.read(queue), before)


class AtomicWrite(kit.DiaryCase):
    def test_rewrite_keeps_the_file_mode_and_leaves_no_temp_files(self):
        path = os.path.join(self.root(), "queue.json")
        fmt.write_text(path, "[]\n")
        os.chmod(path, 0o644)
        fmt.write_text(path, "[1]\n")
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o644)
        self.assertEqual(self.read(path), "[1]\n")
        self.assertEqual(os.listdir(self.root()), ["queue.json"])


class Cli(kit.DiaryCase):
    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_check_exit_codes(self):
        self.add(kit.decision("d"))
        code, out, _ = self.run_cli("check", "--diary", self.diary)
        self.assertEqual(code, 0, out)
        self.assertIn("mode: shared, 1 records, 0 queue rows", out)
        self.add(kit.decision("e", supersedes=["missing"]))
        code, out, _ = self.run_cli("check", "--diary", self.diary)
        self.assertEqual(code, 1)
        self.assertIn("1 error, 0 warnings", out)

    def test_dry_run_label(self):
        old = self.add(kit.decision("a", "text a\n"))
        self.add(kit.decision("b", "text b\n"))
        self.write_queue([kit.row("q-0001", "a", "b", "text b", state="dismissed", reason="no",
                                  hashes={"a": self.body_hash("text a\n"), "b": self.body_hash("text b\n")})])
        self.write_record(kit.decision("a")[0], "text a, edited\n")
        code, out, _ = self.run_cli("check", "--diary", self.diary, "--dry-run")
        self.assertEqual(code, 0, out)
        self.assertIn("would reopen: q-0001", out)
        self.assertTrue(os.path.exists(old))

    def test_unbuilt_commands(self):
        for name in ("render", "pack", "migrate"):
            code, _, err = self.run_cli(name)
            self.assertEqual(code, 2)
            self.assertIn("not built yet", err)


if __name__ == "__main__":
    unittest.main()
