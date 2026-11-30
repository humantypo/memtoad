"""`memtoad queue` and `memtoad objective` (design §4.2, §4.5, §4.12). Written before the code.

The tool carries out a decision the owner has made. It computes hashes, keeps the keys unique and writes front matter;
it never writes a rule's text.
"""

import contextlib
import io
import json
import os
import subprocess
import sys
import unittest
from unittest import mock

import memtoad_testkit as kit
from memtoad import check, cli, fmt, queue
from test_scope import HYBRID, RepoCase, messages, state

RUN_PY = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "run.py")


class QueueCase(RepoCase):
    def setUp(self):
        super().setUp()
        self.old = self.add(kit.decision("ttl-old", "## ttl-old (June 2026)\n\nTTL is five minutes.\r\nKept bytes  "))
        self.new = self.add(kit.decision("ttl-new", "## ttl-new (November 2026)\n\nTTL is per endpoint.\n"))
        self.other = self.add(kit.lesson("other", "Another rule.\n"))

    def rows(self, root="records"):
        with open(os.path.join(self.root(root), "queue.json"), encoding="utf-8") as fh:
            return {r["id"]: r for r in json.load(fh)}

    def record(self, path):
        with open(path, "rb") as fh:
            return fmt.parse_record(fh.read())

    def snapshot(self):
        found = {}
        for dirpath, dirs, names in os.walk(self.top):
            dirs[:] = [d for d in dirs if d != ".git"]
            for name in names:
                with open(os.path.join(dirpath, name), "rb") as fh:
                    found[os.path.join(dirpath, name)] = fh.read()
        return found

    def one(self, subject="ttl-old", by="ttl-new", evidence="TTL is per endpoint.", **kw):
        return self.write_queue([kit.row("q-0001", subject, by, evidence, **kw)])

    def refused(self, fragment, action, *args, **kw):
        before = self.snapshot()
        with self.assertRaisesRegex(queue.QueueError, fragment):
            action(self.diary, *args, **kw)
        self.assertEqual(self.snapshot(), before)

    def clean(self):
        self.assertEqual(check.run(self.diary, write=False).diary.problems, [])


