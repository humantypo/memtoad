"""`memtoad migrate`: build step 2, the lossless export and the coverage check (design §4.8 steps 1 and 3).

Reads a 2.0 diary (and, for a store-backed install, the JSONL file from `memstore export`) and writes a 3.0 records
tree into an empty scratch directory. It never writes into the diary: `--apply` comes with build step 3, which converts
2.0 labels into front matter. Until then a migrated tree would show labelled entries as in force.

Every non-blank line of every 2.0 diary file is claimed exactly once, in one of three categories:

- (a) carried verbatim into a named record;
- (b) converted: an Index line or digest into a record field, a `Last updated` line into the state record's date, or
  pure structure (a file title, a `---` separator, a region marker or header);
- (c) unmapped, and then kept verbatim in a `carried` record for its file, with that file's scope.

A separate verification pass then re-reads the 2.0 files, the export and the written tree, and checks each claim by
position. The report holds line numbers and targets, never line text.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from dataclasses import dataclass, field

from memtoad import check, fmt, layout, model, v2

DECISION_FILES = ("architectural_decisions", "lessons_learned")
STATE_SECTIONS = ("Arc", "Current State", "Most Recent Sessions")
FILE_TITLES = {"architectural_decisions": "# Architectural Decisions", "lessons_learned": "# Lessons Learned"}
REGION_HEADERS = ("**Index**", "**Digests**", "**No longer in force**")  # prefixes that open a region section
# Only 2.0's own header lines (memstore's region_lines) are structure; a customised header is carried.
EXACT_HEADERS = ("**Index** (newest first; the digests below follow the same order)", "**Digests**",
                 "**No longer in force** (superseded or retired; kept for their reasons and for what did not work)")
LAST_UPDATED = re.compile(r"^\*Last updated: (.+)\*\s*$")
TRACKINGS = ("shared", "hybrid", "private")
REPORT_JSON = "migration-report.json"
REPORT_MD = "migration-report.md"


class MigrateError(Exception):
    """Migration can't start, for example because of a bad argument."""


@dataclass
class Claim:
    category: str  # "a", "b" or "c"
    target: str    # a record id, or "structure"
    detail: str    # what the line became: "body", "index", "digest", "date", or the kind of structure
    offset: int = -1  # for (a) and (c): the line's position in the target record's body


@dataclass
class Source:
    stem: str
    path: str
    rel: str      # the path as recorded in carried records: diary/<file>
    scope: str    # "tracked" or "local"
    lines: list = field(default_factory=list)
    claims: dict = field(default_factory=dict)  # line index -> Claim


@dataclass
class Built:
    id: str
    meta: dict
    body: str
    scope: str
    subdir: str  # "decisions", "lessons", "carried", or "" for state.md

    @property
    def kind_is_state(self) -> bool:
        return self.meta.get("kind") == "state"


@dataclass
class Result:
    mode: str = ""
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    sources: list = field(default_factory=list)
    records: list = field(default_factory=list)
    export_used: int = 0
    export_skipped: dict = field(default_factory=dict)  # source name -> rows not migrated
    not_migrated: list = field(default_factory=list)
    state_date_from: str = ""
    written: bool = False
    toplevel: str = ""  # the git repository the diary is in, when it is in one

    def error(self, message):
        self.errors.append(message)

    def warning(self, message):
        self.warnings.append(message)


# ------------------------------------------------------------------------------------------------ claims

def _claim(result, source, index, category, target, detail, offset=-1):
    if index in source.claims:
        result.error(f"{source.rel}:{index + 1}: claimed twice (a migrator bug)")
        return
    source.claims[index] = Claim(category, target, detail, offset)


def _unclaimed_to_carried(result, source, built):
    """The fallback claimer: every unclaimed non-blank line goes, verbatim, into the file's carried record."""
    loose = [i for i, line in enumerate(source.lines) if line.strip() and i not in source.claims]
    if not loose:
        return
    runs, run = [], [loose[0]]
    for i in loose[1:]:
        between = source.lines[run[-1] + 1:i]
        if all(not l.strip() for l in between):
            run.append(i)
        else:
            runs.append(run)
            run = [i]
    runs.append(run)
    body_lines = []
    for n, r in enumerate(runs):
        if n:
            body_lines.append("")
        for i in range(r[0], r[-1] + 1):
            if source.lines[i].strip():
                _claim(result, source, i, "c", source.stem, "carried", len(body_lines))
            body_lines.append(source.lines[i])
    meta = {"id": source.stem, "kind": "carried", "date": built["date"], "source": source.rel}
    built["records"].append(Built(source.stem, meta, "\n".join(body_lines) + "\n", source.scope, "carried"))


