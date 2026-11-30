"""`memtoad queue` and `memtoad objective`: show the override queue, and carry out what the owner decided about a row
(design §4.2, §4.5, §4.12).

The actions do the bookkeeping a prompt can't do reliably: text hashes, keys unique across queues, front matter. They
never write a rule's text, and every reason comes from the caller. Each action is a transaction: the diary must pass
`check` before, and still pass it after, or every byte is put back.
"""

from __future__ import annotations

import os

from memtoad import check, fmt, model, render

# A reason shorter than this can match local text by chance ("no", "gone"), so the leak check skips it.
MIN_LEAK = 12
# So is one local phrase inside a longer reason, from this many words in a row.
LEAK_WORDS = 5


class QueueError(Exception):
    """The action was refused, and nothing was written."""


# ------------------------------------------------------------------------------------------------ actions

class _Work:
    """The diary, checked, with one open row to work on."""

    def __init__(self, diary_path, row_id=None):
        # Dismissed rows whose texts changed are reopened in memory, so they can be worked; nothing is written yet.
        report = check.run(diary_path, write=False)
        if report.errors:
            raise QueueError("the diary has errors; fix them first:\n" + _errors(report))
        self.path, self.diary = diary_path, report.diary
        self.by_id = {r.id: r for r in self.diary.records}
        self.saved = {}
        if row_id is None:
            return
        for q in self.diary.queues:
            for row in q.rows:
                if row.get("id") == row_id:
                    self.queue, self.row = q, row
        if not hasattr(self, "row"):
            raise QueueError(f"no row {row_id} in any queue")
        if self.row["state"] != "open":
            raise QueueError(f"{row_id} is {self.row['state']}, not open")

    def get(self, key):
        return model.row_value(self.row, key)

    def rule(self, rec_id):
        record = self.by_id.get(rec_id)
        if record is None:
            raise QueueError(f"{rec_id!r} doesn't exist")
        if record.kind in model.NOT_TARGETS:
            raise QueueError(f"{rec_id!r} is a {record.kind} record, which can't be a target")
        return record

    def subject(self):
        if self.get("subject") is None:
            raise QueueError(f"{self.row['id']} has no subject: name the subject first")
        return self.rule(self.get("subject"))

    def claim_key(self, subject, by):
        """One row per override, in any state and any queue (§4.2)."""
        for q in self.diary.queues:
            for row in q.rows:
                if row is not self.row and model.row_value(row, "subject") == subject \
                        and model.row_value(row, "by") == by:
                    raise QueueError(f"{row['id']} already covers this override ({row['state']})")
        self.row["subject"], self.row["by"] = subject, by

    def settle(self, state, outcome=None, reason=None):
        self.row["state"], self.row["outcome"] = state, outcome
        if reason is not None:
            self.row["reason"] = reason
        self.row["hashes"] = {i: self.by_id[i].text_hash for i in model.named_ids(self.row)}

    def no_local_text(self, reason, record=None):
        """A reason that goes into a tracked file may not be text that only local records hold (§4.11)."""
        into_tracked = self.queue.root.scope == "tracked" or (record is not None and record.root.scope == "tracked")
        if not into_tracked:
            return
        words = reason.split()
        phrases = [" ".join(words[i:i + LEAK_WORDS]) for i in range(len(words) - LEAK_WORDS + 1)]
        if len(reason.strip()) >= MIN_LEAK:
            phrases.append(" ".join(words))
        texts = [(r.root.scope, " ".join(r.searchable_text().split())) for r in self.diary.records]
        for phrase in phrases:
            if {scope for scope, text in texts if phrase in text} == {"local"}:
                raise QueueError(f"the reason holds local text ({phrase!r}), and it would go into a tracked file")

    def write(self, path, text):
        if path not in self.saved:
            with open(path, "rb") as fh:
                self.saved[path] = fh.read()
        fmt.write_text(path, text)

    def commit(self, *records):
        """Records first, then the queue: after a crash in between the row is still open, and rerunning finishes it."""
        try:
            for record in records:
                self.write(record.path, fmt.emit_record(record.meta, record.body))
            if hasattr(self, "row"):
                self.write(self.queue.path, check.canonical_queue(self.queue.rows))
            report = check.run(self.path, write=False)
        except BaseException:
            _restore(self.saved)
            raise
        if report.errors:
            _restore(self.saved)
            raise QueueError("refused, and everything is as it was:\n" + _errors(report))


def _errors(report) -> str:
    return "\n".join(f"  {p.path}: {p.message}" for p in report.errors)


def _restore(saved) -> None:
    for path, data in saved.items():
        with open(path, "wb") as fh:
            fh.write(data)


def _reason(text) -> str:
    if not isinstance(text, str) or not text.strip():
        raise QueueError("a reason is required")
    return text.strip()