class Applying(QueueCase):
    def test_supersede(self):
        self.one()
        body = self.record(self.old)[1]
        queue.supersede(self.diary, "q-0001")
        row = self.rows()["q-0001"]
        self.assertEqual((row["state"], row["outcome"], row["by"]), ("applied", "superseded", "ttl-new"))
        self.assertEqual(row["hashes"], {"ttl-old": fmt.text_hash(body),
                                         "ttl-new": fmt.text_hash(self.record(self.new)[1])})
        self.assertEqual(self.record(self.new)[0]["supersedes"], ["ttl-old"])
        self.assertEqual(self.record(self.old)[1], body)  # bodies never change, byte for byte
        self.clean()

    def test_supersede_names_the_successor_when_the_row_has_none(self):
        self.one(by=None, evidence="TTL is five minutes.", found_by="owner")
        self.refused("--by", queue.supersede, "q-0001")
        queue.supersede(self.diary, "q-0001", by="ttl-new")
        self.assertEqual(self.rows()["q-0001"]["by"], "ttl-new")

    def test_retire(self):
        self.one(by=None, evidence="TTL is five minutes.", found_by="owner")
        queue.retire(self.diary, "q-0001", date="2026-11-30", reason="the cache is gone")
        self.assertEqual(self.record(self.old)[0]["retired"], {"date": "2026-11-30", "reason": "the cache is gone"})
        row = self.rows()["q-0001"]
        self.assertEqual((row["state"], row["outcome"], set(row["hashes"])), ("applied", "retired", {"ttl-old"}))
        self.clean()

    def test_retire_needs_a_date_and_a_reason(self):
        self.one(by=None, evidence="TTL is five minutes.", found_by="owner")
        self.refused("^a reason is required", queue.retire, "q-0001", date="2026-11-30", reason="  ")
        self.refused("^the date must be", queue.retire, "q-0001", date="today", reason="x")

    def test_restate(self):
        self.one(evidence="TTL is per endpoint.")
        self.refused("doesn't exist", queue.restate, "q-0001", by="ttl-full")
        self.refused("is the record that overrides it already", queue.restate, "q-0001", by="ttl-new")
        path = self.add(kit.decision("ttl-full", "The complete current rule.\n"))
        queue.restate(self.diary, "q-0001", by="ttl-full")
        row = self.rows()["q-0001"]
        self.assertEqual((row["outcome"], row["by"]), ("restated", "ttl-full"))
        self.assertIn("ttl-new", row["reason"])  # what it was found by isn't lost
        self.assertEqual(self.record(path)[0]["supersedes"], ["ttl-old"])
        self.assertEqual(self.record(path)[1], "The complete current rule.\n")
        self.clean()

    def test_the_successor_must_be_in_force(self):
        self.add(kit.decision("dead", "x\n", retired={"date": "2026-11", "reason": "gone"}))
        self.one(by=None, evidence="TTL is five minutes.", found_by="owner")
        for by, message in (("dead", "isn't in force"), ("ttl-old", "^a record can't supersede itself"), ("nope", "doesn't exist")):
            self.refused(message, queue.supersede, "q-0001", by=by)

    def test_a_cycle_is_rolled_back(self):
        self.add(kit.decision("ttl-mid", "x\n", supersedes=["other"]))
        self.write_queue([kit.row("q-0001", "ttl-mid", "ttl-new", "TTL is per endpoint."),
                          kit.row("q-0002", "ttl-new", "ttl-mid", "TTL is per endpoint.")])
        queue.supersede(self.diary, "q-0001")
        self.refused("isn't in force", queue.supersede, "q-0002")

    def test_a_write_that_check_rejects_is_rolled_back(self):
        self.one()
        real = check.run
        calls = []

        def second_fails(*a, **kw):
            report = real(*a, **kw)
            calls.append(1)
            if len(calls) > 1:
                report.diary.error("x", "a new problem")
            return report
        with mock.patch.object(check, "run", second_fails):
            self.refused("a new problem", queue.supersede, "q-0001")

    def test_a_crash_between_the_two_writes_is_finished_by_rerunning(self):
        self.one()
        real, calls = fmt.write_text, []

        def crash(path, text):
            calls.append(path)
            if len(calls) == 2:  # whichever file comes second
                raise KeyboardInterrupt
            real(path, text)
        with mock.patch.object(fmt, "write_text", crash), mock.patch.object(queue, "_restore", lambda saved: None):
            with self.assertRaises(KeyboardInterrupt):
                queue.supersede(self.diary, "q-0001")
        self.assertEqual(self.rows()["q-0001"]["state"], "open")  # still shown: nothing is lost
        queue.supersede(self.diary, "q-0001")
        self.assertEqual(self.record(self.new)[0]["supersedes"], ["ttl-old"])
        self.assertEqual(self.rows()["q-0001"]["state"], "applied")

    def test_an_interrupted_write_restores_every_byte(self):
        self.one()
        before = self.snapshot()
        real = fmt.write_text

        def crash(path, text):
            if path.endswith("queue.json"):
                raise OSError("disk full")
            real(path, text)
        with mock.patch.object(fmt, "write_text", crash):
            with self.assertRaises(OSError):
                queue.supersede(self.diary, "q-0001")
        self.assertEqual(self.snapshot(), before)

    def test_retiring_a_retired_record_keeps_what_it_says(self):
        self.add(kit.decision("ttl-old", "TTL is five minutes.\n", retired={"date": "2026-10", "reason": "first"}))
        self.one(by=None, evidence="TTL is five minutes.", found_by="owner")
        self.refused("already retired", queue.retire, "q-0001", date="2026-11-30", reason="second")
        queue.retire(self.diary, "q-0001", date="2026-10", reason="first")
        self.assertEqual(self.rows()["q-0001"]["state"], "applied")

    def test_only_open_rows(self):
        self.one(state="applied", outcome="superseded")
        for action, kw in ((queue.supersede, {}), (queue.dismiss, {"reason": "x"}),
                           (queue.retire, {"date": "2026-11", "reason": "x"})):
            self.refused("is applied", action, "q-0001", **kw)
        self.refused("no row", queue.supersede, "q-0099")

    def test_a_diary_with_errors_is_not_touched(self):
        self.one()
        self.add(kit.decision("bad", supersedes=["missing"]))
        self.refused("fix them first", queue.supersede, "q-0001")

    def test_earlier_supersedes_are_kept(self):
        self.add(kit.decision("ttl-new", "TTL is per endpoint.\n", supersedes=["other"]))
        self.one()
        queue.supersede(self.diary, "q-0001")
        self.assertEqual(self.record(self.new)[0]["supersedes"], ["other", "ttl-old"])

    def test_other_rows_are_untouched(self):
        self.write_queue([kit.row("q-0001", "ttl-old", "ttl-new", "TTL is per endpoint."),
                          kit.row("q-0002", "other", None, "Another rule.", found_by="owner")])
        queue.supersede(self.diary, "q-0001")
        self.assertEqual(self.rows()["q-0002"], kit.row("q-0002", "other", None, "Another rule.", found_by="owner"))


