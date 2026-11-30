"""`memtoad render` (design §4.4): the views and the status block, rendered from the records.

Deterministic: sorted, no clocks. All or nothing: one conflict and nothing is written. A file the renderer didn't
produce is never overwritten, and an edited one only when the owner names it with `--take`.
"""

from __future__ import annotations

import difflib
import os
import re
from dataclasses import dataclass, field

from memtoad import check, fmt, gitscope, layout, model, v2

MANIFEST = ".render-manifest.json"
START, END = "<!-- memtoad:status:start -->", "<!-- memtoad:status:end -->"
STATUS_FILES = ("CLAUDE.md", "AGENTS.md")
VIEW_TITLES = {"architectural_decisions": "Architectural Decisions", "lessons_learned": "Lessons Learned"}
VIEW_KIND = {"architectural_decisions": "decision", "lessons_learned": "lesson"}
GOAL_KINDS = ("purpose", "objective", "non-goal")

_ID = r"[a-z0-9][a-z0-9._-]*"
_OPEN = re.compile(rf"^<!-- rec:({_ID}) -->$")
_INLINE = re.compile(rf"^(.*\S) <!-- rec:({_ID}) -->$")


@dataclass
class Output:
    key: str        # the path relative to the project, as --take and the manifest name it
    path: str       # where the file really is, with symlinks resolved for a status file
    scope: str      # "tracked" or "local": which manifest lists it
    text: str       # the fresh render: a whole view, or a status block's inside
    status: bool = False
    blocks: dict = field(default_factory=dict)  # the text of each block, by record id


@dataclass
class Conflict:
    key: str
    reason: str     # "edited", "unmanaged", "symlink" or "malformed"
    detail: str
    choices: tuple = ("abort",)
    record: str = None  # the one record an edit traces to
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


def current_state(body: str) -> str:
    """The first paragraph under `## Current State`, or nothing."""
    inside, rest = False, []
    for line in _lf(body).split("\n"):
        m = v2.HEADING.match(line)
        if m and len(m.group(1)) <= 2:
            if inside:
                break
            inside = m.group(2).strip() == "Current State"
        elif inside:
            rest.append(line)
    return _paragraph("\n".join(rest))


def newest_first(records) -> list:
    """Newest first, undated last (as in 2.0), then by id."""
    ordered = sorted(records, key=lambda r: r.id)
    return sorted(ordered, key=lambda r: r.meta.get("date") or "", reverse=True)


def _link(record, out_path: str, text: str) -> str:
    rel = os.path.relpath(record.path, os.path.dirname(out_path)).replace(os.sep, "/")
    return "[" + text.replace("[", "\\[").replace("]", "\\]") + f"]({rel})"


class _Writer:
    """Collects lines, and the text of each record's block."""

    def __init__(self):
        self.lines, self.blocks = [], {}

    def add(self, *lines):
        self.lines.extend(lines)

    def block(self, rec_id, text):
        self.blocks[rec_id] = _lf(text).rstrip("\n")
        self.add(f"<!-- rec:{rec_id} -->", self.blocks[rec_id], f"<!-- /rec:{rec_id} -->", "")

    def item(self, rec_id, text):
        self.blocks[rec_id] = text
        self.add(f"{text} <!-- rec:{rec_id} -->")

    def text(self) -> str:
        return "\n".join(self.lines).rstrip("\n") + "\n"


def parse_blocks(text: str):
    """(frame, {id: text}, [ids]) of a rendered text, or None when its markers don't pair up."""
    frame, blocks, order, current, inner = [], {}, [], None, []
    for line in _lf(text).split("\n"):
        if current is not None:
            if line == f"<!-- /rec:{current} -->":
                blocks[current] = "\n".join(inner)
                frame.append(f"\0{current}")
                current = None
            else:
                inner.append(line)
            continue
        opened, inline = _OPEN.match(line), _INLINE.match(line)
        rec_id = opened.group(1) if opened else inline.group(2) if inline else None
        if rec_id is None:
            frame.append(line)
            continue
        if rec_id in blocks:
            return None
        order.append(rec_id)
        if opened:
            current, inner = rec_id, []
        else:
            blocks[rec_id] = inline.group(1)
            frame.append(f"\0{rec_id}")
    return None if current is not None else ("\n".join(frame), blocks, order)


# ------------------------------------------------------------------------------------------------ the outputs

def _superseded_by(records) -> dict:
    found = {}
    for r in sorted(records, key=lambda r: r.id):
        for target in model.field_value(r.meta, "supersedes") or []:
            found.setdefault(target, []).append(r)
    return found


def _in_force(records) -> list:
    gone = _superseded_by(records)
    return [r for r in records if not r.meta.get("retired") and r.id not in gone]