# ------------------------------------------------------------------------------------------------ inputs

def _git(args, cwd):
    try:
        return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    except OSError:
        return None


def git_toplevel(diary):
    top = _git(["rev-parse", "--show-toplevel"], diary)
    return top.stdout.strip() if top is not None and top.returncode == 0 else ""


def git_scopes(diary, stems, toplevel):
    """{stem: scope} as git sees it: a file git ignores is local."""
    scopes = {}
    for stem in stems:
        path = os.path.join(os.path.abspath(diary), stem + ".md")
        res = _git(["check-ignore", "-q", path], toplevel)
        scopes[stem] = "local" if res is not None and res.returncode == 0 else "tracked"
    return scopes


def _scopes(result, diary, stems, tracking):
    """{stem: scope}. Inside a git repository git decides, and a --tracking that disagrees stops the migration;
    --tracking is used only outside one. Only the three 2.0 modes are supported."""
    if tracking and tracking not in TRACKINGS:
        raise MigrateError(f"--tracking must be one of {', '.join(TRACKINGS)}")
    toplevel = git_toplevel(diary)
    if toplevel:
        scopes = git_scopes(diary, stems, toplevel)
        if tracking and _mode_of(scopes) != tracking:
            raise MigrateError(f"--tracking {tracking} disagrees with git, which says "
                               + (_mode_of(scopes) or "an unsupported mix") + "; git decides inside a repository")
        return scopes, toplevel
    if not tracking:
        raise MigrateError("the diary isn't in a git repository, so its tracking can't be read; "
                           "pass --tracking shared|hybrid|private")
    ignored = {"shared": set(), "hybrid": {v2.SESSION_CONTEXT}, "private": set(stems)}[tracking]
    return {s: ("local" if s in ignored else "tracked") for s in stems}, ""


def _mode_of(scopes):
    ignored = {s for s, sc in scopes.items() if sc == "local"}
    if not ignored:
        return "shared"
    if ignored == set(scopes):
        return "private"
    if ignored == {v2.SESSION_CONTEXT}:
        return "hybrid"
    return ""


def _load_export(result, path):
    """{pointer id: (document, metadata)} for diary-entry rows; other rows are counted by source, not migrated."""
    entries = {}
    if not os.path.isfile(path):
        raise MigrateError(f"no export file at {path}")
    with open(path, "rb") as fh:
        data = fh.read()
    try:
        text = fmt.decode(data)
    except fmt.FormatError as exc:
        raise MigrateError(f"{path}: {exc}") from None
    for n, line in enumerate(text.split("\n"), 1):
        if not line.strip():
            continue
        try:
            row = fmt.loads(line)
        except fmt.FormatError as exc:
            result.error(f"export line {n}: {exc}")
            continue
        if not (isinstance(row, dict) and isinstance(row.get("id"), str) and isinstance(row.get("metadata"), dict)
                and isinstance(row.get("document"), str)):
            result.error(f"export line {n}: not an {{id, document, metadata}} row")
            continue
        meta = row["metadata"]
        if meta.get("kind") == "diary-entry" and row["id"].startswith("diary/"):
            if row["id"] in entries:
                result.error(f"export line {n}: {row['id']} appears twice")
            entries[row["id"]] = (row["document"], meta, n)
        else:
            name = row["id"].split("#", 1)[0].split("/", 1)[0] or "?"
            if row["id"].startswith("diary/"):
                name = f"diary ({meta.get('kind', '?')})"
            result.export_skipped[name] = result.export_skipped.get(name, 0) + 1
    return entries


# ------------------------------------------------------------------------------------------------ the decision files

