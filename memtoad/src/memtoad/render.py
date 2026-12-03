"""`memtoad render` (design §4.4): the three views, rendered from the records.

Deterministic: sorted, no clocks. All or nothing: one conflict and nothing is written. A file the renderer didn't
produce is never overwritten, and an edited one only when the owner names it with `--take`.
"""

from __future__ import annotations

import difflib
import os
from dataclasses import dataclass, field

from memtoad import check, fmt, gitscope, model, v2

MANIFEST = ".render-manifest.json"
VIEW_TITLES = {"architectural_decisions": "Architectural Decisions", "lessons_learned": "Lessons Learned"}
VIEW_KIND = {"architectural_decisions": "decision", "lessons_learned": "lesson"}


@dataclass
class Output:
    key: str        # the path relative to the project, as --take and the manifest name it
    path: str
    scope: str      # "tracked" or "local": which manifest lists it
    text: str       # the fresh render


@dataclass
class Conflict:
    key: str
    reason: str     # "edited", "unmanaged" or "symlink"
    detail: str
    choices: tuple = ("abort",)
    diff: str = ""


@dataclass
class Result:
    errors: list = field(default_factory=list)
    conflicts: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    written: list = field(default_factory=list)
    scope_note: str = ""


# ------------------------------------------------------------------------------------------------ text

def _lf(text: str) -> str:
    return text.replace("\r\n", "\n")


def _first_heading(body: str):
    m = v2.HEADING.match(body.split("\n", 1)[0])
    return m.group(2) if m else None


def title(record) -> str:
    """The Index line's or the heading's title without its date parenthetical, else the id."""
    for text in (record.meta.get("index"), _first_heading(record.body)):
        if isinstance(text, str) and v2.clean_heading(text):
            return v2.clean_heading(text)
    return record.id


def _index_text(record) -> str:
    index = record.meta.get("index")
    if isinstance(index, str) and index.strip():
        return index
    date = record.meta.get("date")
    return title(record) + (f" ({date})" if date else "")


def _paragraph(body: str) -> str:
    """The first paragraph that isn't a heading."""
    lines = []
    for line in _lf(body).split("\n"):
        if line.strip() and not v2.HEADING.match(line):
            lines.append(line)
        elif lines:
            break
    return "\n".join(lines)


def newest_first(records) -> list:
    """Newest first, undated last (as in 2.0), then by id."""
    ordered = sorted(records, key=lambda r: r.id)
    return sorted(ordered, key=lambda r: r.meta.get("date") or "", reverse=True)


def _link(record, out_path: str, text: str) -> str:
    rel = os.path.relpath(record.path, os.path.dirname(out_path)).replace(os.sep, "/")
    return "[" + text.replace("[", "\\[").replace("]", "\\]") + f"]({rel})"


class _Writer:
    def __init__(self):
        self.lines = []

    def add(self, *lines):
        self.lines.extend(lines)

    def block(self, text):
        self.add(_lf(text).rstrip("\n"), "")

    def text(self) -> str:
        return "\n".join(self.lines).rstrip("\n") + "\n"


# ------------------------------------------------------------------------------------------------ the outputs

def _superseded_by(records) -> dict:
    found = {}
    for r in sorted(records, key=lambda r: r.id):
        for target in model.field_value(r.meta, "supersedes") or []:
            found.setdefault(target, []).append(r)
    return found


def in_force(records) -> list:
    gone = _superseded_by(records)
    return [r for r in records if not r.meta.get("retired") and r.id not in gone]


def _gone_lines(w, records, gone, path):
    for r in newest_first(records):
        retired = r.meta.get("retired")
        if r.id in gone:
            why = "superseded by " + ", ".join(_link(s, path, s.id) for s in gone[r.id])
        else:
            why = f"retired {retired['date']}: {retired['reason']}"
        w.add(f"- {title(r)} — {why}")


def _carried(w, records, stem):
    mine = [r for r in records if r.kind == "carried" and not r.meta.get("retired") and _carried_view(r) == stem]
    if mine:
        w.add("", "# Carried over from 2.0, not yet sorted", "")
        for r in sorted(mine, key=lambda r: r.id):
            w.block(r.body)


def _carried_view(record) -> str:
    """Each carried record appears once, in the view of the 2.0 file it came from."""
    stem = os.path.splitext(os.path.basename(str(record.meta.get("source"))))[0]
    return stem if stem in VIEW_TITLES or stem == v2.SESSION_CONTEXT else "architectural_decisions"