def _gone_lines(w, records, gone, path):
    for r in newest_first(records):
        retired = r.meta.get("retired")
        if r.id in gone:
            why = "superseded by " + ", ".join(_link(s, path, s.id) for s in gone[r.id])
        else:
            why = f"retired {retired['date']}: {retired['reason']}"
        w.item(r.id, f"- {title(r)} — {why}")


def _carried(w, records, stem):
    mine = [r for r in records if r.kind == "carried" and not r.meta.get("retired") and _carried_view(r) == stem]
    if mine:
        w.add("", "# Carried over from 2.0, not yet sorted", "")
        for r in sorted(mine, key=lambda r: r.id):
            w.block(r.id, r.body)


def _carried_view(record) -> str:
    """Each carried record appears once, in the view of the 2.0 file it came from."""
    stem = os.path.splitext(os.path.basename(str(record.meta.get("source"))))[0]
    return stem if stem in VIEW_TITLES or stem == v2.SESSION_CONTEXT else "architectural_decisions"


def _entries_view(records, stem, path, root_name):
    w = _Writer()
    w.add(f"# {VIEW_TITLES[stem]}", "", f"Generated from `diary/{root_name}/`; edit the records.")
    mine = [r for r in records if r.kind == VIEW_KIND[stem]]
    gone = _superseded_by(records)
    live = [r for r in _in_force(records) if r.kind == VIEW_KIND[stem]]
    live_ids = {r.id for r in live}
    principles = [r for r in live if r.meta.get("level") == "principle"]
    details = [r for r in live if r.meta.get("level") != "principle"]
    if principles:
        w.add("", "# Principles in force", "")
        for r in newest_first(principles):
            w.block(r.id, r.body if _first_heading(r.body) else f"## {title(r)}\n\n{r.body}")
    if details:
        w.add("", "# Index of the other entries in force", "")
        for r in newest_first(details):
            revisit = r.meta.get("revisit")
            w.item(r.id, f"- {_link(r, path, _index_text(r))}" + (f" (revisit {revisit})" if revisit else ""))
    dead = [r for r in mine if r.id not in live_ids]
    if dead:
        w.add("", "# No longer in force", "", "Superseded or retired: history and what did not work, never current rules.",
              "")
        _gone_lines(w, dead, gone, path)
    _carried(w, records, stem)
    return w


def _goal_text(record) -> str:
    return " ".join(_paragraph(record.body).split()) or title(record)


def _goals(w, records, path, kinds, heading):
    live = [r for r in _in_force(records) if r.kind in kinds]
    for r in newest_first([r for r in live if r.kind == "purpose"]):
        w.add("", heading("Purpose"), "")
        w.block(r.id, r.body)
    objectives = [r for r in live if r.kind == "objective"]
    if objectives:
        w.add("", heading("Objectives"), "")
        for r in newest_first(objectives):
            proposed = r.meta.get("proposed_status")
            w.item(r.id, f"- **{r.meta.get('status')}** — {_link(r, path, _goal_text(r))}"
                   + (f" (proposed: {proposed['to']}, {proposed['date']})" if proposed else ""))
    others = [r for r in live if r.kind == "non-goal"]
    if others:
        w.add("", heading("Non-goals"), "")
        for r in newest_first(others):
            revisit = r.meta.get("revisit")
            w.item(r.id, f"- {_link(r, path, _goal_text(r))}" + (f" (revisit {revisit})" if revisit else ""))


def _session_view(records, path, mode):
    w = _Writer()
    source = {"shared": "`diary/records/`", "hybrid": "`diary/local/` and `diary/records/`"}.get(mode, "`diary/local/`")
    w.add("# Session Context", "", f"Generated from {source}; edit the records.")
    _goals(w, records, path, GOAL_KINDS, lambda t: f"# {t}")
    live_ids = {r.id for r in _in_force(records)}
    dead = [r for r in records if r.kind in GOAL_KINDS and r.id not in live_ids]
    if dead:
        w.add("", "# Goals no longer in force", "")
        _gone_lines(w, dead, _superseded_by(records), path)
    w.add("", "# State", "")
    states = [r for r in records if r.kind == "state"]
    if states:
        for r in states:
            w.block(r.id, r.body)
    else:
        w.add("No state record yet.")
    _carried(w, records, v2.SESSION_CONTEXT)
    return w


def _status_block(records, path, with_state):
    w = _Writer()
    w.add("*Generated from the diary's records by memtoad; edit the records.*")
    _goals(w, records, path, ("purpose", "objective"), lambda t: f"**{t}**")
    if with_state:
        for r in (r for r in records if r.kind == "state"):
            paragraph = current_state(r.body)
            if paragraph:
                w.add("", "**Current state**", "")
                w.block(r.id, paragraph)
    return w


def _views(diary, project):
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