def _migrate_entries_file(result, source, kind, export, used, built):
    stem = source.stem
    text = "\n".join(source.lines)
    try:
        parsed = v2.parse(text, v2.FILES[stem])
    except v2.V2Error as exc:
        result.error(f"{source.rel}: {exc}")
        return
    lines = source.lines

    for entry in parsed.entries:
        where = f"{source.rel}:{entry.start + 1}"
        if not entry.slug or not model.ID_RE.match(entry.slug):
            result.error(f"{where}: the heading gives no usable 2.0 slug ({entry.slug!r}); give it a kebab-case "
                         "slug before migrating")
            continue
        if not entry.date:
            result.warning(f"{where}: {entry.slug}: undated in 2.0, so its date is null (never invented)")
        n_text = len(entry.text.split("\n")) if entry.text else 0
        for k in range(n_text):
            if lines[entry.start + k].strip():
                _claim(result, source, entry.start + k, "a", entry.slug, "body", k)
        for i in range(entry.start + n_text, entry.end):
            if lines[i].strip() == "---":
                _claim(result, source, i, "b", "structure", "separator")
        pointer = f"diary/{stem}#{entry.slug}"
        if pointer in export:
            used.add(pointer)
            if export[pointer][0] != entry.text:
                result.warning(f"{where}: {entry.slug}: the store's copy differs from the file; the file's text is used")
        meta = {"id": entry.slug, "kind": kind, "date": entry.date or None, "level": "principle"}
        built["records"].append(Built(entry.slug, meta, entry.text, source.scope, model_subdir(kind)))

    if parsed.region:
        _migrate_region(result, source, kind, parsed.region, export, used, built)

    for i, line in enumerate(lines):
        if i in source.claims or not line.strip():
            continue
        if line == FILE_TITLES[stem] or line.strip() == "---":
            _claim(result, source, i, "b", "structure", "file title" if line.startswith("#") else "separator")


def model_subdir(kind):
    return {"decision": "decisions", "lesson": "lessons"}[kind]


def _migrate_region(result, source, kind, region, export, used, built):
    stem, lines = source.stem, source.lines
    a, b = region
    _claim(result, source, a, "b", "structure", "region marker")
    _claim(result, source, b, "b", "structure", "region marker")
    digests, index = [], []
    in_index = False
    for i in range(a + 1, b):
        line = lines[i]
        if line.startswith(REGION_HEADERS):
            if line in EXACT_HEADERS:
                _claim(result, source, i, "b", "structure", "region header")
            in_index = line.startswith(("**Index**", "**No longer in force**"))
        elif v2.DIGEST_LINE.match(line):
            digests.append(i)
        elif in_index and line.startswith("- "):
            index.append(i)

    records = {}
    for i in digests:
        line = lines[i]
        where = f"{source.rel}:{i + 1}"
        m = re.match(r"^- (.*) → `mem:diary/([^`#]+)#([^`]+)`$", line)
        if not m or m.group(2) != stem:
            result.error(f"{where}: the digest's pointer isn't mem:diary/{stem}#<slug>")
            continue
        digest, slug = m.group(1), m.group(3)
        if not model.ID_RE.match(slug):
            result.error(f"{where}: the pointer's slug {slug!r} isn't a valid id")
            continue
        pointer = f"diary/{stem}#{slug}"
        if pointer not in export:
            result.error(f"{where}: {slug}: compacted, but the export has no archived text for it")
            continue
        used.add(pointer)
        document, emeta, _n = export[pointer]
        date = emeta.get("date") if model.valid_date(emeta.get("date")) else ""
        if not date:
            y, mo, d = v2.lead_date(v2.lead(line))
            date = (f"{y}-{mo:02d}-{d:02d}" if d else f"{y}-{mo:02d}") if y else ""
        if not date:
            result.warning(f"{where}: {slug}: undated in 2.0 (no date in the export or the digest's lead), so its "
                           "date is null (never invented)")
        _claim(result, source, i, "b", slug, "digest")
        meta = {"id": slug, "kind": kind, "date": date or None, "level": "detail", "digest": digest}
        rec = Built(slug, meta, document, source.scope, model_subdir(kind))
        records[i] = rec
        built["records"].append(rec)

    # Index lines map to digests by position: the region lists both in the same order (2.0's region_lines).
    if len(index) != len(digests):
        result.warning(f"{source.rel}: {len(index)} Index lines but {len(digests)} digests; the Index lines are "
                       "carried over unsorted")
        return
    pairs = list(zip(index, digests))
    for i, j in pairs:
        # 2.0 wrote each Index line as "- " + the digest's lead without its final period (region_lines). An install
        # may have appended to it (Install A's ", active"), so the lead must be a prefix, not the whole line.
        if not lines[i][2:].startswith(v2.lead(lines[j]).rstrip(".")):
            result.warning(f"{source.rel}:{i + 1}: the Index line doesn't start with its digest's title; the Index "
                           "lines are carried over unsorted")
            return
    for i, j in pairs:
        if j in records:
            _claim(result, source, i, "b", records[j].id, "index")
            records[j].meta["index"] = lines[i][2:]


