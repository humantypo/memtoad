"""`memtoad migrate` (design §4.8): a 2.0 diary into a 3.0 records tree, in an empty scratch directory.

Reads a 2.0 diary (and, for a store-backed install, the JSONL file from `memstore export`). It never writes into the
diary. The original files, kept verbatim until the owner retires them, are the guarantee that nothing is lost; the
coverage check below shows where each line went.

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
from dataclasses import dataclass, field

from memtoad import check, fmt, gitscope, layout, model, v2

DECISION_FILES = ("architectural_decisions", "lessons_learned")
STATE_SECTIONS = ("Arc", "Current State", "Most Recent Sessions")
FILE_TITLES = {"architectural_decisions": "# Architectural Decisions", "lessons_learned": "# Lessons Learned"}
REGION_HEADERS = ("**Index**", "**Digests**", "**No longer in force**")  # prefixes that open a region section
# Only 2.0's own header lines (memstore's region_lines) are structure; a customised header is carried.
EXACT_HEADERS = ("**Index** (newest first; the digests below follow the same order)", "**Digests**",
                 "**No longer in force** (superseded or retired; kept for their reasons and for what did not work)")
LAST_UPDATED = re.compile(r"^\*Last updated: (.+)\*\s*$")
AUTHOR_SLUG = re.compile(r"([A-Za-z0-9][A-Za-z0-9-]{7,}) \(([^()]*)\)")  # an entry's own kebab slug, then its date
REPORT_JSON = "migration-report.json"
REPORT_MD = "migration-report.md"


class MigrateError(Exception):
    """Migration can't start, for example because of a bad argument."""


@dataclass
class Claim:
    category: str  # "a", "b" or "c"
    target: str    # a record id, or "structure"
    detail: str    # what the line became: "body", "index", "digest", "date", or structure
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
    toplevel: str = ""  # the git repository the diary is in
    rows: list = field(default_factory=list)  # queue rows, each with a "_scope" key that isn't written
    labels: list = field(default_factory=list)  # (source rel, line, slug) converted into front matter
    seeds: list = field(default_factory=list)  # the accepted seeds, one per row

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


@dataclass
class LabelEvent:
    source: Source
    index: int      # line index of the heading or digest
    slug: str
    label: str      # as 2.0's label_of() returns it


# ------------------------------------------------------------------------------------------------ inputs

def git_scopes(diary, stems, toplevel):
    """{stem: scope} as git sees it: a file git ignores is local. Raises GitError rather than guess."""
    paths = {s: gitscope.relative(os.path.join(diary, s + ".md"), toplevel) for s in stems}
    hidden = gitscope.ignored(paths.values(), toplevel)
    return {s: ("local" if rel in hidden else "tracked") for s, rel in paths.items()}


def _scopes(diary, stems):
    """{stem: scope} and the repository. Only the three 2.0 modes are supported, and git decides which."""
    toplevel = gitscope.toplevel(diary)
    if not toplevel:
        raise MigrateError("the diary isn't in a git repository; migration needs git to tell tracked files from local "
                           "ones, so run `git init` and set its .gitignore first")
    return git_scopes(diary, stems, toplevel), toplevel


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
        rid, date = entry.slug, entry.date
        if not export:
            # Text after the date ("(July 2026) (→ ADR-0001)") makes 2.0's slug rule fold the date into the slug. With
            # no store, nothing recorded that slug, and the author's cross-references use the leading one.
            lead = AUTHOR_SLUG.match(entry.heading.replace("**", "").lstrip("#").strip())
            if lead:
                rid, date = lead.group(1).lower(), v2.month_day_year(lead.group(2)) or date
        if not rid or not model.ID_RE.match(rid):
            result.error(f"{where}: the heading gives no usable 2.0 slug ({rid!r}); give it a kebab-case "
                         "slug before migrating")
            continue
        if not date:
            result.warning(f"{where}: {rid}: undated in 2.0, so its date is null (never invented)")
        try:
            label = v2.label_of(entry.heading)
        except v2.LabelError as exc:
            result.error(f"{where}: {exc}")
            continue
        if label:
            built["labels"].append(LabelEvent(source, entry.start, rid, label))
        n_text = len(entry.text.split("\n")) if entry.text else 0
        for k in range(n_text):
            if lines[entry.start + k].strip():
                _claim(result, source, entry.start + k, "a", rid, "body", k)
        for i in range(entry.start + n_text, entry.end):
            if lines[i].strip() == "---":
                _claim(result, source, i, "b", "structure", "separator")
        pointer = f"diary/{stem}#{entry.slug}"
        if pointer in export:
            used.add(pointer)
            if export[pointer][0] != entry.text:
                result.warning(f"{where}: {rid}: the store's copy differs from the file; the file's text is used")
        meta = {"id": rid, "kind": kind, "date": date or None, "level": "principle"}
        built["records"].append(Built(rid, meta, entry.text, source.scope, model_subdir(kind)))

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
        try:
            label = v2.label_of(v2.lead(line))
        except v2.LabelError as exc:
            result.error(f"{where}: {exc}")
            continue
        heading = v2.HEADING.match(document.split("\n", 1)[0])
        try:
            archived = v2.label_of(heading.group(2)) if heading else None
        except v2.LabelError:
            archived = "malformed"
        if archived != label:
            result.warning(f"{where}: {slug}: the archived heading's label differs from the digest's; the digest's "
                           "is used, as in 2.0")
        if label:
            built["labels"].append(LabelEvent(source, i, slug, label))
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


