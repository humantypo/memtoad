"""`memtoad check` (design §4.10): validate records and queues, and reopen dismissed rows whose texts changed.

Reopening is the only write `check` makes, and a queue file is rewritten only when one of its rows reopens.
The mode and scope rules (§4.11) are in scope.py.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from memtoad import fmt, layout, model, scope


@dataclass
class Report:
    diary: layout.Diary
    reopened: list = field(default_factory=list)  # (queue path, row id, reason)
    held_back: bool = False  # rows should reopen, but errors elsewhere kept check from writing
    scope_note: str = ""  # whether git verified the mode and the scope of every file

    @property
    def errors(self):
        return [p for p in self.diary.problems if p.level == "error"]

    @property
    def warnings(self):
        return [p for p in self.diary.problems if p.level == "warning"]


def _check_ids(diary: layout.Diary) -> dict:
    by_id = {}
    for record in diary.records:
        if record.id in by_id:
            diary.error(record.path, f"id {record.id!r} is also used by {by_id[record.id].path}")
        else:
            by_id[record.id] = record
    return by_id


def _check_supersedes(diary: layout.Diary, by_id: dict) -> None:
    successors = {}
    for record in diary.records:
        targets = model.field_value(record.meta, "supersedes")
        if not isinstance(targets, list):
            continue
        for target in targets:
            if not isinstance(target, str):
                continue
            if target == record.id:
                diary.error(record.path, "a record can't supersede itself")
                continue
            other = by_id.get(target)
            if other is None:
                diary.error(record.path, f"supersedes {target!r}, which doesn't exist")
                continue
            if other.kind in model.NOT_TARGETS:
                diary.error(record.path, f"supersedes {target!r}, a {other.kind} record, which can't be a target")
            successors.setdefault(target, []).append(record.id)
    for target, ids in sorted(successors.items()):
        if len(ids) > 1:
            diary.warning(by_id[target].path, f"superseded by more than one record: {', '.join(sorted(ids))}")

    # Cycles: a record must not end up superseding itself through a chain.
    graph = {r.id: [t for t in model.field_value(r.meta, "supersedes") if isinstance(t, str) and t in by_id]
             for r in diary.records if isinstance(model.field_value(r.meta, "supersedes"), list)}
    state = {}

    def visit(node, trail):
        state[node] = "active"
        for nxt in graph.get(node, []):
            if state.get(nxt) == "active":
                cycle = trail[trail.index(nxt):] + [nxt] if nxt in trail else [node, nxt]
                diary.error(by_id[node].path, "supersedes cycle: " + " -> ".join(cycle))
            elif nxt not in state:
                visit(nxt, trail + [nxt])
        state[node] = "done"

    for node in sorted(graph):
        if node not in state:
            visit(node, [node])


def _check_queues(diary: layout.Diary, by_id: dict) -> None:
    seen_ids = {}
    open_keys = {}
    for queue in diary.queues:
        for position, row in enumerate(queue.rows):
            label = row.get("id") if isinstance(row, dict) and isinstance(row.get("id"), str) else f"row {position + 1}"
            where = f"{queue.path} {label}"
            problems = model.validate_row(row)
            for message in problems:
                diary.error(where, message)
            if not isinstance(row, dict):
                continue

            row_id = row.get("id")
            if isinstance(row_id, str):
                if row_id in seen_ids:
                    diary.error(where, f"row id {row_id} is also used in {seen_ids[row_id]}")
                else:
                    seen_ids[row_id] = queue.path

            for name in model.named_ids(row):
                target = by_id.get(name)
                if target is None:
                    diary.error(where, f"names {name!r}, which doesn't exist")
                elif target.kind in model.NOT_TARGETS:
                    diary.error(where, f"names {name!r}, a {target.kind} record, which can't be a target")

            if row.get("state") == "open":
                key = (model.row_value(row, "subject"), model.row_value(row, "by"))
                if key in open_keys:
                    diary.error(where, f"another open row covers the same override: {open_keys[key]}")
                else:
                    open_keys[key] = where

            _check_evidence(diary, queue, row, where)

        if all(isinstance(r, dict) and not model.validate_row(r) for r in queue.rows):
            if queue.raw != _canonical_queue(queue.rows):
                diary.warning(queue.path, "not in canonical form (sorted keys, two-space indent, rows by number)")


def _check_evidence(diary: layout.Diary, queue: layout.Queue, row: dict, where: str) -> None:
    """Evidence quotes text from the row's own scope (§4.2). Migration rows are accepted on their provenance."""
    if row.get("found_by") in model.MIGRATION_FOUND_BY:
        return
    evidence = row.get("evidence")
    if not isinstance(evidence, str) or not evidence.strip():
        return
    for record in diary.records:
        if record.root.scope == queue.root.scope and evidence in record.searchable_text():
            return
    message = f"evidence isn't found verbatim in any {queue.root.scope} record"
    if row.get("state") == "open":
        diary.error(where, message)
    else:
        diary.warning(where, message + " (settled row: history is kept as is)")


def _canonical_queue(rows) -> str:
    """Canonical is a formatting rule only: rows as written, sorted by number, sorted keys, two-space indent."""
    ordered = sorted(rows, key=lambda r: model.row_number(r.get("id")))
    return fmt.dumps(ordered) + "\n"


def _reopen(diary: layout.Diary, by_id: dict, report: Report, write: bool) -> None:
    open_keys = {(model.row_value(r, "subject"), model.row_value(r, "by"))
                 for q in diary.queues for r in q.rows if isinstance(r, dict) and r.get("state") == "open"}
    for queue in diary.queues:
        changed = False
        for row in queue.rows:
            if not isinstance(row, dict) or row.get("state") != "dismissed" or model.validate_row(row):
                continue
            hashes = model.row_value(row, "hashes")
            moved = []
            for name in model.named_ids(row):
                record = by_id.get(name)  # a missing record is already an error from _check_queues
                if record is not None and record.text_hash != hashes.get(name):
                    moved.append(f"the text of {name} changed")
            if not moved:
                continue
            key = (model.row_value(row, "subject"), model.row_value(row, "by"))
            if key in open_keys:
                diary.error(f"{queue.path} {row['id']}",
                            "should reopen (" + "; ".join(moved) + "), but another open row covers the same override")
                continue
            row["state"] = "open"
            open_keys.add(key)
            changed = True
            report.reopened.append((queue.path, row["id"], "; ".join(moved)))
        if changed and write:
            fmt.write_text(queue.path, _canonical_queue(queue.rows))


def run(diary_path: str, write: bool = True, use_git: bool = True) -> Report:
    """`use_git=False` is for a scratch tree, which the surrounding repository's ignore rules say nothing about."""
    diary = layout.load(diary_path)
    report = Report(diary)
    report.scope_note = scope.check_git(diary) if use_git else "scope not verified: git was not consulted"
    scope.check_placement(diary)
    by_id = _check_ids(diary)
    scope.check_relations(diary, by_id)
    _check_supersedes(diary, by_id)
    _check_queues(diary, by_id)
    # Rows that should reopen are always reported. They are written only when the diary has no errors,
    # so check never rewrites a queue in a diary it can't fully read (§4.2).
    has_errors = bool(report.errors)
    _reopen(diary, by_id, report, write and not has_errors)
    report.held_back = has_errors and bool(report.reopened)
    return report
