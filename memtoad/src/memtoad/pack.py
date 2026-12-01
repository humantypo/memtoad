"""`memtoad pack` (design §4.6): one self-contained Markdown file for a reviewer, from the tracked records at a commit."""

from __future__ import annotations

import os
import tempfile

from memtoad import check, fmt, gitscope, model, queue, render

SECTIONS = (("Goals", ("purpose", "objective", "non-goal")), ("State", ("state",)), ("Decisions in force", ("decision",)),
            ("Lessons in force", ("lesson",)), ("Carried over from 2.0, not yet sorted", ("carried",)))
LEFT_OUT = ("Left out: anything local, which in a Hybrid project includes the current state and the local queue's open rows; "
            "records no longer in force; settled rows other than the dismissals below; Claude's auto-memory; and `CLAUDE.md`. "
            "`git diff` on `diary/records/` shows what changed since another commit.")


class PackError(Exception):
    """There is no pack to write, and nothing was written."""


def write(diary_path: str, commit: str, out: str) -> None:
    if os.path.lexists(out):
        raise PackError(f"{out} exists already")
    try:
        text = build(diary_path, commit)
    except gitscope.GitError as exc:
        raise PackError(str(exc)) from None
    fmt.write_text(out, text)


def build(diary_path: str, commit: str) -> str:
    # The diary itself may be gone from the working tree, so ask git from the nearest directory that is there.
    top = gitscope.toplevel(os.path.dirname(os.path.abspath(diary_path)))
    if not top:
        raise PackError("the diary isn't in a git repository")
    sha = gitscope.commit(commit, top)
    if sha is None:
        raise PackError(f"no commit {commit!r}")
    diary_rel = gitscope.relative(diary_path, top)
    records_rel = diary_rel + "/records"
    with tempfile.TemporaryDirectory(prefix="memtoad-pack-") as tmp:
        diary = os.path.join(tmp, os.path.basename(diary_rel))
        paths = gitscope.committed(records_rel, top, sha)
        if not paths:
            raise PackError(f"no tracked records at {sha[:12]}; a Private diary has no pack")
        for path in paths:
            target = os.path.join(diary, "records", os.path.relpath(path, records_rel))
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "wb") as fh:
                fh.write(gitscope.blob(sha, path, top))
        report = check.run(diary, use_git=False)
        if report.errors:
            raise PackError(f"the records at {sha[:12]} have errors:\n"
                            + "\n".join(f"  {os.path.relpath(p.path, tmp)}: {p.message}" for p in report.errors))
        return _text(report.diary, sha, gitscope.commit_date(sha, top))


def _text(diary, sha, date) -> str:
    by_id = {r.id: r for r in diary.records}
    live = render.in_force(diary.records)
    live_ids = {r.id for r in live}
    rows = [(q, row) for q in diary.queues for row in q.rows]
    still = [(q, row) for q, row in rows if row["state"] == "dismissed"
             and (model.row_value(row, "subject") or model.row_value(row, "by")) in live_ids]
    out = ["# Memtoad review pack", "", f"Commit {sha} ({date}). The tracked records, as they were at that commit.", "", LEFT_OUT,
           "", "# Open overrides", "",
           "Each names a rule that may no longer hold. Until it is settled, that rule is in doubt.", ""]
    open_rows = [(q, row) for q, row in rows if row["state"] == "open"]
    if not open_rows:
        out += ["No open rows in the tracked queue.", ""]
    for q, row in open_rows:
        out += ["    " + line for line in queue.row_lines(diary, by_id, q, row)] + [""]
    if still:
        out += ["# Dismissed as no override, about rules still in force", ""]
        for q, row in still:
            out += ["    " + line for line in queue.row_lines(diary, by_id, q, row)]
            out += [f"      dismissed because: {row['reason']}", ""]
    for heading, kinds in SECTIONS:
        mine = [r for k in kinds for r in render.newest_first(r for r in live if r.kind == k)]
        out += [f"# {heading}", ""]
        if heading == "State" and not mine:
            out += ["No state record is tracked at this commit (in Hybrid it is local).", ""]
        for r in mine:
            facts = [r.kind, r.meta.get("date"), r.meta.get("level"), r.meta.get("status")]
            proposed = r.meta.get("proposed_status")
            if proposed:
                facts.append(f"proposed: {proposed['to']}, {proposed['date']}")
            rel = os.path.relpath(r.path, os.path.dirname(diary.path)).replace(os.sep, "/")
            out += [f"**{r.id}** ({'; '.join(f for f in facts if f)}; `{rel}`)", "", r.body, ""]
    return "\n".join(out).rstrip("\n") + "\n"