# ------------------------------------------------------------------------------------------------ labels and seeds

SEED_FIELDS = {"file", "quote", "found_by", "subject", "by"}


def _rule_records(built):
    return {r.id: r for r in built["records"] if r.meta.get("kind") in ("decision", "lesson")}


def _convert_labels(result, built):
    """2.0 heading and digest labels become front matter (§4.8). The body keeps its heading, label and all."""
    rules = _rule_records(built)
    for ev in built["labels"]:
        where = f"{ev.source.rel}:{ev.index + 1}"
        parsed = v2.parse_label(ev.label)
        if parsed[0] == "superseded":
            successor = rules.get(parsed[1])
            if successor is None:
                result.error(f"{where}: {ev.slug} is labelled superseded by {parsed[1]!r}, which isn't an entry")
                continue
            if successor.id == ev.slug:
                result.error(f"{where}: {ev.slug} is labelled superseded by itself")
                continue
            successor.meta["supersedes"] = sorted(set(successor.meta.get("supersedes", [])) | {ev.slug})
        else:
            rules[ev.slug].meta["retired"] = {"date": parsed[1], "reason": parsed[2]}
        result.labels.append((ev.source.rel, ev.index + 1, ev.slug))


def _load_seeds(path):
    if not os.path.isfile(path):
        raise MigrateError(f"no seeds file at {path}")
    with open(path, "rb") as fh:
        try:
            seeds = fmt.loads(fmt.decode(fh.read()))
        except fmt.FormatError as exc:
            raise MigrateError(f"{path}: {exc}") from None
    if not isinstance(seeds, list):
        raise MigrateError(f"{path}: the seeds file is a JSON list")
    for n, seed in enumerate(seeds, 1):
        if not isinstance(seed, dict) or set(seed) | {"by"} != SEED_FIELDS:
            raise MigrateError(f"{path}: seed {n}: a seed is {{file, quote, found_by, subject, by}}; only by may be left out")
    return seeds


def _seed_rows(result, built, seeds, opened_at):
    """The overrides the owner listed become open rows, each quoting the 2.0 file it was found in (§4.8). The quote is
    the fingerprint: if the file no longer holds it, the seed is refused."""
    rules = _rule_records(built)
    by_rel = {s.rel: s for s in result.sources}
    for n, seed in enumerate(seeds, 1):
        label, subject, by = f"seed {n}", seed["subject"], seed.get("by")
        source = by_rel.get(seed["file"])
        if source is None:
            result.error(f"{label}: file must be one of " + ", ".join(sorted(by_rel)))
            continue
        if not isinstance(seed["quote"], str) or not seed["quote"].strip() \
                or "\n".join(source.lines).count(seed["quote"]) != 1:
            result.error(f"{label}: its quote isn't in {source.rel} exactly once")
            continue
        if seed["found_by"] not in model.MIGRATION_FOUND_BY:
            result.error(f"{label}: found_by must be migration or compaction")
            continue
        if subject not in rules or (by is not None and by not in rules) or subject == by:
            result.error(f"{label}: subject and by must name two different decisions or lessons (by may be null)")
            continue
        if seed in result.seeds:
            continue  # an exact repeat
        if rules[subject].meta.get("retired") or any(subject in (r.meta.get("supersedes") or []) for r in rules.values()):
            result.warning(f"{label}: {subject} is already out of force by a 2.0 label")
        result.seeds.append(seed)
        result.rows.append({
            "_scope": source.scope, "id": f"q-{len(result.rows) + 1:04d}", "subject": subject, "by": by, "suspects": [],
            "found_by": seed["found_by"], "evidence": seed["quote"], "source": source.rel, "opened_at": opened_at,
            "state": "open", "outcome": None, "reason": None})


