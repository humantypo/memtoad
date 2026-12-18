"""`memtoad check` (design §4.10): validate records and queues. It writes nothing. The mode and scope rules (§4.11) are in
scope.py.
"""

from __future__ import annotations

from dataclasses import dataclass

from memtoad import fmt, layout, model, scope


@dataclass
class Report:
    diary: layout.Diary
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

            _check_evidence(diary, queue, row, where)


def _check_evidence(diary: layout.Diary, queue: layout.Queue, row: dict, where: str) -> None:
    """Evidence quotes text from the row's own scope (§4.2). Migration rows are accepted on their provenance, and an
    owner's row holds the owner's own words; scope.py keeps both from bringing local text into a tracked queue."""
    if row.get("found_by") in (*model.MIGRATION_FOUND_BY, "owner"):
        return
    evidence = row.get("evidence")
    if not isinstance(evidence, str) or not evidence.strip():
        return
    for record in diary.records:
        if record.root.scope == queue.root.scope and evidence in record.searchable_text():
            return
    # `queue add` refuses a quote no record holds. Later the record may be edited, and an error here would then stop the
    # very actions that settle the row.
    diary.warning(where, f"evidence isn't found verbatim in any {queue.root.scope} record; the quoted text may have changed")


def canonical_queue(rows) -> str:
    """Canonical is a formatting rule only: rows as written, sorted by number, sorted keys, two-space indent."""
    ordered = sorted(rows, key=lambda r: model.row_number(r.get("id")))
    return fmt.dumps(ordered) + "\n"


def run(diary_path: str, use_git: bool = True, project: bool = False) -> Report:
    """`use_git=False` is for a scratch tree, which the surrounding repository's ignore rules say nothing about.
    `project` adds the checks on what a commit could pick up around the diary (scope.check_git); `check` asks for it."""
    diary = layout.load(diary_path)
    report = Report(diary)
    report.scope_note = scope.check_git(diary, project) if use_git else "scope not verified: git was not consulted"
    scope.check_placement(diary)
    by_id = _check_ids(diary)
    scope.check_relations(diary, by_id)
    _check_supersedes(diary, by_id)
    _check_queues(diary, by_id)
    return report