def _entries_view(records, stem, path, root_name):
    w = _Writer()
    w.add(f"# {VIEW_TITLES[stem]}", "", f"Generated from `diary/{root_name}/`; edit the records.")
    mine = [r for r in records if r.kind == VIEW_KIND[stem]]
    gone = _superseded_by(records)
    live = [r for r in in_force(records) if r.kind == VIEW_KIND[stem]]
    live_ids = {r.id for r in live}
    principles = [r for r in live if r.meta.get("level") == "principle"]
    details = [r for r in live if r.meta.get("level") != "principle"]
    if principles:
        w.add("", "# Principles in force", "")
        for r in newest_first(principles):
            w.block(r.body if _first_heading(r.body) else f"## {title(r)}\n\n{r.body}")
    if details:
        w.add("", "# Index of the other entries in force", "")
        for r in newest_first(details):
            revisit = r.meta.get("revisit")
            w.add(f"- {_link(r, path, _index_text(r))}" + (f" (revisit {revisit})" if revisit else ""))
    dead = [r for r in mine if r.id not in live_ids]
    if dead:
        w.add("", "# No longer in force", "", "Superseded or retired: history and what did not work, never current rules.",
              "")
        _gone_lines(w, dead, gone, path)
    _carried(w, records, stem)
    return w


def goal_text(record) -> str:
    return " ".join(_paragraph(record.body).split()) or title(record)


def _goals(w, records, path):
    live = in_force(records)
    for r in newest_first([r for r in live if r.kind == "purpose"]):
        w.add("", "# Purpose", "")
        w.block(r.body)
    objectives = [r for r in live if r.kind == "objective"]
    if objectives:
        w.add("", "# Objectives", "")
        for r in newest_first(objectives):
            proposed = r.meta.get("proposed_status")
            w.add(f"- **{r.meta.get('status')}** — {_link(r, path, goal_text(r))}"
                   + (f" (proposed: {proposed['to']}, {proposed['date']})" if proposed else ""))
    others = [r for r in live if r.kind == "non-goal"]
    if others:
        w.add("", "# Non-goals", "")
        for r in newest_first(others):
            revisit = r.meta.get("revisit")
            w.add(f"- {_link(r, path, goal_text(r))}" + (f" (revisit {revisit})" if revisit else ""))


def _session_view(records, path, mode):
    w = _Writer()
    source = {"shared": "`diary/records/`", "hybrid": "`diary/local/` and `diary/records/`"}.get(mode, "`diary/local/`")
    w.add("# Session Context", "", f"Generated from {source}; edit the records.")
    _goals(w, records, path)
    live_ids = {r.id for r in in_force(records)}
    dead = [r for r in records if r.kind in model.KIND_DIRS["goals"] and r.id not in live_ids]
    if dead:
        w.add("", "# Goals no longer in force", "")
        _gone_lines(w, dead, _superseded_by(records), path)
    w.add("", "# State", "")
    states = [r for r in records if r.kind == "state"]
    if states:
        for r in states:
            w.block(r.body)
    else:
        w.add("No state record yet.")
    _carried(w, records, v2.SESSION_CONTEXT)
    return w


def _views(diary):
    """(stem, path, scope) of each view this mode has."""
    roots = {r.scope for r in diary.roots}
    entries_scope = "local" if diary.mode == "private" else "tracked"
    session_scope = "tracked" if diary.mode == "shared" else "local"
    if entries_scope in roots:
        for stem in VIEW_TITLES:
            yield stem, os.path.join(diary.path, stem + ".md"), entries_scope
    if session_scope in roots:  # a fresh Hybrid clone has no local/ yet (noted in run)
        base = diary.path if session_scope == "tracked" else os.path.join(diary.path, "local")
        yield v2.SESSION_CONTEXT, os.path.join(base, v2.SESSION_CONTEXT + ".md"), session_scope


def _visible(diary, scope) -> list:
    """Tracked outputs read only tracked records (§4.11); local ones may read both."""
    return [r for r in diary.records if scope == "local" or r.root.scope == "tracked"]


def _outputs(diary, project) -> list:
    outputs = []
    for stem, path, scope in _views(diary):
        records = _visible(diary, scope)
        if stem == v2.SESSION_CONTEXT:
            w = _session_view(records, path, diary.mode)
        else:
            w = _entries_view(records, stem, path, "records" if scope == "tracked" else "local")
        key = os.path.relpath(path, project).replace(os.sep, "/")
        outputs.append(Output(key, path, scope, w.text()))
    return outputs


# ------------------------------------------------------------------------------------------------ files and manifests

def _read(path: str) -> str:
    with open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


def _hash(text: str) -> str:
    return fmt.text_hash(_lf(text))