# ------------------------------------------------------------------------------------------------ main

def _check_out(diary, out):
    d, o = os.path.realpath(diary), os.path.realpath(out)
    if o == d or o.startswith(d + os.sep):
        raise MigrateError("--out must not be the diary or inside it")
    if os.path.exists(out) and (not os.path.isdir(out) or os.listdir(out)):
        raise MigrateError("--out must be an empty directory, or not exist yet")


def run(diary, out, export_path=None, date=None, seeds_path=None) -> Result:
    try:
        return _run(diary, out, export_path, date, seeds_path)
    except gitscope.GitError as exc:
        raise MigrateError(str(exc)) from None


def _run(diary, out, export_path, date, seeds_path) -> Result:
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
    # The mode comes from git's answer for all three paths: a Hybrid diary may have no session file yet, and git
    # answers for a path that doesn't exist.
    every, toplevel = _scopes(diary, DECISION_FILES + (v2.SESSION_CONTEXT,))
    scopes = {s: every[s] for s in stems}
    result.toplevel = toplevel
    result.mode = _mode_of(every)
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
        rel = gitscope.relative(path, toplevel)
        source = Source(stem, path, rel, scopes[stem], text.split("\n"))
        result.sources.append(source)
        has_region = has_region or v2.REGION_START in source.lines
    store = os.path.isdir(os.path.join(diary, "memstore")) or has_region
    if store and not export_path:
        raise MigrateError("this diary uses enhanced memory: run `memstore check-pointers` (0 errors), then "
                           "`memstore export FILE`, and pass that file with --export")
    export = _load_export(result, export_path) if export_path else {}

    built = {"records": [], "date": date, "labels": []}
    used = set()
    for source in result.sources:
        if source.stem in DECISION_FILES:
            _migrate_entries_file(result, source, v2.KIND_OF[source.stem], export, used, built)
        else:
            _migrate_session_context(result, source, built, date)
    seeds = _load_seeds(seeds_path) if seeds_path else []
    if not result.errors:
        _convert_labels(result, built)
        _seed_rows(result, built, seeds, gitscope.head(toplevel))
    for source in result.sources:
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
    if result.mode in ("hybrid", "private"):
        os.makedirs(os.path.join(out, "local"), exist_ok=True)  # the mode reads from the roots, even an empty one
    for rec in result.records:
        root = os.path.join(out, "records" if rec.scope == "tracked" else "local")
        directory = os.path.join(root, rec.subdir) if rec.subdir else root
        os.makedirs(directory, exist_ok=True)
        name = model.STATE_FILE if rec.kind_is_state else rec.id + ".md"
        fmt.write_text(os.path.join(directory, name), fmt.emit_record(rec.meta, rec.body))
    for scope in ("tracked", "local"):
        rows = [{k: v for k, v in r.items() if k != "_scope"} for r in result.rows if r["_scope"] == scope]
        if rows:
            root = os.path.join(out, "records" if scope == "tracked" else "local")
            os.makedirs(root, exist_ok=True)
            rows.sort(key=lambda r: model.row_number(r["id"]))
            fmt.write_text(os.path.join(root, layout.QUEUE_FILE), fmt.dumps(rows) + "\n")
    result.written = True


# ------------------------------------------------------------------------------------------------ verification

