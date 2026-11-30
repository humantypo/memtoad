"""The record and queue-row schemas (design §4.1 and §4.2), as pure validation functions.

Each validator returns a list of problem strings; an empty list means valid.
"""

from __future__ import annotations

import datetime
import re

KINDS = ("decision", "lesson", "purpose", "objective", "non-goal", "state", "carried")

# Which kinds each records subdirectory may hold. state.md sits at the root of a records tree.
KIND_DIRS = {
    "decisions": ("decision",),
    "lessons": ("lesson",),
    "goals": ("purpose", "objective", "non-goal"),
    "carried": ("carried",),
}
STATE_FILE = "state.md"
STATE_ID = "state"

COMMON = ("id", "kind", "date")
REQUIRED = {
    "decision": ("level",),
    "lesson": ("level",),
    "objective": ("status",),
    "carried": ("source",),
}
ALLOWED = {
    "decision": ("level", "supersedes", "retired", "revisit", "index", "digest"),
    "lesson": ("level", "supersedes", "retired", "index", "digest"),
    "purpose": ("supersedes", "retired", "index"),
    "objective": ("status", "proposed_status", "supersedes", "retired", "index"),
    "non-goal": ("supersedes", "retired", "revisit", "index"),
    "state": (),
    "carried": ("source", "retired"),
}
LEVELS = ("principle", "detail")
STATUSES = ("planned", "in progress", "done", "dropped")

# Kinds whose date may be null: 2.0 allowed undated decisions and lessons, and migration never invents a date.
UNDATED_OK = ("decision", "lesson")

# Kinds a relation may never point at: they aren't rules, and in Hybrid they are local (§4.11).
NOT_TARGETS = ("state", "carried")

ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
DATE_RE = re.compile(r"^(\d{4})-(\d{2})(?:-(\d{2}))?$")

ROW_FIELDS = ("id", "subject", "by", "suspects", "found_by", "evidence", "source", "opened_at", "state",
              "outcome", "reason", "hashes")
ROW_REQUIRED = ("id", "found_by", "evidence", "state")
ROW_DEFAULTS = {"subject": None, "by": None, "suspects": [], "source": None, "opened_at": None,
                "outcome": None, "reason": None, "hashes": {}}
FOUND_BY = ("compaction", "capture", "migration", "conflict", "review", "owner")
MIGRATION_FOUND_BY = ("compaction", "migration")
ROW_STATES = ("open", "applied", "dismissed")
OUTCOMES = ("superseded", "retired", "restated")
ROW_ID_RE = re.compile(r"^q-(\d{4,})$")
SHA_RE = re.compile(r"^[0-9a-f]{7,40}$")
HASH_RE = re.compile(r"^sha256:[0-9a-f]{64}$")


def valid_date(value) -> bool:
    """YYYY-MM or YYYY-MM-DD, and a real calendar date."""
    if not isinstance(value, str):
        return False
    m = DATE_RE.match(value)
    if not m:
        return False
    year, month, day = int(m.group(1)), int(m.group(2)), m.group(3)
    try:
        datetime.date(year, month, int(day) if day else 1)
    except ValueError:
        return False
    return True


def _nonempty_str(value) -> bool:
    return isinstance(value, str) and value.strip() != ""


def field_value(meta: dict, key: str):
    """A record field, or its default when absent."""
    if key in meta:
        return meta[key]
    return [] if key == "supersedes" else None


def validate_record(meta) -> list:
    if not isinstance(meta, dict):
        return ["front matter must be a JSON object"]
    problems = []
    for key in COMMON:
        if key not in meta:
            problems.append(f"missing required field {key!r}")
    kind = meta.get("kind")
    if "kind" in meta and kind not in KINDS:
        problems.append(f"unknown kind {kind!r}; expected one of {', '.join(KINDS)}")
        return problems
    if "id" in meta and not (isinstance(meta["id"], str) and ID_RE.match(meta["id"])):
        problems.append(f"invalid id {meta['id']!r}: lowercase letters, digits, '.', '_' and '-' only")
    if "date" in meta and not valid_date(meta["date"]) and not (meta["date"] is None and kind in UNDATED_OK):
        problems.append(f"invalid date {meta['date']!r}: use YYYY-MM or YYYY-MM-DD")
    if kind is None:
        return problems

    allowed = set(COMMON) | set(ALLOWED[kind])
    for key in sorted(set(meta) - allowed):
        problems.append(f"field {key!r} is not allowed for kind {kind!r}")
    for key in REQUIRED.get(kind, ()):
        if meta.get(key) is None:
            problems.append(f"missing required field {key!r} for kind {kind!r}")

    if meta.get("level") is not None and meta["level"] not in LEVELS:
        problems.append(f"invalid level {meta['level']!r}; expected principle or detail")
    if "supersedes" in meta:
        sup = meta["supersedes"]
        if not isinstance(sup, list) or not all(isinstance(x, str) for x in sup):
            problems.append("supersedes must be a list of ids")
        elif len(set(sup)) != len(sup):
            problems.append("supersedes lists an id twice")
    if meta.get("retired") is not None:
        ret = meta["retired"]
        if not (isinstance(ret, dict) and set(ret) == {"date", "reason"}):
            problems.append('retired must be null or {"date": ..., "reason": ...}')
        else:
            if not valid_date(ret["date"]):
                problems.append(f"invalid retired date {ret['date']!r}")
            if not _nonempty_str(ret["reason"]):
                problems.append("retired needs a reason")
    if meta.get("revisit") is not None and not valid_date(meta["revisit"]):
        problems.append(f"invalid revisit date {meta['revisit']!r}")
    if meta.get("status") is not None and meta["status"] not in STATUSES:
        problems.append(f"invalid status {meta['status']!r}; expected one of {', '.join(STATUSES)}")
    if meta.get("proposed_status") is not None:
        prop = meta["proposed_status"]
        if not (isinstance(prop, dict) and set(prop) == {"to", "date"}):
            problems.append('proposed_status must be null or {"to": ..., "date": ...}')
        else:
            if prop["to"] not in STATUSES:
                problems.append(f"invalid proposed status {prop['to']!r}")
            if not valid_date(prop["date"]):
                problems.append(f"invalid proposed_status date {prop['date']!r}")
    for key in ("index", "digest"):
        value = meta.get(key)
        if value is not None and not isinstance(value, str):
            problems.append(f"{key} must be a string or null")
    if isinstance(meta.get("index"), str) and "\n" in meta["index"]:
        problems.append("index must be one line")
    if "source" in meta and not _nonempty_str(meta["source"]):
        problems.append("source must name the 2.0 file the text came from")
    if kind == "state" and meta.get("id") not in (None, STATE_ID):
        problems.append(f"a state record's id must be {STATE_ID!r}")
    return problems