def _outputs(diary, project, result, top, use_git) -> list:
    outputs = []
    for stem, path, scope in _views(diary, project):
        records = _visible(diary, scope)
        if stem == v2.SESSION_CONTEXT:
            w = _session_view(records, path, diary.mode)
        else:
            w = _entries_view(records, stem, path, "records" if scope == "tracked" else "local")
        key = os.path.relpath(path, project).replace(os.sep, "/")
        outputs.append(Output(key, path, scope, w.text(), blocks=w.blocks))
    if not use_git:
        result.notes.append("the status block is skipped for a scratch tree: the project files beside it aren't its own")
        return outputs

    scope = "local" if diary.mode == "private" else "tracked"
    if scope not in {r.scope for r in diary.roots}:
        return outputs
    seen = set()
    for name in STATUS_FILES:
        path = os.path.join(project, name)
        real = os.path.realpath(path)
        if not os.path.isfile(real) or real in seen:
            continue
        seen.add(real)
        if not real.startswith(os.path.realpath(project) + os.sep):
            result.notes.append(f"{name}: a link out of the project, so its status block isn't written")
            continue
        if _status_span(_read(real)) == "none":
            result.notes.append(f"{name}: no memtoad status sentinels, so no status block (bootstrap adds them)")
            continue
        if scope == "local":
            if top:
                rel = gitscope.relative(real, top)
                if rel not in gitscope.ignored([rel], top):
                    result.notes.append(f"{name}: the status block would hold local text, and git doesn't ignore "
                                        f"{rel}, so it isn't written")
                    continue
            else:
                result.notes.append(f"{name}: written without checking that git ignores it: not in a git repository")
        w = _status_block(_visible(diary, scope), path, with_state=diary.mode != "hybrid")
        if START in w.text() or END in w.text():
            result.errors.append(f"{name}: a record's text holds a memtoad status sentinel, which would corrupt the file")
            continue
        outputs.append(Output(name, real, scope, w.text(), status=True, blocks=w.blocks))
    return outputs


# ------------------------------------------------------------------------------------------------ files and manifests

def _read(path: str) -> str:
    with open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


def _status_span(text: str):
    """(start, end) offsets of the text between the sentinels; "none" without any; "malformed" otherwise. A sentinel
    is a whole line outside a fenced block."""
    found, pos, in_fence = [], 0, False
    for line in text.splitlines(keepends=True):
        bare = line.rstrip("\r\n")
        if v2.FENCE.match(line):
            in_fence = not in_fence
        elif not in_fence and bare in (START, END):
            found.append((bare, pos, pos + len(line)))
        pos += len(line)
    if not found:
        return "none"
    if [f[0] for f in found] != [START, END]:
        return "malformed"
    return found[0][2], found[1][1]


def _hash(text: str) -> str:
    return fmt.text_hash(_lf(text))


def _entry(output) -> dict:
    parsed = parse_blocks(output.text)
    entry = {"hash": _hash(output.text), "frame": None, "blocks": None}
    # Text that holds markers of its own doesn't parse back to what was rendered; its view then stores no blocks.
    if parsed and parsed[1] == output.blocks:
        entry["frame"] = _hash(parsed[0])
        entry["blocks"] = {rec_id: _hash(text) for rec_id, text in parsed[1].items()}
    return entry


def _parse_manifest(text: str) -> dict:
    data = fmt.loads(text)
    outputs = data.get("outputs") if isinstance(data, dict) and set(data) == {"outputs"} else None
    if not isinstance(outputs, dict):
        raise fmt.FormatError('a render manifest is {"outputs": {...}}')
    for key, entry in outputs.items():
        blocks = entry.get("blocks") if isinstance(entry, dict) else None
        if not (isinstance(entry, dict) and set(entry) == {"hash", "frame", "blocks"}
                and isinstance(entry["hash"], str) and model.HASH_RE.match(entry["hash"])
                and (blocks is None or isinstance(blocks, dict))):
            raise fmt.FormatError(f"the entry for {key} isn't one render wrote")
    return outputs


def _load_manifest(path: str) -> dict:
    if not os.path.isfile(path):
        return {}
    with open(path, "rb") as fh:
        return _parse_manifest(fmt.decode(fh.read()))


def _committed_manifest(path: str, top: str) -> dict:
    data = gitscope.show(gitscope.relative(path, top), top)
    try:
        return _parse_manifest(fmt.decode(data)) if data is not None else {}
    except fmt.FormatError:
        return {}


def _edit_is_in_the_records(output, current, entry) -> bool:
    """Every block is either as last rendered or as freshly rendered, and nothing else changed: an edit that was kept
    in its record, possibly while other records changed. Overwriting then loses nothing."""
    parsed = parse_blocks(current)
    if not parsed or entry["blocks"] is None or _hash(parsed[0]) != entry["frame"]:
        return False
    return all(_hash(text) == entry["blocks"].get(i) or text == output.blocks.get(i) for i, text in parsed[1].items())


