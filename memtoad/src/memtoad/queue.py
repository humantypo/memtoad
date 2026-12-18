"""`memtoad queue`: show the override queue, and carry out what the owner decided about a row (design §4.2, §4.12).

Settling a row changes a record and a queue file, which must agree. So each action needs a diary that passes `check`,
writes the record before the queue, runs `check` again, and puts every byte back on an error. After a crash in between,
the row is still open and rerunning finishes it. The tool never writes a rule's text, and every reason comes from the
caller.
"""

from __future__ import annotations

import os

from memtoad import check, fmt, gitscope, layout, model, render


class QueueError(Exception):
    """The action was refused, and nothing was written."""


# ------------------------------------------------------------------------------------------------ actions

class _Work:
    """The diary, checked, with one open row to work on."""

    def __init__(self, diary_path, row_id):
        report = check.run(diary_path)
        if report.errors:
            raise QueueError("the diary has errors; fix them first:\n" + _errors(report))
        self.path, self.diary = diary_path, report.diary
        self.by_id = {r.id: r for r in self.diary.records}
        self.row = None
        for q in self.diary.queues:
            for row in q.rows:
                if row.get("id") == row_id:
                    self.queue, self.row = q, row
        if self.row is None:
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

    def settle(self, state, outcome=None, reason=None):
        self.row["state"], self.row["outcome"] = state, outcome
        if reason is not None:
            self.row["reason"] = reason

    def commit(self, *records):
        """Records first, then the queue: after a crash in between the row is still open, and rerunning finishes it."""
        _transact(self.path, [(r.path, fmt.emit_record(r.meta, r.body)) for r in records]
                  + [(self.queue.path, check.canonical_queue(self.queue.rows))])


def _transact(diary_path, writes):
    """Write the files in order, then check. On any error every byte is put back, and a new file is removed."""
    saved, made = {}, None
    try:
        for path, text in writes:
            if path not in saved:
                saved[path] = None
                if os.path.exists(path):
                    with open(path, "rb") as fh:
                        saved[path] = fh.read()
            if not os.path.isdir(os.path.dirname(path)):
                made = os.path.dirname(path)  # local/, for its first row
                os.mkdir(made)
            fmt.write_text(path, text)
        report = check.run(diary_path)
    except BaseException:
        _restore(saved, made)
        raise
    if report.errors:
        _restore(saved, made)
        raise QueueError("refused, and everything is as it was:\n" + _errors(report))


def _errors(report) -> str:
    return "\n".join(f"  {p.path}: {p.message}" for p in report.errors)


def _restore(saved, made=None) -> None:
    for path, data in saved.items():
        if data is not None:
            with open(path, "wb") as fh:
                fh.write(data)
        elif os.path.exists(path):
            os.remove(path)
    if made:
        os.rmdir(made)


def _reason(text) -> str:
    if not isinstance(text, str) or not text.strip():
        raise QueueError("a reason is required")
    return text.strip()


def add(diary_path, found_by, evidence, subject=None, by=None, suspects=()):
    """Add an open row, and return its id. The queue follows the evidence: the tracked one when a tracked record holds
    it, else the local one where the mode has one, so spoken words don't land in a tracked file."""
    if found_by not in model.FOUND_BY or found_by in model.MIGRATION_FOUND_BY:
        raise QueueError("found_by must be capture, conflict, review or owner")
    report = check.run(diary_path)
    if report.errors:
        raise QueueError("the diary has errors; fix them first:\n" + _errors(report))
    diary = report.diary
    row = {"subject": subject, "by": by, "suspects": list(suspects), "found_by": found_by, "evidence": evidence}
    for q in diary.queues:
        for old in q.rows:
            if old["state"] == "open" and all(model.row_value(old, k) == row[k] for k in ("subject", "by", "suspects", "evidence")):
                raise QueueError(f"{old['id']} already says this")
    last = max((model.row_number(r["id"]) for q in diary.queues for r in q.rows), default=0)
    top = gitscope.toplevel(diary_path)
    row.update(id=f"q-{last + 1:04d}", source=None, opened_at=gitscope.head(top) if top else None, state="open",
               outcome=None, reason=None)
    tracked = diary.mode == "shared" or (diary.mode == "hybrid" and any(
        r.root.scope == "tracked" and evidence in r.searchable_text() for r in diary.records))
    scope = "tracked" if tracked else "local"
    if found_by != "owner" and not any(evidence in r.searchable_text() for r in diary.records):
        raise QueueError("its evidence isn't found verbatim in a record")
    path = os.path.join(diary_path, "records" if tracked else "local", layout.QUEUE_FILE)
    rows = next((q.rows for q in diary.queues if q.root.scope == scope), [])
    _transact(diary_path, [(path, check.canonical_queue([*rows, row]))])
    return row["id"]