# ------------------------------------------------------------------------------------------------ session context

def _migrate_session_context(result, source, built, fallback_date):
    lines = source.lines
    date = ""
    for i, line in enumerate(lines[:10]):
        m = LAST_UPDATED.match(line)
        if m and v2.month_day_year(m.group(1)):
            date = v2.month_day_year(m.group(1))
            _claim(result, source, i, "b", model.STATE_ID, "date")
            break
    result.state_date_from = "the Last updated line" if date else "--date (no readable Last updated line)"

    heads, in_fence = [], False
    for i, line in enumerate(lines):
        if v2.FENCE.match(line):
            in_fence = not in_fence
            continue
        m = None if in_fence else v2.HEADING.match(line)
        if m and len(m.group(1)) <= 2:
            heads.append((i, len(m.group(1)), m.group(2).strip()))
    sections = []
    for n, (i, level, name) in enumerate(heads):
        end = heads[n + 1][0] if n + 1 < len(heads) else len(lines)
        if level == 2 and name in STATE_SECTIONS:
            while end > i and not lines[end - 1].strip():
                end -= 1
            sections.append((i, end))
    body_lines = []
    for n, (start, end) in enumerate(sections):
        if n:
            body_lines.append("")
        for i in range(start, end):
            if lines[i].strip():
                _claim(result, source, i, "a", model.STATE_ID, "body", len(body_lines))
            body_lines.append(lines[i])
    meta = {"id": model.STATE_ID, "kind": "state", "date": date or fallback_date}
    body = "\n".join(body_lines) + "\n" if body_lines else ""
    built["records"].append(Built(model.STATE_ID, meta, body, source.scope, ""))


# ------------------------------------------------------------------------------------------------ main

def _check_out(diary, out):
    d, o = os.path.realpath(diary), os.path.realpath(out)
    if o == d or o.startswith(d + os.sep):
        raise MigrateError("--out must not be the diary or inside it")
    if os.path.exists(out) and (not os.path.isdir(out) or os.listdir(out)):
        raise MigrateError("--out must be an empty directory, or not exist yet")


def run(diary, out, export_path=None, date=None, tracking=None) -> Result:
    if not date or not model.valid_date(date) or len(date) != 10:
        raise MigrateError("--date must be YYYY-MM-DD (the migration date, used where 2.0 has no date)")
    if not os.path.isdir(diary):
        raise MigrateError(f"no diary directory at {diary}")
    _check_out(diary, out)
    result = Result()
    for name in ("records", "local"):
        if os.path.exists(os.path.join(diary, name)):
            raise MigrateError(f"{diary}/{name}/ already exists: this diary looks migrated already")

    stems = [s for s in DECISION_FILES + (v2.SESSION_CONTEXT,) if os.path.isfile(os.path.join(diary, s + ".md"))]
    for s in DECISION_FILES:
        if s not in stems:
            raise MigrateError(f"no {s}.md in {diary}: not a 2.0 diary")
    scopes, toplevel = _scopes(result, diary, stems, tracking)
    result.toplevel = toplevel
    result.mode = _mode_of(scopes)
    if not result.mode:
        raise MigrateError("unsupported tracking: " + ", ".join(f"{s}.md {sc}" for s, sc in sorted(scopes.items()))
                           + ". 2.0's modes are all tracked (Shared), only session_context.md ignored (Hybrid), "
                           "or all ignored (Private)")

    known = {s + ".md" for s in stems}
    result.not_migrated = sorted(n + ("/" if os.path.isdir(os.path.join(diary, n)) else "")
                                 for n in os.listdir(diary) if n not in known and n != ".DS_Store")

    has_region = False
    for stem in stems:
        path = os.path.join(diary, stem + ".md")
        with open(path, "rb") as fh:
            try:
                text = fmt.decode(fh.read())
            except fmt.FormatError as exc:
                raise MigrateError(f"{path}: {exc}") from None
        # Where the file sits, never how its tracking was learned, so the same diary always gives the same value.
        rel = (os.path.relpath(os.path.realpath(path), os.path.realpath(toplevel)).replace(os.sep, "/") if toplevel
               else f"{os.path.basename(os.path.abspath(diary))}/{stem}.md")
        source = Source(stem, path, rel, scopes[stem], text.split("\n"))
        result.sources.append(source)
        has_region = has_region or v2.REGION_START in source.lines
    store = os.path.isdir(os.path.join(diary, "memstore")) or has_region
    if store and not export_path:
        raise MigrateError("this diary uses enhanced memory: run `memstore check-pointers` (0 errors), then "
                           "`memstore export FILE`, and pass that file with --export")
    export = _load_export(result, export_path) if export_path else {}

    built = {"records": [], "date": date}
    used = set()
    for source in result.sources:
        if source.stem in DECISION_FILES:
            _migrate_entries_file(result, source, v2.KIND_OF[source.stem], export, used, built)
        else:
            _migrate_session_context(result, source, built, date)
        _unclaimed_to_carried(result, source, built)

    for pointer in sorted(set(export) - used):
        result.error(f"export row {pointer} (line {export[pointer][2]}): archived text no digest or entry points "
                     "to; run `memstore check-pointers` and restore or relabel it first")
    result.export_used = len(used)

    seen = {}
    for rec in built["records"]:
        if rec.id in seen:
            result.error(f"id {rec.id!r} would be used twice ({seen[rec.id]} and {rec.subdir or 'state'}); 3.0 ids "
                         "are one namespace, so rename one in 2.0 first")
        seen[rec.id] = rec.subdir or "state"
    result.records = sorted(built["records"], key=lambda r: (r.scope, r.subdir, r.id))

    if not result.errors:
        _write(result, out)
        verify(result, out, export_path)
    _write_report(result, out)
    return result