def _uncommittable(diary, outputs, top) -> list:
    """Errors for local files git would commit. check sees only files that exist; these may be about to."""
    paths = [o.path for o in outputs if o.scope == "local"]
    paths += [os.path.join(diary.path, r.name, MANIFEST) for r in diary.roots if r.scope == "local"]
    rels = [gitscope.relative(p, top) for p in paths]
    hidden = gitscope.ignored(rels, top)
    return [f"{rel}: this file would hold local text, and git doesn't ignore it, so it would be committed"
            for rel in sorted(set(rels) - hidden)]


def _conflict(output, current, entry) -> Conflict:
    if entry is None:
        return Conflict(output.key, "unmanaged", "the renderer didn't produce this text, so it is never overwritten; "
                        "move it away first", ("abort",))
    diff = "".join(difflib.unified_diff(
        _lf(current).splitlines(keepends=True), output.text.splitlines(keepends=True),
        f"{output.key} (as it is)", f"{output.key} (fresh render)"))
    record = None
    parsed = parse_blocks(current)
    if parsed and entry["blocks"] is not None and _hash(parsed[0]) == entry["frame"]:
        changed = [i for i in parsed[2] if _hash(parsed[1][i]) != entry["blocks"].get(i)]
        if len(changed) == 1:
            record = changed[0]
    detail = (f"edited since the last render, inside the entry of {record}" if record else
              "edited since the last render, outside any one entry")
    return Conflict(output.key, "edited", detail, ("take", "keep", "abort") if record else ("take", "abort"), record, diff)


def run(diary_path: str, take=(), write: bool = True, use_git: bool = True) -> Result:
    result = Result()
    if not use_git:
        try:
            top = gitscope.toplevel(diary_path) if os.path.isdir(diary_path) else ""
            rel = gitscope.relative(os.path.join(diary_path, ".probe"), top) if top else ""
            if top and rel not in gitscope.ignored([rel], top):
                result.errors.append("--no-git is only for a scratch tree, and git doesn't ignore this directory: "
                                     "without git the mode would be guessed")
        except gitscope.GitError as exc:
            result.errors.append(str(exc))
        if result.errors:
            return result
    report = check.run(diary_path, write=False, use_git=use_git)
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
        manifests, committed = {}, {}
        for root in diary.roots:
            path = os.path.join(diary.path, root.name, MANIFEST)
            try:
                manifests[root.scope] = _load_manifest(path)
            except fmt.FormatError as exc:
                result.errors.append(f"{path}: {exc}; restore it, or delete it along with the views it lists")
                continue
            committed[root.scope] = _committed_manifest(path, top) if top and root.scope == "tracked" else {}
        outputs = _outputs(diary, project, result, top, use_git) if not result.errors else []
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
        entry = manifests[output.scope].get(output.key) or committed[output.scope].get(output.key)
        if not output.status and os.path.islink(output.path):
            result.conflicts.append(Conflict(output.key, "symlink", "a view can't be a symbolic link"))
            continue
        whole = _read(output.path) if os.path.exists(output.path) else None
        current = whole
        if output.status:
            span = _status_span(whole)
            if span == "malformed":
                result.conflicts.append(Conflict(output.key, "malformed", "the status sentinels aren't one start line "
                                                 "followed by one end line"))
                continue
            current = whole[span[0]:span[1]]
        if current is not None and _lf(current) == output.text:
            continue  # already the fresh render: accepted, and the manifest records it below
        blank = current is None or (output.status and not current.strip())
        known = {e["hash"] for e in (manifests[output.scope].get(output.key),
                                     committed[output.scope].get(output.key)) if e}
        taken = output.key in take and entry is not None
        kept = not blank and entry is not None and _edit_is_in_the_records(output, current, entry)
        if not blank and _hash(current) not in known and not taken and not kept:
            result.conflicts.append(_conflict(output, current, entry))
            continue
        text = output.text
        if output.status:
            text = whole[:span[0]] + output.text + whole[span[1]:]
        pending.append((output, text))
    if result.conflicts:
        return result

    result.written = [o.key for o, _text in pending]
    if not write:
        return result
    for output, text in pending:
        fmt.write_text(output.path, text)
    for root in diary.roots:
        mine = {o.key: _entry(o) for o in outputs if o.scope == root.scope}
        merged = dict(manifests[root.scope], **mine)
        path = os.path.join(diary.path, root.name, MANIFEST)
        fresh = fmt.dumps({"outputs": merged}) + "\n"
        if merged and (not os.path.isfile(path) or _read(path) != fresh):
            fmt.write_text(path, fresh)
    return result