class Dismissing(QueueCase):
    def test_dismiss(self):
        self.one()
        self.refused("reason", queue.dismiss, "q-0001", reason=" ")
        queue.dismiss(self.diary, "q-0001", reason="different caches")
        row = self.rows()["q-0001"]
        self.assertEqual((row["state"], row["reason"], set(row["hashes"])),
                         ("dismissed", "different caches", {"ttl-old", "ttl-new"}))
        self.clean()

    def test_dismissed_rows_reopen_and_can_be_dismissed_again(self):
        self.one()
        queue.dismiss(self.diary, "q-0001", reason="first")
        self.add(kit.decision("ttl-old", "TTL changed.\n"))
        listing = queue.listing(self.diary)
        self.assertIn("reopened", listing)
        self.assertIn("first", listing)
        queue.dismiss(self.diary, "q-0001", reason="second")
        row = self.rows()["q-0001"]
        self.assertEqual((row["state"], row["reason"], row["hashes"]["ttl-old"]),
                         ("dismissed", "second", fmt.text_hash("TTL changed.\n")))
        self.clean()

    def test_a_refused_action_does_not_even_reopen_rows(self):
        self.write_queue([
            kit.row("q-0001", "ttl-old", "ttl-new", "TTL is per endpoint.", state="dismissed", reason="r",
                    hashes={"ttl-old": fmt.text_hash("stale"), "ttl-new": fmt.text_hash("stale")}),
            kit.row("q-0002", "other", None, "Another rule.", found_by="owner")])
        self.refused("--by", queue.supersede, "q-0002")
        queue.dismiss(self.diary, "q-0002", reason="still holds")
        self.assertEqual(self.rows()["q-0001"]["state"], "open")  # written along with the action

    def test_dismiss_an_unresolved_capture(self):
        self.write_queue([kit.row("q-0001", None, "ttl-new", "TTL is per endpoint.", suspects=["ttl-old", "other"])])
        queue.dismiss(self.diary, "q-0001", reason="nothing")
        self.assertEqual(set(self.rows()["q-0001"]["hashes"]), {"ttl-new", "ttl-old", "other"})
        self.clean()