def _successor(diary_path, row_id, by, outcome):
    work = _Work(diary_path, row_id)
    subject, was = work.subject(), work.get("by")
    if outcome == "restated" and by == was:
        raise QueueError(f"{by} is the record that overrides it already: use supersede, or restate with a new record")
    record = work.rule(by)
    if by == subject.id:
        raise QueueError("a record can't supersede itself")
    if by not in {r.id for r in render.in_force(work.diary.records)}:
        raise QueueError(f"{by} isn't in force")
    work.row["by"] = by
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


def supersede(diary_path, row_id, by):
    """An existing record replaces the subject. It is always named: the record a row was found with may not be the one."""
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
    """Not an override. It stays dismissed; a new finding is a new row."""
    reason = _reason(reason)
    work = _Work(diary_path, row_id)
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
    work.row["subject"], work.row["suspects"] = subject, []
    work.commit()


# ------------------------------------------------------------------------------------------------ the listing

def listing(diary_path, date=None) -> str:
    return build(diary_path, date)[0]


def build(diary_path, date=None):
    """(text, whether check found errors). Read-only. A broken diary still shows every row that can be read: a known
    override must never disappear because something else is wrong."""
    if date is not None and not model.valid_date(date):
        raise QueueError("--date must be YYYY-MM-DD")
    report = check.run(diary_path)
    diary = report.diary
    by_id = {}
    for r in diary.records:
        by_id.setdefault(r.id, r)
    out = []
    if report.errors:
        out += [f"CHECK FOUND {len(report.errors)} ERRORS. Fix these before working the queue:"]
        out += [f"  {p.path}: {p.message}" for p in report.errors]
        out += [f"  {r.name}/queue.json can't be read, so rows may be missing below" for r in _unread(diary)]
        out.append("")

    open_rows, broken = _open_rows(diary)
    n = len(open_rows)
    out.append(f"OVERRIDE QUEUE: {n or 'no'} open row{'s' * (n != 1)}")
    for q, row in open_rows:
        out += ["", *row_lines(diary, by_id, q, row), *_action_lines(row)]
    for q, row in broken:
        out += ["", f"A row in the {q.root.scope} queue that check can't read:", "  " + fmt.dumps(row).replace("\n", "\n  ")]

    live = render.newest_first(render.in_force(diary.records))
    objectives = [r for r in live if r.kind == "objective"]
    proposed = [r for r in objectives if r.meta.get("proposed_status")]
    if proposed:
        out += ["", "STATUS PROPOSALS"]
        for r in proposed:
            p = r.meta["proposed_status"]
            out += [f"  {r.id}: {render.goal_text(r)}", f"    {r.meta.get('status')} (proposed: {p['to']}, {p['date']})"]
    rest = [r for r in objectives if r not in proposed]
    if rest:
        out += ["", "OBJECTIVES"] + [f"  {r.id} [{r.meta.get('status')}]: {render.goal_text(r)}" for r in rest]
    due = [r for r in live if date and r.meta.get("revisit") and r.meta["revisit"] <= date[:len(r.meta["revisit"])]]
    if due:
        out += ["", "DUE FOR ANOTHER LOOK (a flag only; nothing is retired by its date)"]
        out += [f"  {r.id} (revisit {r.meta['revisit']}): {render.title(r)}" for r in due]
    out += _view_lines(diary_path, report)
    return fmt.printable("\n".join(out)) + "\n", bool(report.errors)


def brief(diary_path, compacted=False) -> str:
    """The open rows, one line each, for the hook that runs when a session starts, resumes or is compacted: sessions
    run for days without /startup, and an open row nobody sees is never settled. Empty when there is nothing to show,
    so a project with no open rows hears nothing. Read-only. A broken diary still shows every row that can be read.
    After a compaction the rows are named again, but the task in hand isn't interrupted for them."""
    report = check.run(diary_path)
    diary = report.diary
    by_id = {}
    for r in diary.records:
        by_id.setdefault(r.id, r)
    open_rows, broken = _open_rows(diary)
    unread = _unread(diary)
    if not (open_rows or broken or unread):
        return ""
    n = len(open_rows)
    out = []
    if n:
        head = f"MEMTOAD: {n} open override row{'s' * (n != 1)}. Each names a rule that may no longer hold: " \
               "don't treat it as in force. "
        if compacted:
            out.append(head + "Named again after compaction: don't interrupt the task in hand for them. At the next "
                       "natural break, offer to settle them, unless the user already chose to leave them open in this "
                       "session (`memtoad queue list` gives the evidence and the actions).")
        else:
            out.append(head + "Before other work, show the rows to the user and offer to settle each, as the memtoad "
                       "startup skill does (`memtoad queue list` gives the evidence and the actions). Leaving a row "
                       "open is the user's choice.")
    for _q, row in open_rows:
        subject, by = model.row_value(row, "subject"), model.row_value(row, "by")
        if subject is None:
            what = "subject not known yet; suspects: " + (", ".join(model.row_value(row, "suspects")) or "none")
        else:
            record = by_id.get(subject)
            name = render.title(record) if record else "no such record"
            what = subject if name == subject else f"{subject} — {name}"
        out.append(f"  {row['id']}: {what}" + (f" (may be overridden by {by})" if by else ""))
    if broken or unread or report.errors:
        out.append(f"MEMTOAD: the override queue can't be read in full ({len(report.errors)} check errors), so rows "
                   "may be missing. Run `memtoad queue list` and show the user what it says.")
    return fmt.printable("\n".join(out)) + "\n"