def _parse_manifest(text: str) -> dict:
    data = fmt.loads(text)
    outputs = data.get("outputs") if isinstance(data, dict) and set(data) == {"outputs"} else None
    if not isinstance(outputs, dict) or not all(isinstance(h, str) and model.HASH_RE.match(h) for h in outputs.values()):
        raise fmt.FormatError('a render manifest is {"outputs": {path: sha256 hash}}')
    return outputs


def _load_manifest(path: str) -> dict:
    if not os.path.isfile(path):
        return {}
    with open(path, "rb") as fh:
        return _parse_manifest(fmt.decode(fh.read()))


def _uncommittable(diary, outputs, top) -> list:
    """Errors for local files git would commit. check sees only files that exist; these may be about to."""
    paths = [o.path for o in outputs if o.scope == "local"]
    paths += [os.path.join(diary.path, r.name, MANIFEST) for r in diary.roots if r.scope == "local"]
    rels = [gitscope.relative(p, top) for p in paths]
    hidden = gitscope.ignored(rels, top)
    return [f"{rel}: this file would hold local text, and git doesn't ignore it, so it would be committed"
            for rel in sorted(set(rels) - hidden)]


def _conflict(output, current, known) -> Conflict:
    if known is None:
        return Conflict(output.key, "unmanaged", "the renderer didn't produce this file, so it is never overwritten; "
                        "move it away first")
    diff = "".join(difflib.unified_diff(
        _lf(current).splitlines(keepends=True), output.text.splitlines(keepends=True),
        f"{output.key} (as it is)", f"{output.key} (fresh render)"))
    return Conflict(output.key, "edited", "edited since the last render. To keep the edit, put it in the record",
                    ("take", "abort"), diff)


def run(diary_path: str, take=(), write: bool = True, use_git: bool = True) -> Result:
    result = Result()
    if not use_git:
        try:
            top = gitscope.toplevel(diary_path) if os.path.isdir(diary_path) else ""
            rel = gitscope.relative(os.path.join(diary_path, "memtoad-probe"), top) if top else ""
            if top and rel not in gitscope.ignored([rel], top):
                result.errors.append("--no-git is only for a scratch tree, and git doesn't ignore this directory: "
                                     "without git the mode would be guessed")
        except gitscope.GitError as exc:
            result.errors.append(str(exc))
        if result.errors:
            return result
    report = check.run(diary_path, use_git=use_git)
    diary = report.diary
    result.scope_note = report.scope_note
    if report.errors:
        result.errors = [f"{p.path}: {p.message}" for p in report.errors]
        return result
    project = os.path.dirname(os.path.abspath(diary_path))
    if diary.mode == "hybrid" and "local" not in {r.scope for r in diary.roots}:
        result.notes.append("no local/ yet, as in a fresh clone: no session view")
    diary.path = os.path.abspath(diary_path)
    try:
        top = gitscope.toplevel(diary.path) if use_git else ""
        manifests = {}
        for root in diary.roots:
            path = os.path.join(diary.path, root.name, MANIFEST)
            try:
                manifests[root.scope] = _load_manifest(path)
            except fmt.FormatError as exc:
                result.errors.append(f"{path}: {exc}; restore it, or delete it along with the views it lists")
        outputs = _outputs(diary, project) if not result.errors else []
        if top:
            result.errors.extend(_uncommittable(diary, outputs, top))
    except gitscope.GitError as exc:
        result.errors.append(str(exc))
        return result
    unknown = sorted(set(take) - {o.key for o in outputs})
    if unknown and not result.errors:
        result.errors.append(f"--take names no output of this render: {', '.join(unknown)}; outputs are "
                             + ", ".join(o.key for o in outputs))
    if result.errors:
        return result

    pending = []
    for output in outputs:
        known = manifests[output.scope].get(output.key)
        if os.path.islink(output.path):
            result.conflicts.append(Conflict(output.key, "symlink", "a view can't be a symbolic link"))
            continue
        current = _read(output.path) if os.path.exists(output.path) else None
        if current is not None and _lf(current) == output.text:
            continue  # already the fresh render: accepted, and the manifest records it below
        if current is not None and _hash(current) != known and not (known and output.key in take):
            result.conflicts.append(_conflict(output, current, known))
            continue
        pending.append(output)
    if result.conflicts:
        return result

    result.written = [o.key for o in pending]
    if not write:
        return result
    for output in pending:
        fmt.write_text(output.path, output.text)
    for root in diary.roots:
        mine = {o.key: _hash(o.text) for o in outputs if o.scope == root.scope}
        merged = dict(manifests[root.scope], **mine)
        path = os.path.join(diary.path, root.name, MANIFEST)
        fresh = fmt.dumps({"outputs": merged}) + "\n"
        if merged and (not os.path.isfile(path) or _read(path) != fresh):
            fmt.write_text(path, fresh)
    return result