class Naming(QueueCase):
    def unresolved(self, *more):
        self.write_queue([kit.row("q-0001", None, "ttl-new", "TTL is per endpoint.", suspects=["ttl-old"]), *more])

    def test_name_then_apply(self):
        self.unresolved()
        for action, kw in ((queue.supersede, {}), (queue.restate, {"by": "other"}),
                           (queue.retire, {"date": "2026-11", "reason": "x"})):
            self.refused("name the subject first", action, "q-0001", **kw)
        queue.name(self.diary, "q-0001", subject="ttl-old")
        row = self.rows()["q-0001"]
        self.assertEqual((row["subject"], row["suspects"], row["state"]), ("ttl-old", [], "open"))
        queue.supersede(self.diary, "q-0001")
        self.clean()

    def test_any_rule_can_be_named(self):
        self.unresolved()
        queue.name(self.diary, "q-0001", subject="other")
        self.assertEqual(self.rows()["q-0001"]["subject"], "other")

    def test_a_key_with_a_row_in_any_state_is_refused(self):
        for settled in ({"state": "open"}, {"state": "applied", "outcome": "superseded"},
                        {"state": "dismissed", "reason": "r", "hashes": {
                            "ttl-old": fmt.text_hash(self.record(self.old)[1]),
                            "ttl-new": fmt.text_hash(self.record(self.new)[1])}}):
            self.unresolved(kit.row("q-0002", "ttl-old", "ttl-new", "TTL is per endpoint.", **settled))
            self.refused("q-0002 already covers", queue.name, "q-0001", subject="ttl-old")

    def test_a_key_is_refused_when_applying_moves_it_too(self):
        self.write_queue([kit.row("q-0001", "ttl-old", None, "TTL is five minutes.", found_by="owner"),
                          kit.row("q-0002", "ttl-old", "ttl-new", "TTL is per endpoint.")])
        self.refused("q-0002 already covers", queue.supersede, "q-0001", by="ttl-new")

    def test_bad_subjects(self):
        self.unresolved()
        self.add(state())
        for subject, message in (("nope", "doesn't exist"), ("ttl-new", "itself"), ("state", "^'state' is a state record")):
            self.refused(message, queue.name, "q-0001", subject=subject)
        self.one()
        self.refused("already has a subject", queue.name, "q-0001", subject="other")


class Scope(QueueCase):
    def setUp(self):
        super().setUp()
        self.ignore(HYBRID)
        self.add(state("## Current State\n\nprivate words, seen in a session\n"), root="local")
        self.write_queue([kit.row("q-0001", "ttl-old", None, "private words", found_by="owner")], root="local")
        self.write_queue([kit.row("q-0002", "other", None, "Another rule.", found_by="owner")])

    def test_local_reason_into_a_tracked_record_is_refused(self):
        self.refused("local text", queue.retire, "q-0001", date="2026-11-30", reason="private words")

    def test_local_text_wrapped_in_other_words_is_refused(self):
        wrapped = "It doesn't apply: the notes say private words,\n  seen in a session, but caches differ."
        self.refused("local text", queue.retire, "q-0001", date="2026-11-30", reason=wrapped)
        self.refused("local text", queue.dismiss, "q-0002", reason=wrapped)

    def test_words_that_tracked_records_hold_too_are_fine(self):
        self.add(kit.decision("shared", "private words, seen in a session\n"))
        queue.dismiss(self.diary, "q-0002", reason="private words, seen in a session")

    def test_local_reason_into_a_tracked_row_is_refused(self):
        self.refused("local text", queue.dismiss, "q-0002", reason="private words")

    def test_a_local_row_may_hold_local_text(self):
        queue.dismiss(self.diary, "q-0001", reason="private words")
        self.assertEqual(self.rows("local")["q-0001"]["state"], "dismissed")

    def test_applying_a_local_row_changes_only_front_matter_in_tracked_files(self):
        before = self.record(self.old)
        queue.retire(self.diary, "q-0001", date="2026-11-30", reason="the cache is gone")
        meta, body = self.record(self.old)
        self.assertEqual(body, before[1])
        self.assertEqual(meta, dict(before[0], retired={"date": "2026-11-30", "reason": "the cache is gone"}))
        self.assertEqual(set(self.rows()), {"q-0002"})  # the row stays where it was first written

    def test_a_tracked_row_can_not_be_pointed_at_a_local_record(self):
        self.write_queue([kit.row("q-0002", None, "other", "Another rule.", suspects=[])])
        self.refused("can't be", queue.name, "q-0002", subject="state")