def _successor(diary_path, row_id, by, outcome):
    work = _Work(diary_path, row_id)
    subject, was = work.subject(), work.get("by")
    by = by or was
    if by is None:
        raise QueueError(f"{row_id} names no successor: give one with --by")
    if outcome == "restated" and by == was:
        raise QueueError(f"{by} is the record that overrides it already: use supersede, or restate with a new record")
    record = work.rule(by)
    if by == subject.id:
        raise QueueError("a record can't supersede itself")
    if by not in {r.id for r in render.in_force(work.diary.records)}:
        raise QueueError(f"{by} isn't in force")
    work.claim_key(subject.id, by)
    changed = []
    supersedes = model.field_value(record.meta, "supersedes")
    if subject.id not in supersedes:
        record.meta["supersedes"] = sorted([*supersedes, subject.id])
        changed.append(record)
    note = None
    if was not in (None, by):
        note = "; ".join(x for x in (work.get("reason"), f"found as overridden by {was}") if x)
    work.settle("applied", outcome, note)
    work.commit(*changed)


def supersede(diary_path, row_id, by=None):
    """An existing record replaces the subject."""
    _successor(diary_path, row_id, by, "superseded")


def restate(diary_path, row_id, by):
    """A new record, already written and approved, states the complete current rule and replaces the subject."""
    _successor(diary_path, row_id, by, "restated")


def retire(diary_path, row_id, date, reason):
    """The subject no longer applies, and nothing replaces it."""
    reason = _reason(reason)
    if not model.valid_date(date):
        raise QueueError("the date must be YYYY-MM or YYYY-MM-DD")
    work = _Work(diary_path, row_id)
    subject = work.subject()
    work.no_local_text(reason, subject)
    retired = {"date": date, "reason": reason}
    changed = []
    if subject.meta.get("retired") is None:
        subject.meta["retired"] = retired
        changed.append(subject)
    elif subject.meta["retired"] != retired:
        was = subject.meta["retired"]
        raise QueueError(f"{subject.id} is already retired ({was['date']}: {was['reason']}); repeat that date and "
                         "reason to settle the row")
    work.settle("applied", "retired")
    work.commit(*changed)


def dismiss(diary_path, row_id, reason):
    """Not an override. The row reopens when a record it names changes."""
    reason = _reason(reason)
    work = _Work(diary_path, row_id)
    work.no_local_text(reason)
    work.settle("dismissed", None, reason)
    work.commit()


def name(diary_path, row_id, subject):
    """Give an unresolved capture its subject. The row stays open and becomes an ordinary one."""
    work = _Work(diary_path, row_id)
    if work.get("subject") is not None:
        raise QueueError(f"{row_id} already has a subject: {work.get('subject')}")
    work.rule(subject)
    if subject == work.get("by"):
        raise QueueError("a record can't override itself")
    work.claim_key(subject, work.get("by"))
    work.row["suspects"] = []
    work.commit()


def _proposal(diary_path, rec_id, accept):
    work = _Work(diary_path)
    record = work.by_id.get(rec_id)
    if record is None:
        raise QueueError(f"{rec_id!r} doesn't exist")
    if record.kind != "objective":
        raise QueueError(f"{rec_id!r} isn't an objective")
    proposed = record.meta.get("proposed_status")
    if not proposed:
        raise QueueError(f"{rec_id!r} has no proposed status")
    if accept:
        record.meta["status"] = proposed["to"]
    record.meta["proposed_status"] = None
    work.commit(record)


def confirm(diary_path, rec_id):
    _proposal(diary_path, rec_id, True)


def reject(diary_path, rec_id):
    _proposal(diary_path, rec_id, False)


# ------------------------------------------------------------------------------------------------ the listing

def listing(diary_path, date=None) -> str:
    return build(diary_path, date)[0]