def _write(result, out):
    for rec in result.records:
        root = os.path.join(out, "records" if rec.scope == "tracked" else "local")
        directory = os.path.join(root, rec.subdir) if rec.subdir else root
        os.makedirs(directory, exist_ok=True)
        name = model.STATE_FILE if rec.kind_is_state else rec.id + ".md"
        fmt.write_text(os.path.join(directory, name), fmt.emit_record(rec.meta, rec.body))
    result.written = True



# ------------------------------------------------------------------------------------------------ verification

def verify(result, out, export_path):
    """Check the written tree against the 2.0 files and the export, by position, independently of the ledger."""
    tree = layout.load(out)
    by_id = {r.id: r for r in tree.records}
    # Each file's scope, read from git again rather than taken from the ledger, so the scope check is independent.
    truth = {}
    if result.toplevel:
        truth = git_scopes(os.path.dirname(result.sources[0].path), [s.stem for s in result.sources], result.toplevel)
    for source in result.sources:
        expected_scope = truth.get(source.stem, source.scope)
        with open(source.path, "rb") as fh:
            lines = fmt.decode(fh.read()).split("\n")
        for i, line in enumerate(lines):
            if not line.strip():
                continue
            where = f"{source.rel}:{i + 1}"
            claim = source.claims.get(i)
            if claim is None:
                result.error(f"{where}: not accounted for")
                continue
            if claim.category in ("a", "c"):
                rec = by_id.get(claim.target)
                body = rec.body.split("\n") if rec else []
                if rec is None or claim.offset >= len(body) or body[claim.offset] != line:
                    result.error(f"{where}: not found at its place in {claim.target}")
                elif claim.category == "c" and rec.kind != "carried":
                    result.error(f"{where}: carried into a record that isn't a carried record")
                if rec is not None and rec.root.scope != expected_scope:
                    result.error(f"{where}: {claim.target} is {rec.root.scope}, but its 2.0 file was {expected_scope}")
            elif claim.target == "structure":
                ok = (line.strip() == "---" or line in (v2.REGION_START, v2.REGION_END)
                      or line in EXACT_HEADERS or line == FILE_TITLES.get(source.stem))
                if not ok:
                    result.error(f"{where}: claimed as structure, but it isn't")
            else:
                rec = by_id.get(claim.target)
                if rec is None:
                    result.error(f"{where}: {claim.target} wasn't written")
                elif claim.detail == "index" and rec.meta.get("index") != line[2:]:
                    result.error(f"{where}: the Index line isn't the index of {claim.target}")
                elif claim.detail == "digest" and (
                        f"- {rec.meta.get('digest')} → `mem:diary/{source.stem}#{rec.id}`" != line):
                    result.error(f"{where}: the digest of {claim.target} doesn't rebuild this line")
                elif claim.detail == "date":
                    m = LAST_UPDATED.match(line)
                    if not m or rec.meta.get("date") != v2.month_day_year(m.group(1)):
                        result.error(f"{where}: the state record's date doesn't match")
                if rec is not None and rec.root.scope != expected_scope:
                    result.error(f"{where}: {claim.target} is {rec.root.scope}, but its 2.0 file was {expected_scope}")

    if export_path:
        with open(export_path, "rb") as fh:
            for n, line in enumerate(fmt.decode(fh.read()).split("\n"), 1):
                if not line.strip():
                    continue
                row = json.loads(line)
                if row.get("metadata", {}).get("kind") != "diary-entry" or not row["id"].startswith("diary/"):
                    continue
                slug = row["id"].split("#", 1)[1]
                rec = by_id.get(slug)
                if rec is None:
                    result.error(f"export line {n}: {row['id']} has no record")
                elif rec.meta.get("digest") is not None and rec.body != row["document"]:
                    result.error(f"export line {n}: {slug}: the record's text differs from the export byte for byte")

    report = check.run(out, write=False)
    for p in report.diary.problems:
        (result.error if p.level == "error" else result.warning)(f"memtoad check: {os.path.relpath(p.path, out)}: "
                                                                 f"{p.message}")
    if tree.mode != result.mode:
        result.error(f"the tree's mode is {tree.mode}, expected {result.mode}")