class Listing(QueueCase):
    def test_order_and_actions(self):
        self.write_queue([
            kit.row("q-0002", "ttl-old", "ttl-new", "TTL is per\nendpoint.".replace("\n", " ")),
            kit.row("q-0001", None, "ttl-new", "TTL is per endpoint.", suspects=["other"]),
            kit.row("q-0003", "other", "ttl-new", "x", state="applied", outcome="superseded")])
        self.add(({"id": "ship", "kind": "objective", "date": "2026-11", "status": "in progress",
                   "proposed_status": {"to": "done", "date": "2026-11-27"}}, "Ship it.\n"))
        self.add(({"id": "plan", "kind": "objective", "date": "2026-11", "status": "planned"}, "Plan it.\n"))
        self.add(kit.decision("later", "Wait.\n", revisit="2026-11-01"))
        self.add(kit.decision("much-later", "Wait more.\n", revisit="2027-01"))
        before = self.snapshot()
        text = queue.listing(self.diary, date="2026-11-30")
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(text, queue.listing(self.diary, date="2026-11-30"))
        places = [text.index(x) for x in ("2 open rows", "q-0001", "q-0002", "ship", "later")]
        self.assertEqual(places, sorted(places))
        self.assertNotIn("q-0003", text)
        self.assertNotIn("much-later", text)
        first, second = text[text.index("q-0001"):text.index("q-0002")], text[text.index("q-0002"):text.index("ship")]
        self.assertLess(first.index("queue name q-0001"), first.index("queue dismiss q-0001"))
        self.assertNotIn("supersede", first)
        for part in ("> TTL is per endpoint.", "queue supersede q-0002", "queue restate q-0002",
                     "draft the restatement now", "queue retire q-0002", "queue dismiss q-0002",
                     "diary/records/decisions/ttl-old.md", "diary/records/decisions/ttl-new.md"):
            self.assertIn(part, second)
        for part in ("in progress", "proposed: done", "objective confirm ship", "objective reject ship", "plan"):
            self.assertIn(part, text)

    def test_the_date_must_be_a_date(self):
        with self.assertRaisesRegex(queue.QueueError, "date"):
            queue.listing(self.diary, date="today")

    def test_nothing_open(self):
        self.assertIn("no open rows", queue.listing(self.diary))

    def test_a_subject_already_out_of_force_is_marked(self):
        self.add(kit.decision("ttl-new", "TTL is per endpoint.\n", supersedes=["ttl-old"]))
        self.one()
        self.assertIn("already out of force", queue.listing(self.diary))

    def test_a_broken_diary_still_shows_its_rows(self):
        self.one()
        self.add(kit.decision("bad", supersedes=["missing"]))
        text = queue.listing(self.diary)
        self.assertLess(text.index("missing"), text.index("q-0001"))

    def test_a_row_that_names_a_missing_record_is_still_shown(self):
        self.one(subject="gone")
        text = queue.listing(self.diary)
        self.assertIn("q-0001", text)
        self.assertIn("> TTL is per endpoint.", text)

    def test_malformed_rows_are_shown(self):
        self.write_queue([{"id": "q-0001", "state": "open"}, "junk", {"id": 7, "state": "opne", "evidence": ["x"]}])
        text = queue.listing(self.diary)
        self.assertIn("q-0001", text)
        self.assertIn("junk", text)
        self.assertIn("opne", text)

    def test_an_unreadable_queue_says_so_first(self):
        self.write_queue(None, raw="<<<<<<< HEAD\n[]\n")
        text = queue.listing(self.diary)
        self.assertIn("rows may be missing", text)

    def test_both_queues_in_hybrid(self):
        self.ignore(HYBRID)
        self.add(state("local words\n"), root="local")
        self.write_queue([kit.row("q-0002", "ttl-old", "ttl-new", "TTL is per endpoint.")])
        self.write_queue([kit.row("q-0001", "other", None, "local words", found_by="owner")], root="local")
        text = queue.listing(self.diary)
        self.assertIn("2 open rows", text)
        self.assertIn("local queue", text)
        self.assertIn("tracked queue", text)

    def test_stale_views_are_mentioned(self):
        self.assertIn("memtoad render", queue.listing(self.diary))

    def test_control_characters_never_reach_the_terminal(self):
        self.add(kit.decision("ttl-new", "TTL \x1b[31mred\x07.\n"))
        self.one(evidence="TTL \x1b[31mred\x07.")
        self.assertNotIn("\x1b", queue.listing(self.diary))


