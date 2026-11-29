import unittest

import memtoad_testkit as kit
from memtoad import model

HASH = "sha256:" + "0" * 64


class Records(unittest.TestCase):
    def ok(self, meta):
        self.assertEqual(model.validate_record(meta), [])

    def bad(self, meta, fragment):
        problems = model.validate_record(meta)
        self.assertTrue(any(fragment in p for p in problems), f"{fragment!r} not in {problems}")

    def test_valid_records_of_each_kind(self):
        self.ok(kit.decision("d")[0])
        self.ok(kit.decision("d", supersedes=["a"], retired=None, revisit="2027-01", index="One line",
                             digest="A digest.")[0])
        self.ok({"id": "p", "kind": "purpose", "date": "2026-11-28"})
        self.ok({"id": "o", "kind": "objective", "date": "2026-11", "status": "in progress",
                 "proposed_status": {"to": "done", "date": "2026-11-27"}})
        self.ok({"id": "n", "kind": "non-goal", "date": "2026-11", "revisit": "2027-03-01"})
        self.ok({"id": "state", "kind": "state", "date": "2026-11-28"})
        self.ok({"id": "session_context", "kind": "carried", "date": "2026-11-28",
                 "source": "diary/session_context.md"})

    def test_month_precision_dates(self):
        self.ok(kit.decision("d", date="2026-06")[0])
        self.bad(kit.decision("d", date="June 2026")[0], "invalid date")
        self.bad(kit.decision("d", date="2026-13")[0], "invalid date")
        self.bad(kit.decision("d", date="2026-02-30")[0], "invalid date")
        self.bad(kit.decision("d", date="2026")[0], "invalid date")
        self.ok(kit.lesson("l", date=None)[0])  # undated in 2.0
        self.bad({"id": "p", "kind": "purpose", "date": None}, "invalid date")
        self.bad({"id": "state", "kind": "state", "date": None}, "invalid date")

    def test_fields_by_kind(self):
        self.bad({"id": "x", "kind": "decision", "date": "2026-11"}, "missing required field 'level'")
        self.bad({"id": "x", "kind": "objective", "date": "2026-11"}, "missing required field 'status'")
        self.bad({"id": "x", "kind": "carried", "date": "2026-11"}, "missing required field 'source'")
        self.bad(kit.decision("x", status="done")[0], "'status' is not allowed for kind 'decision'")
        self.bad(kit.lesson("x", revisit="2027-01")[0], "'revisit' is not allowed")
        self.bad({"id": "x", "kind": "purpose", "date": "2026-11", "level": "principle"}, "'level' is not allowed")
        self.bad(kit.decision("x", colour="red")[0], "'colour' is not allowed")
        self.bad({"kind": "decision", "level": "detail"}, "missing required field 'id'")
        self.bad({"id": "x", "kind": "rule", "date": "2026-11"}, "unknown kind")

    def test_field_values(self):
        self.bad(kit.decision("x", level="high")[0], "invalid level")
        self.bad(kit.decision("Bad Id")[0], "invalid id")
        self.bad(kit.decision("x", supersedes="a")[0], "supersedes must be a list")
        self.bad(kit.decision("x", supersedes=["a", "a"])[0], "twice")
        self.bad(kit.decision("x", retired={"date": "2026-11"})[0], "retired must be null or")
        self.bad(kit.decision("x", retired={"date": "2026-11", "reason": " "})[0], "retired needs a reason")
        self.bad(kit.decision("x", index="two\nlines")[0], "index must be one line")
        self.bad({"id": "o", "kind": "objective", "date": "2026-11", "status": "finished"}, "invalid status")
        self.bad({"id": "other", "kind": "state", "date": "2026-11"}, "state record's id")


class Rows(unittest.TestCase):
    def ok(self, row):
        self.assertEqual(model.validate_row(row), [])

    def bad(self, row, fragment):
        problems = model.validate_row(row)
        self.assertTrue(any(fragment in p for p in problems), f"{fragment!r} not in {problems}")

    def test_valid_rows(self):
        self.ok(kit.row("q-0001", "a", "b", "quote"))
        self.ok(kit.row("q-0002", "a", None, "quote", found_by="owner"))
        self.ok(kit.row("q-0003", None, "b", "quote", suspects=["a", "c"]))
        self.ok(kit.row("q-0004", "a", None, "quote", found_by="compaction",
                        source={"file": "diary/session_context.md", "line": 12}))
        self.ok(kit.row("q-0005", "a", "b", "quote", state="applied", outcome="restated", opened_at="1525792"))
        self.ok(kit.row("q-0006", "a", "b", "quote", state="dismissed", reason="not an override",
                        hashes={"a": HASH, "b": HASH}))
        self.ok(kit.row("q-12345", "a", "b", "quote"))

    def test_subject_null_is_only_an_unresolved_capture(self):
        self.bad(kit.row("q-0001", None, "b", "q", found_by="owner"), "only for an unresolved capture")
        self.bad(kit.row("q-0001", None, None, "q"), "only for an unresolved capture")
        self.bad(kit.row("q-0001", "a", "b", "q", suspects=["c"]), "suspects is only for")
        self.bad(kit.row("q-0001", "a", "a", "q"), "same record")

    def test_migration_provenance(self):
        self.bad(kit.row("q-0001", "a", None, "q", found_by="migration"), "needs source")
        self.bad(kit.row("q-0001", "a", None, "q", found_by="migration", source={"file": "f", "line": True}),
                 "needs source")
        self.bad(kit.row("q-0001", "a", None, "q", found_by="migration", source={"file": "f", "line": 0}),
                 "needs source")
        self.bad(kit.row("q-0001", "a", "b", "q", source={"file": "f", "line": 1}), "source is only for")

    def test_states(self):
        self.bad(kit.row("q-0001", "a", "b", "q", state="applied"), "needs an outcome")
        self.bad(kit.row("q-0001", "a", "b", "q", outcome="retired"), "only an applied row")
        self.bad(kit.row("q-0001", "a", "b", "q", state="dismissed", hashes={"a": HASH, "b": HASH}),
                 "needs a reason")
        self.bad(kit.row("q-0001", "a", "b", "q", state="dismissed", reason="r", hashes={"a": HASH}),
                 "every record it names")
        self.bad(kit.row("q-0001", None, "b", "q", suspects=["c"], state="dismissed", reason="r",
                         hashes={"b": HASH}), "every record it names")
        self.bad(kit.row("q-0001", "a", "b", "q", state="closed"), "invalid state")

    def test_fields(self):
        self.bad(kit.row("Q-1", "a", "b", "q"), "invalid row id")
        self.bad(kit.row("q-001", "a", "b", "q"), "invalid row id")
        self.bad(kit.row("q-0001", "a", "b", "q", found_by="grep"), "invalid found_by")
        self.bad(kit.row("q-0001", "a", "b", "   "), "evidence must be quoted text")
        self.bad(kit.row("q-0001", "a", "b", "q", opened_at="HEAD"), "opened_at")
        self.bad(kit.row("q-0001", "a", "b", "q", hashes={"a": "md5:00"}), "hashes must map")
        self.bad(dict(kit.row("q-0001", "a", "b", "q"), extra=1), "unknown field 'extra'")
        self.bad({"id": "q-0001"}, "missing required field 'evidence'")


if __name__ == "__main__":
    unittest.main()