def _open_rows(diary):
    """(open rows, rows check can't read), each as (queue, row). Rows about one subject stand together, in the order
    the first of them was found."""
    open_rows, broken = [], []
    for q in diary.queues:
        for row in q.rows:
            if not isinstance(row, dict) or model.validate_row(row):
                broken.append((q, row))
            elif row["state"] == "open":
                open_rows.append((q, row))
    open_rows.sort(key=lambda qr: model.row_number(qr[1]["id"]))
    first = {}
    for _q, row in open_rows:
        first.setdefault(model.row_value(row, "subject") or row["id"], model.row_number(row["id"]))
    open_rows.sort(key=lambda qr: first[model.row_value(qr[1], "subject") or qr[1]["id"]])
    return open_rows, broken


def _unread(diary):
    """The roots whose queue.json exists but couldn't be read."""
    return [r for r in diary.roots if os.path.isfile(os.path.join(r.path, "queue.json"))
            and r.path not in {q.root.path for q in diary.queues}]


def _where(diary, by_id, rec_id):
    record = by_id.get(rec_id)
    if record is None:
        return f"{rec_id} (no such record)"
    rel = os.path.relpath(record.path, os.path.dirname(os.path.abspath(diary.path))).replace(os.sep, "/")
    return f"{rec_id} — {render.title(record)} ({rel})"


def row_lines(diary, by_id, q, row):
    """What a row says, for the listing and the review pack."""
    row_id, subject, by = row["id"], model.row_value(row, "subject"), model.row_value(row, "by")
    lines = [f"{row_id} ({q.root.scope} queue, found by {row['found_by']})"]
    if subject is None:
        lines.append("  subject: not known yet")
        lines += [f"  suspect: {_where(diary, by_id, s)}" for s in model.row_value(row, "suspects")]
    else:
        lines.append(f"  may no longer hold: {_where(diary, by_id, subject)}")
        if subject in by_id and subject not in {r.id for r in render.in_force(diary.records)}:
            lines.append("  it is already out of force")
    stale = by in by_id and by not in {r.id for r in render.in_force(diary.records)}
    lines.append(f"  overridden by: {_where(diary, by_id, by) if by else 'no record yet'}"
                 + (", itself no longer in force" if stale else ""))
    source = model.row_value(row, "source")
    lines.append("  evidence" + (f" (from 2.0's {source})" if source else "") + ":")
    lines += ["    > " + line for line in row["evidence"].split("\n")]
    if model.row_value(row, "opened_at"):
        lines.append(f"  known since after commit {row['opened_at'][:12]}")
    return lines


def _action_lines(row):
    row_id, lines = row["id"], ["  actions (to settle a row whose subject is already out of force, repeat what did that):"]
    if model.row_value(row, "subject") is None:
        lines += [f"    name the subject:  memtoad queue name {row_id} --subject ID"]
    else:
        lines += [f"    restate:           draft the restatement now (the complete current rule, as a new record the owner "
                  f"approves), then memtoad queue restate {row_id} --by NEW-ID",
                  f"    supersede:         memtoad queue supersede {row_id} --by ID",
                  f"    retire:            memtoad queue retire {row_id} --date YYYY-MM-DD --reason TEXT"]
    lines.append(f"    dismiss:           memtoad queue dismiss {row_id} --reason TEXT")
    return lines


def _view_lines(diary_path, report):
    if report.errors:
        return []
    result = render.run(diary_path, write=False)
    lines = [f"  {c.key}: {c.detail}" for c in result.conflicts] + [f"  {k}: out of date" for k in result.written]
    return ["", "VIEWS that aren't what the records say (run memtoad render):", *lines] if lines else []