class Objectives(QueueCase):
    def setUp(self):
        super().setUp()
        self.path = self.add(({"id": "ship", "kind": "objective", "date": "2026-11", "status": "in progress",
                               "proposed_status": {"to": "done", "date": "2026-11-27"}}, "Ship it.\n"))

    def test_confirm(self):
        queue.confirm(self.diary, "ship")
        meta, body = self.record(self.path)
        self.assertEqual((meta["status"], meta["proposed_status"], body), ("done", None, "Ship it.\n"))
        self.refused("no proposed status", queue.confirm, "ship")

    def test_reject(self):
        queue.reject(self.diary, "ship")
        self.assertEqual(self.record(self.path)[0]["status"], "in progress")
        self.assertIsNone(self.record(self.path)[0]["proposed_status"])

    def test_only_objectives(self):
        self.refused("isn't an objective", queue.confirm, "ttl-old")
        self.refused("doesn't exist", queue.reject, "nope")


class Cli(QueueCase):
    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main([*argv, "--diary", self.diary])
        return code, out.getvalue() + err.getvalue()

    def test_listing_and_exit_codes(self):
        self.one()
        code, out = self.run_cli("queue", "list")
        self.assertEqual((code, "q-0001" in out), (0, True))
        code, out = self.run_cli("queue", "supersede", "q-0099")
        self.assertEqual((code, "no row" in out), (1, True))
        code, out = self.run_cli("queue", "supersede", "q-0001")
        self.assertEqual(code, 0, out)
        self.assertIn("memtoad render", out)
        self.add(kit.decision("bad", supersedes=["missing"]))
        self.assertEqual(self.run_cli("queue", "list")[0], 1)

    def test_no_command_prints_control_characters(self):
        self.add(kit.decision("ttl-old", "x\n", retired={"date": "2026-11", "reason": "gone\x1b[31m"}))
        self.one(by=None, evidence="x", found_by="owner")
        code, out = self.run_cli("queue", "retire", "q-0001", "--date", "2026-11", "--reason", "other")
        self.assertEqual((code, "\x1b" in out), (1, False))
        self.run_cli("render")
        with open(os.path.join(self.diary, "lessons_learned.md"), "a") as fh:
            fh.write("\x1b[31m edit\n")
        code, out = self.run_cli("render")
        self.assertEqual((code, "\x1b" in out), (3, False))

    def test_every_listed_action_really_runs(self):
        for command, row in (("retire", {}), ("restate", {}), ("dismiss", {}),
                             ("name", {"subject": None, "suspects": ["ttl-old"]})):
            self.write_queue([dict(kit.row("q-0001", "ttl-old", "ttl-new", "TTL is per endpoint."), **row)])
            extra = {"retire": ["--date", "2026-11-30", "--reason", "gone"], "restate": ["--by", "other"],
                     "dismiss": ["--reason", "no"], "name": ["--subject", "ttl-old"]}[command]
            code, out = self.run_cli("queue", command, "q-0001", *extra)
            self.assertEqual(code, 0, out)
            self.add(kit.decision("ttl-old", "TTL is five minutes.\n"))
            self.add(kit.lesson("other", "Another rule.\n"))

    def test_the_launcher_ignores_the_project_it_runs_in(self):
        self.one()
        for name in ("json.py", "argparse.py"):
            fmt.write_text(os.path.join(self.top, name), "raise SystemExit('shadowed')\n")
        os.makedirs(os.path.join(self.top, "memtoad"))
        fmt.write_text(os.path.join(self.top, "memtoad", "__init__.py"), "raise SystemExit('shadowed')\n")
        res = subprocess.run([sys.executable, "-I", RUN_PY, "queue", "list"], cwd=self.top, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("q-0001", res.stdout)


if __name__ == "__main__":
    unittest.main()