def row_value(row: dict, key: str):
    if key in row:
        return row[key]
    default = ROW_DEFAULTS.get(key)
    return list(default) if isinstance(default, list) else (dict(default) if isinstance(default, dict) else default)


def row_number(row_id) -> int:
    m = ROW_ID_RE.match(row_id) if isinstance(row_id, str) else None
    return int(m.group(1)) if m else -1


def named_ids(row: dict) -> list:
    """The records a row names: subject and by, or by and suspects for an unresolved capture."""
    names = []
    subject, by = row_value(row, "subject"), row_value(row, "by")
    if subject is not None:
        names.append(subject)
    if by is not None:
        names.append(by)
    if subject is None:
        names.extend(s for s in row_value(row, "suspects") if isinstance(s, str))
    return names


def validate_row(row) -> list:
    if not isinstance(row, dict):
        return ["a queue row must be a JSON object"]
    problems = []
    for key in ROW_REQUIRED:
        if key not in row:
            problems.append(f"missing required field {key!r}")
    for key in sorted(set(row) - set(ROW_FIELDS)):
        problems.append(f"unknown field {key!r}")

    if "id" in row and row_number(row["id"]) < 0:
        problems.append(f"invalid row id {row['id']!r}; expected q-NNNN")
    subject, by = row_value(row, "subject"), row_value(row, "by")
    suspects = row_value(row, "suspects")
    found_by, state = row.get("found_by"), row.get("state")
    for key, value in (("subject", subject), ("by", by)):
        if value is not None and not isinstance(value, str):
            problems.append(f"{key} must be a record id or null")
    if not (isinstance(suspects, list) and all(isinstance(s, str) for s in suspects)):
        problems.append("suspects must be a list of ids")
        suspects = []
    if subject is None:
        if found_by != "capture" or by is None:
            problems.append("subject may be null only for an unresolved capture (found_by capture, with by set)")
    elif suspects:
        problems.append("suspects is only for a row whose subject is null")
    if subject is not None and subject == by:
        problems.append("subject and by name the same record")

    if "found_by" in row and found_by not in FOUND_BY:
        problems.append(f"invalid found_by {found_by!r}; expected one of {', '.join(FOUND_BY)}")
    if "evidence" in row and not _nonempty_str(row["evidence"]):
        problems.append("evidence must be quoted text")

    source = row_value(row, "source")
    if found_by in MIGRATION_FOUND_BY:
        if not (isinstance(source, dict) and set(source) == {"file", "line"} and _nonempty_str(source["file"])
                and type(source["line"]) is int and source["line"] >= 1):
            problems.append('a migration row needs source {"file": ..., "line": N}')
    elif source is not None:
        problems.append("source is only for migration and compaction rows")

    opened = row_value(row, "opened_at")
    if opened is not None and not (isinstance(opened, str) and SHA_RE.match(opened)):
        problems.append(f"opened_at must be a commit sha or null, not {opened!r}")

    if "state" in row and state not in ROW_STATES:
        problems.append(f"invalid state {state!r}; expected open, applied or dismissed")
    outcome = row_value(row, "outcome")
    if state == "applied":
        if outcome not in OUTCOMES:
            problems.append("an applied row needs an outcome: superseded, retired or restated")
    elif outcome is not None:
        problems.append("only an applied row has an outcome")
    reason = row_value(row, "reason")
    if state == "dismissed" and not _nonempty_str(reason):
        problems.append("a dismissed row needs a reason")
    elif reason is not None and not isinstance(reason, str):
        problems.append("reason must be text or null")

    hashes = row_value(row, "hashes")
    if not (isinstance(hashes, dict) and all(isinstance(k, str) and isinstance(v, str) and HASH_RE.match(v)
                                             for k, v in hashes.items())):
        problems.append("hashes must map record ids to sha256 text hashes")
    elif state == "dismissed" and set(hashes) != set(named_ids(row)):
        problems.append("a dismissed row needs a text hash for every record it names")
    return problems