# ------------------------------------------------------------------------------------------------ report

def _write_report(result, out):
    os.makedirs(out, exist_ok=True)
    files = {}
    for source in result.sources:
        counts = {"a": 0, "b": 0, "c": 0}
        lines = []
        for i in sorted(source.claims):
            c = source.claims[i]
            counts[c.category] += 1
            lines.append({"line": i + 1, "category": c.category, "target": c.target, "detail": c.detail})
        files[source.rel] = {"scope": source.scope, "counts": counts, "lines": lines}
    data = {
        "mode": result.mode,
        "ok": not result.errors,
        "written": result.written,
        "errors": result.errors,
        "warnings": result.warnings,
        "files": files,
        "records": [{"id": r.id, "kind": r.meta["kind"], "scope": r.scope} for r in result.records],
        "export": {"diary_entries_used": result.export_used, "not_migrated": result.export_skipped},
        "not_migrated": result.not_migrated,
        "state_date_from": result.state_date_from,
    }
    fmt.write_text(os.path.join(out, REPORT_JSON), fmt.dumps(data) + "\n")
    fmt.write_text(os.path.join(out, REPORT_MD), _report_md(result, files))


def _report_md(result, files):
    out = ["# Migration report", "",
           f"- **Mode:** {result.mode or 'unsupported'}",
           f"- **Result:** " + ("all checks passed; the tree is written" if not result.errors and result.written
                                 else "**failed**; " + ("the tree is written but failed verification"
                                                        if result.written else "nothing was written")),
           f"- **State record date:** from {result.state_date_from or 'n/a'}", ""]
    out += ["## Lines accounted for", "", "| File | Scope | (a) verbatim | (b) converted | (c) carried |", "|---|---|---|---|---|"]
    for rel, f in files.items():
        c = f["counts"]
        out.append(f"| `{rel}` | {f['scope']} | {c['a']} | {c['b']} | {c['c']} |")
    kinds = {}
    for r in result.records:
        kinds[(r.meta["kind"], r.scope)] = kinds.get((r.meta["kind"], r.scope), 0) + 1
    out += ["", "## Records", "", "| Kind | Scope | Count |", "|---|---|---|"]
    out += [f"| {k} | {s} | {n} |" for (k, s), n in sorted(kinds.items())]
    out += ["", "## Not migrated", "",
            "- **Auto-memory** and **hand-written `CLAUDE.md` text** are left unchanged (design §4.7).",
            "- **Other files in the diary directory:** " + (", ".join(f"`{n}`" for n in result.not_migrated) or "none"),
            f"- **Export rows that aren't diary entries:** "
            + (", ".join(f"{k}: {v}" for k, v in sorted(result.export_skipped.items())) or "none")]
    for title, items in (("Errors", result.errors), ("Warnings", result.warnings)):
        if items:
            out += ["", f"## {title}", ""] + [f"- {m}" for m in items]
    out += ["", "Per-line detail is in `migration-report.json` (line numbers and targets only, never text).", ""]
    return "\n".join(out)