def build(diary_path, date=None):
    """(text, whether check found errors). Read-only. A broken diary still shows every row that can be read: a known
    override must never disappear because something else is wrong."""
    if date is not None and not model.valid_date(date):
        raise QueueError("--date must be YYYY-MM-DD")
    report = check.run(diary_path, write=False)
    diary = report.diary
    by_id = {}
    for r in diary.records:
        by_id.setdefault(r.id, r)
    out = []
    if report.errors:
        out += [f"CHECK FOUND {len(report.errors)} ERRORS. Fix these before working the queue:"]
        out += [f"  {p.path}: {p.message}" for p in report.errors]
        unread = [r for r in diary.roots if os.path.isfile(os.path.join(r.path, "queue.json"))
                  and r.path not in {q.root.path for q in diary.queues}]
        out += [f"  {r.name}/queue.json can't be read, so rows may be missing below" for r in unread]
        out.append("")

    pending = {row_id: why for _path, row_id, why in report.reopened}
    open_rows, broken = [], []
    for q in diary.queues:
        for row in q.rows:
            if not isinstance(row, dict) or model.validate_row(row):
                broken.append((q, row))
            elif row["state"] == "open":
                open_rows.append((q, row))
    open_rows.sort(key=lambda qr: model.row_number(qr[1]["id"]))
    n = len(open_rows)
    out.append(f"OVERRIDE QUEUE: {n or 'no'} open row{'s' * (n != 1)}")
    for q, row in open_rows:
        out += ["", *_row_lines(diary, by_id, q, row, pending)]
    for q, row in broken:
        out += ["", f"A row in the {q.root.scope} queue that check can't read:", "  " + fmt.dumps(row).replace("\n", "\n  ")]

    live = render.newest_first(render.in_force(diary.records))
    objectives = [r for r in live if r.kind == "objective"]
    proposed = [r for r in objectives if r.meta.get("proposed_status")]
    if proposed:
        out += ["", "STATUS PROPOSALS"]
        for r in proposed:
            p = r.meta["proposed_status"]
            out += [f"  {r.id}: {render.goal_text(r)}", f"    {r.meta.get('status')} (proposed: {p['to']}, {p['date']})",
                    f"    memtoad objective confirm {r.id}", f"    memtoad objective reject {r.id}"]
    rest = [r for r in objectives if r not in proposed]
    if rest:
        out += ["", "OBJECTIVES"] + [f"  {r.id} [{r.meta.get('status')}]: {render.goal_text(r)}" for r in rest]
    due = [r for r in live if date and r.meta.get("revisit") and r.meta["revisit"] <= date[:len(r.meta["revisit"])]]
    if due:
        out += ["", "DUE FOR ANOTHER LOOK (a flag only; nothing is retired by its date)"]
        out += [f"  {r.id} (revisit {r.meta['revisit']}): {render.title(r)}" for r in due]
    out += _view_lines(diary_path, report)
    return fmt.printable("\n".join(out)) + "\n", bool(report.errors)


def _where(diary, by_id, rec_id):
    record = by_id.get(rec_id)
    if record is None:
        return f"{rec_id} (no such record)"
    rel = os.path.relpath(record.path, os.path.dirname(os.path.abspath(diary.path))).replace(os.sep, "/")
    return f"{rec_id} — {render.title(record)} ({rel})"


def _row_lines(diary, by_id, q, row, pending):
    row_id, subject, by = row["id"], model.row_value(row, "subject"), model.row_value(row, "by")
    lines = [f"{row_id} ({q.root.scope} queue, found by {row['found_by']})"]
    if subject is None:
        lines.append("  subject: not known yet")
        lines += [f"  suspect: {_where(diary, by_id, s)}" for s in model.row_value(row, "suspects")]
    else:
        lines.append(f"  may no longer hold: {_where(diary, by_id, subject)}")
        if subject in by_id and subject not in {r.id for r in render.in_force(diary.records)}:
            lines.append("  it is already out of force: repeat what put it out of force to settle the row, or dismiss it")
    lines.append(f"  overridden by: {_where(diary, by_id, by) if by else 'no record yet'}")
    source = model.row_value(row, "source")
    lines.append("  evidence" + (f" (2.0 {source['file']}:{source['line']})" if source else "") + ":")
    lines += ["    > " + line for line in row["evidence"].split("\n")]
    if model.row_value(row, "opened_at"):
        lines.append(f"  known since after commit {row['opened_at'][:12]}")
    if model.row_value(row, "reason"):
        why = f" ({pending[row_id]})" if row_id in pending else ""
        lines.append(f"  reopened{why}; dismissed before because: {row['reason']}")
    lines.append("  actions:")
    if subject is None:
        lines += [f"    name the subject:  memtoad queue name {row_id} --subject ID"]
    else:
        lines += [f"    restate:           draft the restatement now (the complete current rule, as a new record the owner "
                  f"approves), then memtoad queue restate {row_id} --by NEW-ID",
                  f"    supersede:         memtoad queue supersede {row_id}" + ("" if by else " --by ID"),
                  f"    retire:            memtoad queue retire {row_id} --date YYYY-MM-DD --reason TEXT"]
    lines.append(f"    dismiss:           memtoad queue dismiss {row_id} --reason TEXT")
    return lines


def _view_lines(diary_path, report):
    if report.errors:
        return []
    result = render.run(diary_path, write=False)
    lines = [f"  {c.key}: {c.detail}" for c in result.conflicts] + [f"  {k}: out of date" for k in result.written]
    return ["", "VIEWS that aren't what the records say (run memtoad render):", *lines] if lines else []