def verify(result, out, export_path):
    """Check the written tree against the 2.0 files and the export, by position, independently of the ledger."""
    tree = layout.load(out)
    by_id = {r.id: r for r in tree.records}
    # Each file's scope, read from git again rather than taken from the ledger, so the scope check is independent.
    truth = git_scopes(os.path.dirname(result.sources[0].path), [s.stem for s in result.sources], result.toplevel)
    for source in result.sources:
        expected_scope = truth[source.stem]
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

    _verify_labels(result, tree)
    _verify_queue(result, tree, truth)

    report = check.run(out, use_git=False)  # a scratch tree: scope is checked above, against git
    for p in report.diary.problems:
        (result.error if p.level == "error" else result.warning)(f"memtoad check: {os.path.relpath(p.path, out)}: "
                                                                 f"{p.message}")
    if tree.mode != result.mode:
        result.error(f"the tree's mode is {tree.mode}, expected {result.mode}")


def _verify_queue(result, tree, truth):
    """Every seed is exactly one open row, in the queue of its file's scope, quoting that file as it is on disk."""
    stems = {s.rel: s for s in result.sources}
    expected = []
    for seed in result.seeds:
        source = stems[seed["file"]]
        with open(source.path, "rb") as fh:
            if seed["quote"] not in fmt.decode(fh.read()):
                result.error(f"queue: a seed's quote isn't in {source.rel}")
        expected.append((truth[source.stem], seed["subject"], seed.get("by"), seed["found_by"], seed["quote"], source.rel,
                         "open"))
    written = [(q.root.scope, r.get("subject"), r.get("by"), r.get("found_by"), r.get("evidence"), r.get("source"),
                r.get("state")) for q in tree.queues for r in q.rows]
    if sorted(map(repr, written)) != sorted(map(repr, expected)):
        result.error(f"queue: the {len(written)} written rows aren't the {len(expected)} seeds")


def _verify_labels(result, tree):
    """The set of entries out of force is the same before and after (§4.8), read from the 2.0 files with 2.0's rule."""
    texts = {}
    for source in result.sources:
        if source.stem in v2.FILES:
            with open(source.path, "rb") as fh:
                texts[source.stem] = fmt.decode(fh.read())
    try:
        before = v2.labelled_slugs(texts)
    except v2.LabelError as exc:
        result.error(f"labels: {exc}")
        return
    after = {r.id for r in tree.records if r.meta.get("retired")}
    after |= {t for r in tree.records for t in (r.meta.get("supersedes") or [])}
    for slug in sorted(set(before) - after):
        result.error(f"{slug} was out of force in 2.0 ({before[slug]}) but is in force after migration")
    for slug in sorted(after - set(before)):
        result.error(f"{slug} was in force in 2.0 but is out of force after migration")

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
        "labels": [{"file": f, "line": n, "id": slug} for f, n, slug in result.labels],
        "queue": [{"id": r["id"], "scope": r["_scope"], "found_by": r["found_by"]} for r in result.rows],
    }
    fmt.write_text(os.path.join(out, REPORT_JSON), fmt.dumps(data) + "\n")
    fmt.write_text(os.path.join(out, REPORT_MD), _report_md(result, files))


def _report_md(result, files):
    out = ["# Migration report", "",
           f"- **Mode:** {result.mode or 'unsupported'}",
           "- **Result:** " + ("all checks passed; the tree is written" if not result.errors and result.written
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
    out += ["", "## Overrides", "",
            f"- **2.0 labels converted into front matter:** {len(result.labels)}.",
            f"- **Seeds that became open rows:** {len(result.rows)}."
            + ("" if result.rows else " If this install has known overrides, list them before the cut-over.")]
    out += ["", "## Not migrated", "",
            "- **Auto-memory** and **hand-written `CLAUDE.md` text** are left unchanged (design §4.7).",
            "- **Other files in the diary directory:** " + (", ".join(f"`{n}`" for n in result.not_migrated) or "none"),
            "- **Export rows that aren't diary entries:** "
            + (", ".join(f"{k}: {v}" for k, v in sorted(result.export_skipped.items())) or "none")]
    for title, items in (("Errors", result.errors), ("Warnings", result.warnings)):
        if items:
            out += ["", f"## {title}", ""] + [f"- {m}" for m in items]
    out += ["", "Per-line detail is in `migration-report.json`: line numbers and targets, never text.", ""]
    return "\n".join(out)
